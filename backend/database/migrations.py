"""
AeroPulse Versioned PostgreSQL Migration Runner & Geographic Reference Seeder.
- Migrations are tracked in `schema_migrations` and safe to re-run.
- Seeds ONLY static city & station reference metadata from `data/cities.json`
  (never inserts fabricated AQI or pollutant readings).
"""

import os
import sys
from typing import Dict, Any, List

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from providers import load_demo_cities
from database.connection import get_direct_connection

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def run_migrations() -> Dict[str, Any]:
    """Apply all unapplied `.sql` migration files in version order over a direct connection."""
    if not os.path.isdir(MIGRATIONS_DIR):
        return {"applied": [], "skipped": []}

    sql_files = sorted(f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(".sql"))
    applied: List[str] = []
    skipped: List[str] = []

    with get_direct_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
            cur.execute("SELECT version FROM schema_migrations")
            existing = {row["version"] for row in cur.fetchall()}

            for filename in sql_files:
                if filename in existing:
                    skipped.append(filename)
                    continue
                path = os.path.join(MIGRATIONS_DIR, filename)
                with open(path, "r", encoding="utf-8") as fh:
                    sql_script = fh.read()
                cur.execute(sql_script)
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s) ON CONFLICT (version) DO NOTHING",
                    (filename,),
                )
                applied.append(filename)

    return {"applied": applied, "skipped": skipped}


def seed_reference_catalog() -> Dict[str, int]:
    """
    Idempotently populate `cities` and `monitoring_stations` geographic metadata
    from `data/cities.json` without inserting fabricated AQI readings.
    """
    cities = load_demo_cities()
    cities_inserted = 0
    stations_inserted = 0

    with get_direct_connection() as conn:
        with conn.cursor() as cur:
            for slug, cobj in cities.items():
                coords = cobj.get("coords") or [0.0, 0.0]
                cur.execute(
                    """
                    INSERT INTO cities (city_slug, city_name, state, country, latitude, longitude)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (city_slug) DO UPDATE SET
                        city_name = EXCLUDED.city_name,
                        state = EXCLUDED.state,
                        country = EXCLUDED.country,
                        latitude = EXCLUDED.latitude,
                        longitude = EXCLUDED.longitude
                    RETURNING id, (xmax = 0) AS inserted
                    """,
                    (
                        slug,
                        cobj["name"],
                        cobj.get("state") or "",
                        cobj["country"],
                        float(coords[0]),
                        float(coords[1]),
                    ),
                )
                city_row = cur.fetchone()
                city_db_id = city_row["id"]
                if city_row.get("inserted"):
                    cities_inserted += 1

                for st in cobj.get("stations") or []:
                    scoords = st.get("coords") or coords
                    cur.execute(
                        """
                        INSERT INTO monitoring_stations
                            (city_id, station_name, station_code, latitude, longitude, data_source)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (station_code) DO UPDATE SET
                            city_id = EXCLUDED.city_id,
                            station_name = EXCLUDED.station_name,
                            latitude = EXCLUDED.latitude,
                            longitude = EXCLUDED.longitude
                        RETURNING (xmax = 0) AS inserted
                        """,
                        (
                            city_db_id,
                            st["name"],
                            st["id"],
                            float(scoords[0]),
                            float(scoords[1]),
                            "aeropulse_catalog",
                        ),
                    )
                    st_row = cur.fetchone()
                    if st_row and st_row.get("inserted"):
                        stations_inserted += 1

    return {"cities_inserted": cities_inserted, "stations_inserted": stations_inserted}


if __name__ == "__main__":
    import json
    import sys

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    mig_res = run_migrations()
    seed_res = seed_reference_catalog()
    print(json.dumps({"migrations": mig_res, "catalog": seed_res}, indent=2))
