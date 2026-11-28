# AeroPulse REST API Contract (v2.0)

Base URL (local): `http://127.0.0.1:5000`

---

### 1. Health & Capabilities
**`GET /health`**

Returns server status and boolean capability flags (without exposing secret values).

```json
{
  "status": "ok",
  "service": "AeroPulse Urban Air Quality Intelligence Engine",
  "version": "2.0.0",
  "capabilities": {
    "gemini_configured": false,
    "gemini_model": null,
    "openaq_configured": false,
    "weatherapi_configured": false,
    "live_open_meteo_enabled": true
  }
}
```

### 2. Supported AQI Standards
**`GET /api/aqi/standards`**

Documents `epa`, `in`, `eu`, and `who` scales, calculation summaries, and averaging-window limitations.

### 3. Supported Cities
**`GET /api/cities?standard=epa`**

Returns all 12 supported urban air basins with AQI recalculated under the requested standard.

### 4. Current Air Quality Telemetry
**`GET /api/aqi/current?city={cityId}&standard={epa|in|eu|who}&source={demo|live}`**

- `source=demo`: Returns curated simulation baseline from `data/cities.json` with `data_mode: "demo"`.
- `source=live`: Queries Open-Meteo Air Quality & Weather APIs with `data_mode: "live"`. If upstream fails, returns `data_mode: "unavailable"` with `aqi: null`—never silently replacing failures with fake live numbers.

### 5. Monitoring Stations
**`GET /api/stations?city_id={1}`** or **`GET /api/aqi/stations?city={cityId|all}&standard={epa|in|eu|who}`**

Returns station metadata, coordinates, hardware, status (`Online`, `Stale`, `Offline`), and computed AQI (`null` for `Offline` nodes), plus `database_stations` metadata when PostgreSQL is configured.

### 6. Historical Series & 24h Forecast
**`GET /api/aqi/history?city={cityId}&city_id={1}&range={24h|7d|30d}&standard={epa|in|eu|who}&source={demo|live}`**

Strictly separates `historical` (`data_mode: "demo_historical"` or `"historical"`) from `forecast` (`data_mode: "demo_forecast"` or `"forecast"`), and attaches `database_history` (`data_mode: "database_observed"`) when persistent observed readings exist in Neon PostgreSQL.

### 6b. Database Health & Persistent AQI Readings
- **`GET /api/health/database`**: Executes `SELECT 1` and verifies schema tables (`cities`, `monitoring_stations`, `aqi_readings`, `pollutant_readings`). Returns `200` when connected or `503` when `DATABASE_URL` is unconfigured/unreachable.
- **`GET /api/aqi/readings?city_id={1}&standard={epa|in|eu|who}&measurement_type={observed|forecast|demo_baseline|test_verification}&limit=25`**: Retrieves stored AQI + pollutant readings in UTC.
- **`POST /api/aqi/readings`**: Atomically persists an AQI reading and pollutant breakdown with duplicate protection (`ON CONFLICT DO NOTHING`).
- **`DELETE /api/aqi/readings/{id}`**: Removes only records marked `measurement_type: "test_verification"`.

### 7. Cross-City Comparison
**`GET /api/compare?cities=pune,mumbai,delhi&standard=in&source=demo`**

Compares 2 to 4 cities under one compatible AQI standard and returns `comparability_warning` if data modes differ.

### 8. AI Air Copilot
**`POST /api/assistant/chat`**

Request:
```json
{
  "message": "Compare Pune and Mumbai",
  "history": [
    { "role": "user", "content": "What is AQI?" },
    { "role": "assistant", "content": "AQI stands for Air Quality Index..." }
  ],
  "session_id": "ap-sess-1234",
  "city": "pune",
  "standard": "in",
  "source": "demo"
}
```

Response (`200 OK`):
```json
{
  "success": true,
  "mode": "gemini",
  "provider": "google_ai_studio",
  "model": "gemini-4-hydrogen",
  "reply": "...",
  "session_id": "ap-sess-1234",
  "intent": "city_comparison",
  "gemini_configured": true,
  "data_mode": "demo"
}
```

Uses Google Gemini (`google-genai` SDK with `GEMINI_PROVIDER=google_ai_studio` or `vertex_ai`) when configured; otherwise runs the clearly labelled Demo AI Mode (`mode: "demo"`). Upstream failures return structured `429`/`502`/`503`/`504` JSON (`success: false`, `mode: "error"`) without exposing secrets.
