"""
AeroPulse Neon PostgreSQL Connection Pool & Health Checks.
Never logs or exposes DATABASE_URL credentials.
Degrades gracefully when DATABASE_URL is absent or PostgreSQL is unreachable.
"""

import atexit
import hashlib
import os
import re
import threading
import time
import urllib.parse
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from config import Config

_POOL_LOCK = threading.Lock()
_POOL = None
_POOL_CONN_HASH: Optional[str] = None
_POOL_PID: Optional[int] = None


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when DATABASE_URL is not configured."""


class DatabaseUnavailableError(RuntimeError):
    """Raised when PostgreSQL cannot be reached or times out."""


def _strip_matching_quotes(val: str) -> str:
    s = val.strip()
    while len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        s = s[1:-1].strip()
    return s


def _is_supported_libpq_query_param(key: str, val: str) -> bool:
    """Return True if libpq/psycopg recognizes the URI query parameter."""
    try:
        from psycopg.conninfo import conninfo_to_dict
        qs = urllib.parse.urlencode([(key, val)])
        conninfo_to_dict(f"postgresql://u:p@localhost/db?{qs}")
        return True
    except Exception:
        return False


def _normalize_conninfo(raw_url: Optional[str]) -> str:
    """
    Normalize DATABASE_URL cleanly without modifying credentials:
    - Trims whitespace and matching outer quotes
    - Strips accidental 'DATABASE_URL=' or 'psql ' copy-paste prefixes
    - Fixes HTML-escaped '&amp;' inside query string if present
    - Drops unsupported client/ORM URI query parameters (e.g. uselibpqcompat, pgbouncer, schema)
    - Ensures sslmode=require for Neon hosts
    """
    cleaned = _strip_matching_quotes(raw_url or "")
    if cleaned.startswith("DATABASE_URL="):
        cleaned = _strip_matching_quotes(cleaned[len("DATABASE_URL="):])
    if cleaned.lower().startswith("psql "):
        cleaned = _strip_matching_quotes(cleaned[5:])
    if not cleaned:
        return ""
    try:
        parsed = urllib.parse.urlparse(cleaned)
        if parsed.scheme in ("postgres", "postgresql"):
            host = (parsed.hostname or "").lower()
            query_str = parsed.query.replace("&amp;", "&")
            raw_pairs = urllib.parse.parse_qsl(query_str, keep_blank_values=True)
            unsupported_uri_keys = {"uselibpqcompat", "pgbouncer", "connection_limit", "pool_timeout", "schema", "pooling"}
            qparams = []
            for k, v in raw_pairs:
                norm_k = k[4:] if k.lower().startswith("amp;") else k
                if norm_k.lower() in unsupported_uri_keys:
                    continue
                if _is_supported_libpq_query_param(norm_k, v):
                    qparams.append((norm_k, v))
            if host.endswith(".neon.tech") and not any(k.lower() == "sslmode" for k, _ in qparams):
                qparams.append(("sslmode", "require"))
            new_query = urllib.parse.urlencode(qparams)
            cleaned = urllib.parse.urlunparse((
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                parsed.params,
                new_query,
                parsed.fragment,
            ))
    except Exception:
        pass
    return cleaned


def is_database_configured() -> bool:
    return bool(_normalize_conninfo(Config.DATABASE_URL))


def _build_conn_kwargs() -> Dict[str, Any]:
    connect_timeout = max(5, int(getattr(Config, "DB_CONNECT_TIMEOUT_SECONDS", 12)))
    return {
        "connect_timeout": connect_timeout,
        "keepalives": 1,
        "keepalives_idle": 60,
        "keepalives_interval": 10,
        "keepalives_count": 5,
    }


def _apply_tx_timeout(conn: Any) -> None:
    """Apply transaction-local timeout & UTC timezone inside an active transaction."""
    timeout_ms = max(1000, int(Config.DB_STATEMENT_TIMEOUT_MS))
    conn.execute(
        "SELECT set_config('statement_timeout', %s, true), set_config('TimeZone', 'UTC', true)",
        (f"{timeout_ms}ms",),
    )


def _sanitize_db_error(exc: Exception) -> str:
    """Return a non-secret summary of a DB failure without leaking hostnames or credentials."""
    exc_name = type(exc).__name__
    msg = str(exc).lower()
    if "pooltimeout" in exc_name.lower() or "pooltimeout" in msg:
        return "PoolTimeout"
    if "invalid connection option" in msg:
        return f"{exc_name}: invalid connection option"
    if "invalid uri query parameter" in msg:
        m = re.search(r'invalid uri query parameter:\s*"?([a-z0-9_;\-]+)"?', msg)
        param = m.group(1) if m else "unknown"
        return f"{exc_name}: invalid URI query parameter ({param})"
    if 'missing "="' in msg or "invalid dsn" in msg:
        return f"{exc_name}: invalid DSN format"
    if "authentication failed" in msg or "password" in msg or "28p01" in msg:
        return f"{exc_name}: authentication failed"
    if "timeout expired" in msg or "timed out" in msg:
        return f"{exc_name}: connect timeout"
    if "ssl" in msg or "certificate" in msg or "tls" in msg:
        return f"{exc_name}: TLS/SSL error"
    if "name resolution" in msg or "translate host" in msg or "could not resolve" in msg:
        return f"{exc_name}: DNS resolution failed"
    if "connection refused" in msg:
        return f"{exc_name}: connection refused"
    return exc_name


def _close_pool_unlocked() -> None:
    global _POOL, _POOL_CONN_HASH, _POOL_PID
    if _POOL is not None:
        try:
            _POOL.close()
        except Exception:
            pass
        _POOL = None
        _POOL_CONN_HASH = None
        _POOL_PID = None


def init_db_pool():
    """
    Initialize or return the shared psycopg ConnectionPool tuned for Neon Serverless + Gunicorn.
    Uses min_size=0, conservative max_size, pre-ping (check_connection), and short max_idle
    below Neon's 5-minute scale-to-zero suspend window.
    """
    global _POOL, _POOL_CONN_HASH, _POOL_PID
    conninfo = _normalize_conninfo(Config.DATABASE_URL)
    if not conninfo:
        raise DatabaseNotConfiguredError("DATABASE_URL is not configured on the backend.")

    conn_hash = hashlib.sha256(conninfo.encode("utf-8")).hexdigest()
    current_pid = os.getpid()

    with _POOL_LOCK:
        if _POOL is not None and _POOL_CONN_HASH == conn_hash and _POOL_PID == current_pid:
            return _POOL
        if _POOL is not None:
            _close_pool_unlocked()

        from psycopg.conninfo import conninfo_to_dict
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        # Fail fast on malformed DSN/URI strings instead of blocking on PoolTimeout
        conninfo_to_dict(conninfo)

        min_size = max(0, int(getattr(Config, "DB_POOL_MIN_SIZE", 0)))
        max_size = max(min_size + 1, min(8, int(getattr(Config, "DB_POOL_MAX_SIZE", 4))))
        pool_timeout = float(max(5, int(getattr(Config, "DB_POOL_TIMEOUT_SECONDS", 15))))
        max_idle = float(max(30, int(getattr(Config, "DB_POOL_MAX_IDLE_SECONDS", 120))))
        max_lifetime = float(max(120, int(getattr(Config, "DB_POOL_MAX_LIFETIME_SECONDS", 1800))))

        # Neon PgBouncer (-pooler) rejects startup `options`; transaction-local
        # statement_timeout and UTC timezone are applied via set_config(..., true).
        pool = ConnectionPool(
            conninfo=conninfo,
            min_size=min_size,
            max_size=max_size,
            timeout=pool_timeout,
            max_idle=max_idle,
            max_lifetime=max_lifetime,
            reconnect_timeout=60.0,
            check=ConnectionPool.check_connection,
            open=True,
            kwargs={
                "autocommit": False,
                "row_factory": dict_row,
                **_build_conn_kwargs(),
            },
        )
        _POOL = pool
        _POOL_CONN_HASH = conn_hash
        _POOL_PID = current_pid
        return _POOL


def close_db_pool() -> None:
    """Safely close the shared database connection pool."""
    with _POOL_LOCK:
        _close_pool_unlocked()


atexit.register(close_db_pool)


@contextmanager
def get_db_connection() -> Iterator[Any]:
    """Acquire a pooled connection with transaction commit/rollback and pool return safety."""
    try:
        pool = init_db_pool()
    except DatabaseNotConfiguredError:
        raise
    except Exception as exc:
        raise DatabaseUnavailableError(f"Database pool initialization failed ({_sanitize_db_error(exc)}).") from exc

    try:
        with pool.connection() as conn:
            with conn.transaction():
                _apply_tx_timeout(conn)
                yield conn
    except (DatabaseNotConfiguredError, DatabaseUnavailableError):
        raise
    except Exception as exc:
        from psycopg import Error as PsycopgError
        from psycopg_pool import PoolTimeout

        if isinstance(exc, PoolTimeout):
            close_db_pool()
            raise DatabaseUnavailableError("Database connection pool timed out (PoolTimeout).") from exc
        if isinstance(exc, PsycopgError):
            raise
        raise DatabaseUnavailableError(f"Database connection error ({_sanitize_db_error(exc)}).") from exc


@contextmanager
def get_direct_connection() -> Iterator[Any]:
    """
    Acquire a direct (unpooled) connection for schema migrations and DDL.
    Uses DATABASE_URL_UNPOOLED when configured, falling back to DATABASE_URL.
    """
    conninfo = _normalize_conninfo(Config.DATABASE_URL_UNPOOLED) or _normalize_conninfo(Config.DATABASE_URL)
    if not conninfo:
        raise DatabaseNotConfiguredError("DATABASE_URL_UNPOOLED / DATABASE_URL is not configured on the backend.")

    import psycopg
    from psycopg.rows import dict_row

    try:
        conn = psycopg.connect(
            conninfo=conninfo,
            autocommit=False,
            row_factory=dict_row,
            **_build_conn_kwargs(),
        )
    except Exception as exc:
        raise DatabaseUnavailableError(f"Direct database connection failed ({_sanitize_db_error(exc)}).") from exc

    try:
        with conn.transaction():
            _apply_tx_timeout(conn)
            yield conn
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _probe_direct_error_hint() -> Optional[str]:
    """
    When ConnectionPool times out, attempt one bounded direct connection check to
    surface the sanitized underlying PostgreSQL reason (e.g. auth failed vs timeout).
    """
    conninfo = _normalize_conninfo(Config.DATABASE_URL)
    if not conninfo:
        return None
    import psycopg
    try:
        with psycopg.connect(conninfo=conninfo, connect_timeout=min(8, max(5, int(getattr(Config, "DB_CONNECT_TIMEOUT_SECONDS", 12))))) as conn:
            conn.execute("SELECT 1")
        return "PoolTimeout cleared on retry"
    except Exception as exc:
        return _sanitize_db_error(exc)


def check_database_health() -> Dict[str, Any]:
    """Execute SELECT 1 and verify expected schema tables without leaking credentials."""
    if not is_database_configured():
        return {
            "status": "not_configured",
            "configured": False,
            "connected": False,
            "select_1": None,
            "tables_present": [],
            "error": "DATABASE_URL is not configured on the backend.",
        }

    started = time.perf_counter()
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                row = cur.fetchone()
                select_ok = int(row["ok"]) if row and "ok" in row else None

                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = ANY(%s)
                    ORDER BY table_name
                    """,
                    (["cities", "monitoring_stations", "aqi_readings", "pollutant_readings"],),
                )
                tables = [r["table_name"] for r in cur.fetchall()]
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        is_connected = select_ok == 1
        return {
            "status": "connected" if is_connected else "configured_unavailable",
            "configured": True,
            "connected": is_connected,
            "select_1": select_ok,
            "latency_ms": elapsed_ms,
            "tables_present": tables,
            "schema_ready": len(tables) == 4,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        safe_err = _sanitize_db_error(exc)
        if "PoolTimeout" in str(exc):
            hint = _probe_direct_error_hint()
            if hint:
                safe_err = f"PoolTimeout ({hint})"
        return {
            "status": "configured_unavailable",
            "configured": True,
            "connected": False,
            "select_1": None,
            "latency_ms": elapsed_ms,
            "tables_present": [],
            "error": f"Database health check failed ({safe_err}).",
        }
