"""
AeroPulse REST API Routes with Input Validation, Rate Limiting & Clean Error Handling.
"""

import re
import time
import threading
from collections import deque
from typing import Optional
from flask import Blueprint, request, jsonify
from config import Config
from aqi_engine import get_standards_documentation
from providers import (
    OPENAQ_FRESHNESS_HOURS,
    fetch_openaq_live_stations,
    get_city_telemetry,
    load_demo_cities,
)
from forecast_engine import get_history_and_forecast
from ai_copilot import generate_copilot_reply, get_gemini_runtime_status, resolve_gemini_provider
from database import (
    DatabaseNotConfiguredError,
    DatabaseUnavailableError,
    check_database_health,
    delete_test_reading,
    get_historical_aqi_readings,
    is_database_configured,
    list_cities_from_db,
    list_stations_from_db,
    resolve_city_row,
    save_aqi_reading,
)

api_bp = Blueprint("api", __name__)

VALID_STANDARDS = {"epa", "in", "eu", "who"}
VALID_SOURCES = {"demo", "live"}
VALID_RANGES = {"24h", "7d", "30d"}

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS = {}


def _check_rate_limit(bucket_key: str) -> bool:
    """Sliding 60s window rate limiter; returns True when allowed, False when exceeded."""
    limit = max(1, Config.AI_RATE_LIMIT_PER_MIN)
    now = time.monotonic()
    with _RATE_LIMIT_LOCK:
        dq = _RATE_LIMIT_BUCKETS.get(bucket_key)
        if dq is None:
            dq = deque()
            _RATE_LIMIT_BUCKETS[bucket_key] = dq
        while dq and now - dq[0] >= 60.0:
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        return True


def _parse_common_params():
    city_id = (request.args.get("city") or "new-york").strip().lower()
    standard = (request.args.get("standard") or "epa").strip().lower()
    source = (request.args.get("source") or "demo").strip().lower()
    if standard not in VALID_STANDARDS:
        return None, None, None, (jsonify({"error": f"Invalid AQI standard '{standard}'. Valid options: epa, in, eu, who."}), 400)
    if source not in VALID_SOURCES:
        return None, None, None, (jsonify({"error": f"Invalid source mode '{source}'. Valid options: demo, live."}), 400)
    return city_id, standard, source, None


_HEALTH_DB_CACHE_TTL_SECONDS = 30.0
_HEALTH_DB_CACHE_LOCK = threading.Lock()
_HEALTH_DB_CACHE: dict = {"ts": 0.0, "value": None}


def _get_cached_db_health() -> dict:
    now = time.monotonic()
    with _HEALTH_DB_CACHE_LOCK:
        cached = _HEALTH_DB_CACHE.get("value")
        if cached is not None and cached.get("connected") and (now - _HEALTH_DB_CACHE["ts"]) < _HEALTH_DB_CACHE_TTL_SECONDS:
            return cached
    fresh = check_database_health()
    if fresh.get("connected"):
        with _HEALTH_DB_CACHE_LOCK:
            _HEALTH_DB_CACHE["ts"] = time.monotonic()
            _HEALTH_DB_CACHE["value"] = fresh
    return fresh


@api_bp.route("/health", methods=["GET"])
def health():
    g_status = get_gemini_runtime_status()
    db_configured = is_database_configured()
    if db_configured:
        db_health = _get_cached_db_health()
        db_status = db_health.get("status", "configured_unavailable")
        db_connected = bool(db_health.get("connected"))
        db_schema_ready = bool(db_health.get("schema_ready"))
    else:
        db_status = "not_configured"
        db_connected = False
        db_schema_ready = False

    return jsonify({
        "status": "ok",
        "service": Config.APP_NAME,
        "version": Config.VERSION,
        "capabilities": {
            "database_configured": db_configured,
            "database_status": db_status,
            "database_connected": db_connected,
            "database_schema_ready": db_schema_ready,
            "gemini_configured": g_status["gemini_configured"],
            "gemini_verified": g_status["gemini_verified"],
            "gemini_status": g_status["gemini_status"],
            "gemini_provider": g_status["gemini_provider"],
            "gemini_model": g_status["gemini_model"],
            "gemini_last_error": g_status["gemini_last_error"],
            "gemini_retry_after": g_status["gemini_retry_after"],
            "gemini_quota_exhausted": g_status["gemini_quota_exhausted"],
            "openaq_configured": bool(Config.OPENAQ_API_KEY),
            "weatherapi_configured": bool(Config.WEATHERAPI_KEY),
            "live_open_meteo_enabled": Config.ALLOW_LIVE_PROVIDERS,
        },
    }), 200


