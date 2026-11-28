"""
AeroPulse Neon PostgreSQL Connection Pool & Health Checks.
Never logs or exposes DATABASE_URL credentials.
Degrades gracefully when DATABASE_URL is absent or PostgreSQL is unreachable.
"""

import atexit
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from config import Config

_POOL_LOCK = threading.Lock()
_POOL = None


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when DATABASE_URL is not configured."""


class DatabaseUnavailableError(RuntimeError):
    """Raised when PostgreSQL cannot be reached or times out."""


def is_database_configured() -> bool:
    return bool(Config.DATABASE_URL)


def _build_conn_kwargs() -> Dict[str, Any]:
    return {
        "connect_timeout": max(2, int(Config.DB_CONNECT_TIMEOUT_SECONDS)),
    }


def _apply_tx_timeout(conn: Any) -> None:
    """Apply transaction-local timeout & UTC timezone inside an active transaction."""
    timeout_ms = max(1000, int(Config.DB_STATEMENT_TIMEOUT_MS))
    conn.execute(
        "SELECT set_config('statement_timeout', %s, true), set_config('TimeZone', 'UTC', true)",
        (f"{timeout_ms}ms",),
    )


def init_db_pool():
    """Initialize or return the shared psycopg ConnectionPool."""
    global _POOL
    if not is_database_configured():
        raise DatabaseNotConfiguredError("DATABASE_URL is not configured on the backend.")

    with _POOL_LOCK:
        if _POOL is not None:
            return _POOL
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        # Neon PgBouncer (-pooler) rejects startup `options`; transaction-local
        # statement_timeout and UTC timezone are applied via set_config(..., true).
        pool = ConnectionPool(
            conninfo=Config.DATABASE_URL,
            min_size=max(1, int(Config.DB_POOL_MIN_SIZE)),
            max_size=max(2, int(Config.DB_POOL_MAX_SIZE)),
            timeout=float(max(2, int(Config.DB_CONNECT_TIMEOUT_SECONDS))),
            open=True,
            kwargs={
                "autocommit": False,
                "row_factory": dict_row,
                **_build_conn_kwargs(),
            },
        )
        _POOL = pool
        return _POOL


def close_db_pool() -> None:
    """Safely close the shared database connection pool."""
    global _POOL
    with _POOL_LOCK:
        if _POOL is not None:
            try:
                _POOL.close()
            except Exception:
                pass
            _POOL = None


atexit.register(close_db_pool)


@contextmanager
def get_db_connection() -> Iterator[Any]:
    """Acquire a pooled connection with transaction commit/rollback safety."""
    try:
        pool = init_db_pool()
    except DatabaseNotConfiguredError:
        raise
    except Exception as exc:
        raise DatabaseUnavailableError(f"Database pool initialization failed ({type(exc).__name__}).") from exc

    try:
        with pool.connection() as conn:
            with conn.transaction():
                _apply_tx_timeout(conn)
                yield conn
    except (DatabaseNotConfiguredError, DatabaseUnavailableError):
        raise
    except Exception as exc:
        from psycopg import Error as PsycopgError
        if isinstance(exc, PsycopgError):
            raise
        raise DatabaseUnavailableError(f"Database connection error ({type(exc).__name__}).") from exc


@contextmanager
def get_direct_connection() -> Iterator[Any]:
    """
    Acquire a direct (unpooled) connection for schema migrations and DDL.
    Uses DATABASE_URL_UNPOOLED when configured, falling back to DATABASE_URL.
    """
    conninfo = Config.DATABASE_URL_UNPOOLED or Config.DATABASE_URL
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
        raise DatabaseUnavailableError(f"Direct database connection failed ({type(exc).__name__}).") from exc

    try:
        with conn.transaction():
            _apply_tx_timeout(conn)
            yield conn
    finally:
        try:
            conn.close()
        except Exception:
            pass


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
        return {
            "status": "configured_unavailable",
            "configured": True,
            "connected": False,
            "select_1": None,
            "latency_ms": elapsed_ms,
            "tables_present": [],
            "error": f"Database health check failed ({type(exc).__name__}).",
        }
