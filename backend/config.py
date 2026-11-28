"""
AeroPulse Backend Configuration
Loads environment variables safely without exposing secrets.
"""

import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Load .env.local first (if created by Neon CLI), then .env, preserving OS environment variables
load_dotenv(os.path.join(BASE_DIR, ".env.local"), override=False)
load_dotenv(os.path.join(BASE_DIR, ".env"), override=False)


class Config:
    APP_NAME = "AeroPulse Urban Air Quality Intelligence Engine"
    VERSION = "2.0.0"
    PORT = int(os.environ.get("PORT", 5000))
    DEBUG = os.environ.get("FLASK_DEBUG", "false").lower() == "true"

    DATA_DIR = os.path.join(BASE_DIR, "data")
    FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

    # Neon PostgreSQL Configuration (backend-only)
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
    DATABASE_URL_UNPOOLED = os.environ.get("DATABASE_URL_UNPOOLED", "").strip()
    DB_CONNECT_TIMEOUT_SECONDS = int(os.environ.get("DB_CONNECT_TIMEOUT_SECONDS", "12"))
    DB_POOL_TIMEOUT_SECONDS = int(os.environ.get("DB_POOL_TIMEOUT_SECONDS", "15"))
    DB_STATEMENT_TIMEOUT_MS = int(os.environ.get("DB_STATEMENT_TIMEOUT_MS", "8000"))
    DB_POOL_MIN_SIZE = int(os.environ.get("DB_POOL_MIN_SIZE", "0"))
    DB_POOL_MAX_SIZE = int(os.environ.get("DB_POOL_MAX_SIZE", "4"))
    DB_POOL_MAX_IDLE_SECONDS = int(os.environ.get("DB_POOL_MAX_IDLE_SECONDS", "120"))
    DB_POOL_MAX_LIFETIME_SECONDS = int(os.environ.get("DB_POOL_MAX_LIFETIME_SECONDS", "1800"))
    DB_AUTO_MIGRATE = os.environ.get("DB_AUTO_MIGRATE", "false").lower() == "true"

    # External Provider Credentials & AI Settings (optional, backend-only)
    GEMINI_PROVIDER = os.environ.get("GEMINI_PROVIDER", "auto").strip().lower()
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen").strip()
    GEMINI_TIMEOUT_SECONDS = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", "30.0"))
    GEMINI_MAX_RETRIES = int(os.environ.get("GEMINI_MAX_RETRIES", "2"))
    AI_MAX_HISTORY_TURNS = int(os.environ.get("AI_MAX_HISTORY_TURNS", "12"))
    AI_RATE_LIMIT_PER_MIN = int(os.environ.get("AI_RATE_LIMIT_PER_MIN", "30"))
    OPENAQ_API_KEY = os.environ.get("OPENAQ_API_KEY", "").strip()
    WEATHERAPI_KEY = os.environ.get("WEATHERAPI_KEY", "").strip()

    # Live provider settings
    ALLOW_LIVE_PROVIDERS = os.environ.get("ALLOW_LIVE_PROVIDERS", "true").lower() == "true"
    HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", "8.0"))

    # Optional Google Cloud integration flags (only active if explicitly configured)
    GCP_PROJECT_ID = (os.environ.get("GCP_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT") or "").strip()
    GCP_LOCATION = (os.environ.get("GCP_LOCATION") or os.environ.get("GOOGLE_CLOUD_LOCATION") or "").strip()
    GOOGLE_GENAI_USE_VERTEXAI = os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "false").lower() == "true"
    BIGQUERY_DATASET = os.environ.get("BIGQUERY_DATASET", "").strip()
