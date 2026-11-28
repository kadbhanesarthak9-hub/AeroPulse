"""
AeroPulse PostgreSQL Repositories (parameterized SQL queries only).
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from database.connection import get_db_connection

VALID_STANDARDS = {"epa", "in", "eu", "who"}
VALID_MEASUREMENT_TYPES = {"observed", "forecast", "demo_baseline", "test_verification"}


def _parse_utc_timestamp(raw_ts: Optional[str]) -> datetime:
    if not raw_ts:
        return datetime.now(timezone.utc)
    if not isinstance(raw_ts, str):
        raise ValueError("recorded_at must be an ISO-8601 timestamp string.")
    cleaned = raw_ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_optional_float(val: Any, name: str) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"Pollutant '{name}' must be a numeric value or null.")
    f = float(val)
    if f < 0:
        raise ValueError(f"Pollutant '{name}' must not be negative.")
    return f


def resolve_city_row(city_ref: Any) -> Optional[Dict[str, Any]]:
    """Resolve city row by integer DB id (`1` / `'1'`), slug (`'pune'`), or name (`'Pune'`)."""
    if city_ref is None:
        return None
    ref_str = str(city_ref).strip()
    if not ref_str:
        return None

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if ref_str.isdigit():
                cur.execute(
                    """
                    SELECT id, city_slug, city_name, state, country, latitude, longitude, created_at
                    FROM cities
                    WHERE id = %s
                    """,
                    (int(ref_str),),
                )
            else:
                cur.execute(
                    """
                    SELECT id, city_slug, city_name, state, country, latitude, longitude, created_at
                    FROM cities
                    WHERE city_slug = %s OR LOWER(city_name) = %s
                    LIMIT 1
                    """,
                    (ref_str.lower(), ref_str.lower()),
                )
            row = cur.fetchone()
            return dict(row) if row else None


def list_cities_from_db() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    c.id,
                    c.city_slug,
                    c.city_name,
                    c.state,
                    c.country,
                    c.latitude,
                    c.longitude,
                    c.created_at,
                    COUNT(ms.id)::INTEGER AS station_count
                FROM cities c
                LEFT JOIN monitoring_stations ms ON ms.city_id = c.id
                GROUP BY c.id
                ORDER BY c.id ASC
                """
            )
            return [dict(r) for r in cur.fetchall()]


def list_stations_from_db(
    city_id: Optional[int] = None,
    city_slug: Optional[str] = None,
) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if city_id is not None:
                cur.execute(
                    """
                    SELECT ms.id, ms.city_id, c.city_slug, c.city_name,
                           ms.station_name, ms.station_code, ms.latitude, ms.longitude,
                           ms.data_source, ms.created_at
                    FROM monitoring_stations ms
                    JOIN cities c ON c.id = ms.city_id
                    WHERE ms.city_id = %s
                    ORDER BY ms.id ASC
                    """,
                    (int(city_id),),
                )
            elif city_slug and city_slug != "all":
                cur.execute(
                    """
                    SELECT ms.id, ms.city_id, c.city_slug, c.city_name,
                           ms.station_name, ms.station_code, ms.latitude, ms.longitude,
                           ms.data_source, ms.created_at
                    FROM monitoring_stations ms
                    JOIN cities c ON c.id = ms.city_id
                    WHERE c.city_slug = %s OR LOWER(c.city_name) = %s
                    ORDER BY ms.id ASC
                    """,
                    (city_slug.lower(), city_slug.lower()),
                )
            else:
                cur.execute(
                    """
                    SELECT ms.id, ms.city_id, c.city_slug, c.city_name,
                           ms.station_name, ms.station_code, ms.latitude, ms.longitude,
                           ms.data_source, ms.created_at
                    FROM monitoring_stations ms
                    JOIN cities c ON c.id = ms.city_id
                    ORDER BY ms.city_id ASC, ms.id ASC
                    """
                )
            return [dict(r) for r in cur.fetchall()]