@api_bp.route("/api/health/database", methods=["GET"])
def database_health():
    status = check_database_health()
    http_code = 200 if status.get("connected") else 503
    return jsonify(status), http_code


@api_bp.route("/api/aqi/standards", methods=["GET"])
def get_standards():
    return jsonify(get_standards_documentation()), 200


@api_bp.route("/api/cities", methods=["GET"])
def list_cities():
    standard = (request.args.get("standard") or "epa").strip().lower()
    if standard not in VALID_STANDARDS:
        return jsonify({"error": f"Invalid standard '{standard}'"}), 400
    cities = load_demo_cities()
    db_city_map = {}
    if is_database_configured():
        try:
            for crow in list_cities_from_db():
                db_city_map[crow["city_slug"]] = crow["id"]
        except Exception:
            db_city_map = {}

    summaries = []
    for cid in cities:
        t = get_city_telemetry(cid, standard=standard, source_mode="demo")
        item = {
            "id": t["id"],
            "name": t["name"],
            "state": t["state"],
            "country": t["country"],
            "coords": t["coords"],
            "aqi": t["aqi"],
            "status": t["status"],
            "statusClass": t["statusClass"],
            "primaryPollutant": t["primaryPollutant"],
            "stationCount": len(t["stations"]),
        }
        if cid in db_city_map:
            item["city_id"] = db_city_map[cid]
        summaries.append(item)
    return jsonify({"cities": summaries, "standard": standard, "data_mode": "demo"}), 200


@api_bp.route("/api/aqi/current", methods=["GET"])
def get_current_aqi():
    city_id, standard, source, err = _parse_common_params()
    if err:
        return err
    try:
        data = get_city_telemetry(city_id, standard=standard, source_mode=source)
        # Best-effort persistence of genuine live observations only (never demo data)
        if source == "live" and data.get("data_mode") == "live" and is_database_configured():
            try:
                pol = data.get("pollutants") or {}
                save_aqi_reading({
                    "city": city_id,
                    "aqi_value": data.get("aqi"),
                    "aqi_category": data.get("status") or "Unavailable",
                    "aqi_standard": standard,
                    "measurement_type": "observed",
                    "data_source": data.get("data_source") or "Open-Meteo",
                    "recorded_at": data.get("lastUpdated"),
                    "pollutants": {
                        k: (pol.get(k) or {}).get("value")
                        for k in ("pm25", "pm10", "no2", "so2", "co", "o3")
                    },
                })
            except Exception:
                pass
        return jsonify(data), 200
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404


def _resolve_requested_city_slug(raw_city: Optional[str], raw_city_id: Optional[str], cities: dict) -> Optional[str]:
    if raw_city_id is not None and str(raw_city_id).strip():
        cid_str = str(raw_city_id).strip()
        if is_database_configured():
            try:
                crow = resolve_city_row(cid_str)
                if crow and crow["city_slug"] in cities:
                    return crow["city_slug"]
            except Exception:
                pass
        # Deterministic fallback mapping by 1-based catalog order if DB isn't seeded/configured
        if cid_str.isdigit():
            idx = int(cid_str) - 1
            ordered = list(cities.keys())
            if 0 <= idx < len(ordered):
                return ordered[idx]
        if cid_str.lower() in cities:
            return cid_str.lower()
        return None
    slug = (raw_city or "new-york").strip().lower()
    return slug if slug in cities else None


