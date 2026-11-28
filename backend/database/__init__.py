"""
AeroPulse Neon PostgreSQL Database Package.
"""

from database.connection import (
    DatabaseNotConfiguredError,
    DatabaseUnavailableError,
    check_database_health,
    close_db_pool,
    get_db_connection,
    get_direct_connection,
    init_db_pool,
    is_database_configured,
)
from database.migrations import run_migrations, seed_reference_catalog
from database.repositories import (
    delete_test_reading,
    get_historical_aqi_readings,
    list_cities_from_db,
    list_stations_from_db,
    resolve_city_row,
    save_aqi_reading,
)

__all__ = [
    "DatabaseNotConfiguredError",
    "DatabaseUnavailableError",
    "check_database_health",
    "close_db_pool",
    "delete_test_reading",
    "get_db_connection",
    "get_direct_connection",
    "get_historical_aqi_readings",
    "init_db_pool",
    "is_database_configured",
    "list_cities_from_db",
    "list_stations_from_db",
    "resolve_city_row",
    "run_migrations",
    "save_aqi_reading",
    "seed_reference_catalog",
]