def save_aqi_reading(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    """
    Validate and atomically persist an AQI reading + optional pollutant_readings row.
    Returns (reading_record, created_bool). Duplicate readings return (existing_record, False).
    """
    city_ref = payload.get("city_id") if payload.get("city_id") is not None else payload.get("city")
    city_row = resolve_city_row(city_ref)
    if not city_row:
        raise KeyError(f"Unknown city '{city_ref}'")

    aqi_val = payload.get("aqi_value")
    if aqi_val is not None:
        if isinstance(aqi_val, bool) or not isinstance(aqi_val, int) or aqi_val < 0:
            raise ValueError("aqi_value must be a non-negative integer or null.")

    aqi_category = str(payload.get("aqi_category") or "Unavailable").strip()
    if not aqi_category or len(aqi_category) > 80:
        raise ValueError("aqi_category must be 1-80 characters.")

    aqi_standard = str(payload.get("aqi_standard") or "epa").strip().lower()
    if aqi_standard not in VALID_STANDARDS:
        raise ValueError(f"Invalid aqi_standard '{aqi_standard}'. Valid options: epa, in, eu, who.")

    measurement_type = str(payload.get("measurement_type") or "observed").strip().lower()
    if measurement_type not in VALID_MEASUREMENT_TYPES:
        raise ValueError(f"Invalid measurement_type '{measurement_type}'.")

    data_source = str(payload.get("data_source") or "").strip()
    if not data_source or len(data_source) > 120:
        raise ValueError("data_source must be a non-empty string (<= 120 chars).")

    recorded_at = _parse_utc_timestamp(payload.get("recorded_at"))

    pollutants_in = payload.get("pollutants") or {}
    if not isinstance(pollutants_in, dict):
        raise ValueError("pollutants must be an object.")

    pm25 = _to_optional_float(pollutants_in.get("pm25"), "pm25")
    pm10 = _to_optional_float(pollutants_in.get("pm10"), "pm10")
    no2 = _to_optional_float(pollutants_in.get("no2"), "no2")
    so2 = _to_optional_float(pollutants_in.get("so2"), "so2")
    co = _to_optional_float(pollutants_in.get("co"), "co")
    o3 = _to_optional_float(pollutants_in.get("o3"), "o3")

    station_db_id: Optional[int] = None
    raw_station_id = payload.get("station_id")
    raw_station_code = payload.get("station_code")

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if raw_station_id is not None:
                cur.execute(
                    "SELECT id FROM monitoring_stations WHERE id = %s AND city_id = %s",
                    (int(raw_station_id), city_row["id"]),
                )
                srow = cur.fetchone()
                if not srow:
                    raise KeyError(f"Unknown station_id '{raw_station_id}' for city '{city_row['city_slug']}'")
                station_db_id = srow["id"]
            elif raw_station_code:
                cur.execute(
                    "SELECT id FROM monitoring_stations WHERE station_code = %s AND city_id = %s",
                    (str(raw_station_code).strip(), city_row["id"]),
                )
                srow = cur.fetchone()
                if not srow:
                    raise KeyError(f"Unknown station_code '{raw_station_code}' for city '{city_row['city_slug']}'")
                station_db_id = srow["id"]

            cur.execute(
                """
                INSERT INTO aqi_readings (
                    city_id, station_id, aqi_value, aqi_category,
                    aqi_standard, measurement_type, data_source, recorded_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING id, city_id, station_id, aqi_value, aqi_category,
                          aqi_standard, measurement_type, data_source, recorded_at, created_at
                """,
                (
                    city_row["id"],
                    station_db_id,
                    aqi_val,
                    aqi_category,
                    aqi_standard,
                    measurement_type,
                    data_source,
                    recorded_at,
                ),
            )
            inserted_row = cur.fetchone()
            if inserted_row:
                reading_id = inserted_row["id"]
                cur.execute(
                    """
                    INSERT INTO pollutant_readings (
                        aqi_reading_id, pm25, pm10, no2, so2, co, o3, recorded_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (aqi_reading_id) DO NOTHING
                    RETURNING id, pm25, pm10, no2, so2, co, o3, recorded_at
                    """,
                    (reading_id, pm25, pm10, no2, so2, co, o3, recorded_at),
                )
                pol_row = cur.fetchone()
                rec = dict(inserted_row)
                rec["recorded_at"] = rec["recorded_at"].astimezone(timezone.utc).isoformat()
                rec["created_at"] = rec["created_at"].astimezone(timezone.utc).isoformat()
                rec["city_slug"] = city_row["city_slug"]
                rec["city_name"] = city_row["city_name"]
                rec["pollutants"] = {
                    "pm25": pol_row["pm25"] if pol_row else pm25,
                    "pm10": pol_row["pm10"] if pol_row else pm10,
                    "no2": pol_row["no2"] if pol_row else no2,
                    "so2": pol_row["so2"] if pol_row else so2,
                    "co": pol_row["co"] if pol_row else co,
                    "o3": pol_row["o3"] if pol_row else o3,
                }
                return rec, True

            # Duplicate detected via uq_aqi_readings_dedup: return existing record
            cur.execute(
                """
                SELECT ar.id, ar.city_id, ar.station_id, ar.aqi_value, ar.aqi_category,
                       ar.aqi_standard, ar.measurement_type, ar.data_source, ar.recorded_at, ar.created_at,
                       pr.pm25, pr.pm10, pr.no2, pr.so2, pr.co, pr.o3
                FROM aqi_readings ar
                LEFT JOIN pollutant_readings pr ON pr.aqi_reading_id = ar.id
                WHERE ar.city_id = %s
                  AND COALESCE(ar.station_id, 0) = COALESCE(%s, 0)
                  AND ar.aqi_standard = %s
                  AND ar.measurement_type = %s
                  AND ar.data_source = %s
                  AND ar.recorded_at = %s
                LIMIT 1
                """,
                (city_row["id"], station_db_id, aqi_standard, measurement_type, data_source, recorded_at),
            )
            existing = dict(cur.fetchone())
            existing["recorded_at"] = existing["recorded_at"].astimezone(timezone.utc).isoformat()
            existing["created_at"] = existing["created_at"].astimezone(timezone.utc).isoformat()
            existing["city_slug"] = city_row["city_slug"]
            existing["city_name"] = city_row["city_name"]
            existing["pollutants"] = {
                k: existing.pop(k, None) for k in ("pm25", "pm10", "no2", "so2", "co", "o3")
            }
            return existing, False


def get_historical_aqi_readings(
    city_ref: Any,
    standard: Optional[str] = "epa",
    measurement_type: Optional[str] = None,
    limit: int = 48,
) -> List[Dict[str, Any]]:
    city_row = resolve_city_row(city_ref)
    if not city_row:
        raise KeyError(f"Unknown city '{city_ref}'")

    capped_limit = max(1, min(200, int(limit)))
    clauses = ["ar.city_id = %s"]
    params: List[Any] = [city_row["id"]]

    if standard:
        std = standard.strip().lower()
        if std not in VALID_STANDARDS:
            raise ValueError(f"Invalid aqi_standard '{std}'.")
        clauses.append("ar.aqi_standard = %s")
        params.append(std)

    if measurement_type:
        mt = measurement_type.strip().lower()
        if mt not in VALID_MEASUREMENT_TYPES:
            raise ValueError(f"Invalid measurement_type '{mt}'.")
        clauses.append("ar.measurement_type = %s")
        params.append(mt)

    where_sql = " AND ".join(clauses)
    params.append(capped_limit)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT ar.id, ar.city_id, c.city_slug, c.city_name,
                       ar.station_id, ms.station_code, ms.station_name,
                       ar.aqi_value, ar.aqi_category, ar.aqi_standard,
                       ar.measurement_type, ar.data_source, ar.recorded_at, ar.created_at,
                       pr.pm25, pr.pm10, pr.no2, pr.so2, pr.co, pr.o3
                FROM aqi_readings ar
                JOIN cities c ON c.id = ar.city_id
                LEFT JOIN monitoring_stations ms ON ms.id = ar.station_id
                LEFT JOIN pollutant_readings pr ON pr.aqi_reading_id = ar.id
                WHERE {where_sql}
                ORDER BY ar.recorded_at DESC, ar.id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            results: List[Dict[str, Any]] = []
            for row in cur.fetchall():
                rec = dict(row)
                rec["recorded_at"] = rec["recorded_at"].astimezone(timezone.utc).isoformat()
                rec["created_at"] = rec["created_at"].astimezone(timezone.utc).isoformat()
                rec["pollutants"] = {
                    k: rec.pop(k, None) for k in ("pm25", "pm10", "no2", "so2", "co", "o3")
                }
                results.append(rec)
            return results


def delete_test_reading(reading_id: int) -> bool:
    """Safely delete ONLY records marked measurement_type='test_verification'."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM aqi_readings
                WHERE id = %s AND measurement_type = 'test_verification'
                RETURNING id
                """,
                (int(reading_id),),
            )
            return cur.fetchone() is not None