@api_bp.route("/api/stations", methods=["GET"])
@api_bp.route("/api/aqi/stations", methods=["GET"])
def get_stations():
    raw_city_id = request.args.get("city_id")
    city_param = (request.args.get("city") or "all").strip().lower()
    standard = (request.args.get("standard") or "epa").strip().lower()
    source = (request.args.get("source") or "demo").strip().lower()
    if standard not in VALID_STANDARDS:
        return jsonify({"error": f"Invalid standard '{standard}'"}), 400
    if source not in VALID_SOURCES:
        return jsonify({"error": f"Invalid source '{source}'"}), 400

    cities = load_demo_cities()
    if raw_city_id is None and city_param == "all":
        if source == "live":
            unavailable_stations = []
            for cid, cdata in cities.items():
                for s in cdata.get("stations", []):
                    unavailable_stations.append({
                        "id": s["id"],
                        "name": s["name"],
                        "coords": s["coords"],
                        "pm25": None,
                        "pm10": None,
                        "no2": None,
                        "o3": None,
                        "status": "Reference Metadata",
                        "aqi": None,
                        "category": "Unavailable",
                        "statusClass": "status-unavailable",
                        "color": "#71717A",
                        "lastUpdated": "Unavailable",
                        "hardware": s.get("hardware", "Reference Node"),
                        "data_mode": "unavailable",
                        "cityId": cid,
                        "cityName": cdata["name"],
                        "country": cdata["country"],
                    })
            return jsonify({
                "city": "all",
                "standard": standard,
                "stations": unavailable_stations,
                "data_mode": "unavailable",
                "openaq_configured": bool(Config.OPENAQ_API_KEY),
                "station_provider": "OpenAQ v3 (select a single city for live query)" if Config.OPENAQ_API_KEY else "not_configured",
                "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            }), 200

        all_stations = []
        for cid in cities:
            t = get_city_telemetry(cid, standard=standard, source_mode="demo")
            for s in t["stations"]:
                all_stations.append({**s, "cityId": t["id"], "cityName": t["name"], "country": t["country"]})
        return jsonify({"city": "all", "standard": standard, "stations": all_stations, "data_mode": "demo"}), 200

    resolved_slug = _resolve_requested_city_slug(city_param if city_param != "all" else None, raw_city_id, cities)
    if not resolved_slug:
        return jsonify({"error": f"Unknown city '{raw_city_id or city_param}'"}), 404

    if source == "live":
        base = cities[resolved_slug]
        lat, lon = base["coords"]
        if Config.OPENAQ_API_KEY:
            stations, meta = fetch_openaq_live_stations(lat, lon, standard=standard, city_name=base["name"])
            if stations:
                has_online = any(s.get("status") == "Online" for s in stations)
                has_stale = any(s.get("status") == "Stale" for s in stations)
                mode = "live" if has_online else ("stale" if has_stale else "unavailable")
            else:
                stations = [
                    {
                        "id": st["id"],
                        "name": st["name"],
                        "coords": st["coords"],
                        "pm25": None,
                        "pm10": None,
                        "no2": None,
                        "o3": None,
                        "status": "Reference Metadata",
                        "aqi": None,
                        "category": "Unavailable",
                        "statusClass": "status-unavailable",
                        "color": "#71717A",
                        "lastUpdated": "Unavailable",
                        "hardware": st.get("hardware", "Reference Node"),
                        "data_mode": "unavailable",
                    }
                    for st in base.get("stations", [])
                ]
                mode = "unavailable"
            resp_payload = {
                "city": resolved_slug,
                "standard": standard,
                "stations": stations,
                "data_mode": mode,
                "openaq_configured": True,
                "openaq_status": meta.get("openaq_status"),
                "station_provider": "OpenAQ v3",
                "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
                "error": meta.get("error"),
            }
        else:
            ref_stations = [
                {
                    "id": st["id"],
                    "name": st["name"],
                    "coords": st["coords"],
                    "pm25": None,
                    "pm10": None,
                    "no2": None,
                    "o3": None,
                    "status": "Reference Metadata",
                    "aqi": None,
                    "category": "Unavailable",
                    "statusClass": "status-unavailable",
                    "color": "#71717A",
                    "lastUpdated": "Unavailable",
                    "hardware": st.get("hardware", "Reference Node"),
                    "data_mode": "unavailable",
                }
                for st in base.get("stations", [])
            ]
            resp_payload = {
                "city": resolved_slug,
                "standard": standard,
                "stations": ref_stations,
                "data_mode": "unavailable",
                "openaq_configured": False,
                "openaq_status": "not_configured",
                "station_provider": "not_configured",
                "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            }
    else:
        t = get_city_telemetry(resolved_slug, standard=standard, source_mode="demo")
        resp_payload = {"city": resolved_slug, "standard": standard, "stations": t["stations"], "data_mode": t["data_mode"]}

    if is_database_configured():
        try:
            db_stations = list_stations_from_db(
                city_id=int(raw_city_id) if (raw_city_id and str(raw_city_id).isdigit()) else None,
                city_slug=resolved_slug,
            )
            if db_stations:
                resp_payload["database_stations"] = db_stations
        except Exception:
            pass
    return jsonify(resp_payload), 200


@api_bp.route("/api/aqi/history", methods=["GET"])
def get_history():
    raw_city_id = request.args.get("city_id")
    raw_city = request.args.get("city")
    standard = (request.args.get("standard") or "epa").strip().lower()
    source = (request.args.get("source") or "demo").strip().lower()
    if standard not in VALID_STANDARDS:
        return jsonify({"error": f"Invalid AQI standard '{standard}'. Valid options: epa, in, eu, who."}), 400
    if source not in VALID_SOURCES:
        return jsonify({"error": f"Invalid source mode '{source}'. Valid options: demo, live."}), 400

    cities = load_demo_cities()
    resolved_slug = _resolve_requested_city_slug(raw_city or "new-york", raw_city_id, cities)
    if not resolved_slug:
        return jsonify({"error": f"Unknown city '{raw_city_id or raw_city}'"}), 404

    timeframe = (request.args.get("range") or "24h").strip().lower()
    if timeframe not in VALID_RANGES:
        return jsonify({"error": f"Invalid range '{timeframe}'. Valid options: 24h, 7d, 30d."}), 400
    try:
        series = get_history_and_forecast(resolved_slug, timeframe=timeframe, standard=standard, source_mode=source)
        if is_database_configured():
            try:
                db_rows = get_historical_aqi_readings(
                    resolved_slug,
                    standard=standard,
                    measurement_type="observed",
                    limit=24,
                )
                ordered_rows = list(reversed(db_rows))
                series["database_history"] = {
                    "data_mode": "database_observed",
                    "count": len(ordered_rows),
                    "labels": [r["recorded_at"][11:16] + " UTC" for r in ordered_rows],
                    "aqi": [r["aqi_value"] for r in ordered_rows],
                    "pm25": [r["pollutants"].get("pm25") for r in ordered_rows],
                    "pm10": [r["pollutants"].get("pm10") for r in ordered_rows],
                    "records": ordered_rows,
                }
            except Exception:
                series["database_history"] = {"data_mode": "unavailable", "count": 0, "records": []}
        return jsonify(series), 200
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404


@api_bp.route("/api/aqi/readings", methods=["GET", "POST"])
def aqi_readings_collection():
    if not is_database_configured():
        return jsonify({"success": False, "error": "Database is not configured (DATABASE_URL missing)."}), 503

    if request.method == "GET":
        city_ref = request.args.get("city_id") or request.args.get("city") or "new-york"
        standard = request.args.get("standard")
        measurement_type = request.args.get("measurement_type")
        raw_limit = request.args.get("limit") or "25"
        if not str(raw_limit).isdigit():
            return jsonify({"success": False, "error": "limit must be a positive integer."}), 400
        try:
            rows = get_historical_aqi_readings(
                city_ref,
                standard=standard,
                measurement_type=measurement_type,
                limit=int(raw_limit),
            )
            return jsonify({"success": True, "count": len(rows), "readings": rows}), 200
        except KeyError as exc:
            return jsonify({"success": False, "error": str(exc)}), 404
        except ValueError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        except (DatabaseNotConfiguredError, DatabaseUnavailableError):
            return jsonify({"success": False, "error": "Database is currently unavailable."}), 503
        except Exception:
            return jsonify({"success": False, "error": "Failed to query database readings."}), 500

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "Request body must be valid JSON."}), 400
    try:
        record, created = save_aqi_reading(body)
        return jsonify({
            "success": True,
            "created": created,
            "duplicate": not created,
            "reading": record,
        }), (201 if created else 200)
    except KeyError as exc:
        return jsonify({"success": False, "error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except (DatabaseNotConfiguredError, DatabaseUnavailableError):
        return jsonify({"success": False, "error": "Database is currently unavailable."}), 503
    except Exception:
        return jsonify({"success": False, "error": "Failed to persist AQI reading."}), 500


@api_bp.route("/api/aqi/readings/<int:reading_id>", methods=["DELETE"])
def delete_aqi_verification_reading(reading_id: int):
    if not is_database_configured():
        return jsonify({"success": False, "error": "Database is not configured (DATABASE_URL missing)."}), 503
    try:
        deleted = delete_test_reading(reading_id)
        if not deleted:
            return jsonify({"success": False, "error": "Test verification reading not found."}), 404
        return jsonify({"success": True, "deleted_id": reading_id}), 200
    except (DatabaseNotConfiguredError, DatabaseUnavailableError):
        return jsonify({"success": False, "error": "Database is currently unavailable."}), 503
    except Exception:
        return jsonify({"success": False, "error": "Failed to delete test reading."}), 500


@api_bp.route("/api/compare", methods=["GET"])
def compare_cities():
    raw_cities = (request.args.get("cities") or "new-york,tokyo").strip()
    standard = (request.args.get("standard") or "epa").strip().lower()
    source = (request.args.get("source") or "demo").strip().lower()
    if standard not in VALID_STANDARDS:
        return jsonify({"error": f"Invalid standard '{standard}'"}), 400
    if source not in VALID_SOURCES:
        return jsonify({"error": f"Invalid source '{source}'"}), 400

    city_ids = [c.strip().lower() for c in raw_cities.split(",") if c.strip()]
    if len(city_ids) < 2 or len(city_ids) > 4:
        return jsonify({"error": "Provide between 2 and 4 comma-separated city IDs."}), 400

    results = []
    for cid in city_ids:
        try:
            results.append(get_city_telemetry(cid, standard=standard, source_mode=source))
        except KeyError as exc:
            return jsonify({"error": str(exc)}), 404

    modes = {r["data_mode"] for r in results}
    comparability_warning = None
    if len(modes) > 1 or "unavailable" in modes:
        comparability_warning = "Datasets have mismatched availability or modes; interpret side-by-side differences cautiously."

    return jsonify({
        "standard": standard,
        "cities": results,
        "comparability_warning": comparability_warning,
    }), 200


@api_bp.route("/api/assistant/chat", methods=["POST"])
def assistant_chat():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "Request body must be valid JSON."}), 400

    raw_message = body.get("message") if "message" in body else body.get("prompt")
    if not isinstance(raw_message, str):
        return jsonify({"success": False, "error": "Message must be a non-empty string."}), 400
    prompt = raw_message.strip()
    if not prompt:
        return jsonify({"success": False, "error": "Message must not be empty."}), 400
    if len(prompt) > 2000:
        return jsonify({"success": False, "error": "Message exceeds 2000 character limit."}), 400

    raw_history = body.get("history")
    if raw_history is not None and not isinstance(raw_history, list):
        return jsonify({"success": False, "error": "Conversation history must be a list of role/content messages."}), 400

    raw_session_id = body.get("session_id")
    session_id = None
    if raw_session_id is not None:
        if not isinstance(raw_session_id, str):
            return jsonify({"success": False, "error": "session_id must be a string."}), 400
        cleaned_sess = raw_session_id.strip()
        if cleaned_sess:
            if not _SESSION_ID_RE.match(cleaned_sess):
                return jsonify({"success": False, "error": "Invalid session_id format."}), 400
            session_id = cleaned_sess

    bucket_key = session_id or (request.remote_addr or "local")
    if not _check_rate_limit(bucket_key):
        return jsonify({
            "success": False,
            "mode": "error",
            "error_code": "rate_limit",
            "retryable": True,
            "error": "Too many chat requests in a short window. Please wait a moment and try again.",
            "session_id": session_id,
        }), 429

    city_id = str(body.get("city") or "new-york").strip()
    standard = str(body.get("standard") or "epa").strip().lower()
    source = str(body.get("source") or "demo").strip().lower()

    if standard not in VALID_STANDARDS:
        standard = "epa"
    if source not in VALID_SOURCES:
        source = "demo"

    try:
        result = generate_copilot_reply(
            prompt,
            city_id=city_id,
            standard=standard,
            source_mode=source,
            history=raw_history,
            session_id=session_id,
        )
        if result.get("mode") == "error":
            status_code = int(result.get("status_code") or 502)
            return jsonify(result), status_code
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except KeyError as exc:
        return jsonify({"success": False, "error": str(exc)}), 404
