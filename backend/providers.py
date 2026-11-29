"""
AeroPulse External Data Provider & Demo Dataset Manager.
Supports:
  1. Curated Demo Simulation Dataset (data/cities.json)
  2. Live Public Telemetry via Open-Meteo Air Quality & Weather API (no key needed)
  3. Optional OpenAQ v3 / WeatherAPI enrichment when credentials are set
Preserves missing values as None and never silently masks failed live requests as live data.
"""

import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, Any, Optional, List, Tuple
import httpx

_REAL_HTTPX_CLIENT = httpx.Client
_LIVE_TELEMETRY_CACHE_TTL_SECONDS = 60.0
_LIVE_TELEMETRY_CACHE_LOCK = threading.Lock()
_LIVE_TELEMETRY_CACHE: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}

from config import Config
from aqi_engine import classify_aqi, compute_aqi_from_pollutants, ugm3_to_ppb, mgm3_to_ppm

logger = logging.getLogger(__name__)

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPEN_METEO_WX_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_AQ_CURRENT_VARS = "us_aqi,pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone"
OPEN_METEO_WX_CURRENT_VARS = "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,wind_direction_10m"

MET_NORWAY_FORECAST_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
MET_NORWAY_USER_AGENT = "AeroPulse/2.0 (https://github.com/kadbhanesarthak9-hub/AeroPulse)"
MET_NORWAY_NON_NORDIC_MIN_TTL_SECONDS = 6 * 3600
MET_NORWAY_NORDIC_MIN_TTL_SECONDS = 1800

WEATHERAPI_CURRENT_URL = "https://api.weatherapi.com/v1/current.json"

OPENAQ_LOCATIONS_URL = "https://api.openaq.org/v3/locations"
OPENAQ_FRESHNESS_HOURS = 6.0
OPENAQ_MAX_LOCATIONS = 10
OPENAQ_MAX_LATEST_QUERIES = 5
OPENAQ_RADIUS_METERS = 25000

_met_norway_cache: Dict[Tuple[float, float], Dict[str, Any]] = {}
_met_norway_cache_lock = threading.Lock()


def clear_met_norway_cache() -> None:
    """Clear the in-memory MET Norway weather forecast cache (used in tests and resets)."""
    with _met_norway_cache_lock:
        _met_norway_cache.clear()

POLLUTANT_META = {
    "pm25": {"symbol": "PM2.5", "name": "Fine Particulate Matter", "unit": "µg/m³", "limit": 15.0, "impact": "Penetrates deep alveolar sacs and enters systemic circulation", "source": "Combustion engines, biomass burning, secondary aerosols"},
    "pm10": {"symbol": "PM10", "name": "Coarse Particulates", "unit": "µg/m³", "limit": 45.0, "impact": "Irritates upper airways and bronchial mucosa", "source": "Road dust resuspension, construction, sea spray"},
    "o3":   {"symbol": "O₃", "name": "Ground-level Ozone", "unit": "ppb", "limit": 70.0, "impact": "Oxidative airway irritation, reduces lung function during exertion", "source": "Photochemical reaction of NOx and VOCs in sunlight"},
    "no2":  {"symbol": "NO₂", "name": "Nitrogen Dioxide", "unit": "ppb", "limit": 53.0, "impact": "Increases bronchial hyperreactivity, especially in asthma", "source": "Diesel and petrol combustion traffic"},
    "so2":  {"symbol": "SO₂", "name": "Sulfur Dioxide", "unit": "ppb", "limit": 75.0, "impact": "Causes airway constriction and mucosal irritation", "source": "Sulfur-containing industrial fuels and shipping"},
    "co":   {"symbol": "CO", "name": "Carbon Monoxide", "unit": "ppm", "limit": 9.0, "impact": "Reduces oxygen transport capacity via carboxyhemoglobin", "source": "Incomplete fuel combustion in congested traffic"},
}


def load_demo_cities() -> Dict[str, Any]:
    path = os.path.join(Config.DATA_DIR, "cities.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _wind_deg_to_compass(deg: Optional[float]) -> str:
    if deg is None:
        return "N/A"
    dirs = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    idx = round((deg % 360) / 22.5) % 16
    return dirs[idx]


def _build_recommendations(aqi: Optional[int]) -> Dict[str, Dict[str, str]]:
    if aqi is None:
        return {
            "outdoor": {"status": "Data Unavailable", "desc": "Check local reference stations before intense outdoor exercise.", "class": "neutral"},
            "ventilation": {"status": "Assess Locally", "desc": "Ambient sensor feed is currently unavailable.", "class": "neutral"},
            "sensitive": {"status": "Standard Caution", "desc": "Sensitive individuals should follow personal symptom guidance.", "class": "neutral"},
            "mask": {"status": "Situational", "desc": "No automated mask guidance without current readings.", "class": "neutral"},
        }
    if aqi <= 50:
        return {
            "outdoor": {"status": "Ideal for Exercise", "desc": "Conditions are favorable for outdoor walking, running, and recreation.", "class": "good"},
            "ventilation": {"status": "Open Windows", "desc": "Outdoor ambient air is clean; natural cross-ventilation is recommended.", "class": "good"},
            "sensitive": {"status": "Low Ambient Risk", "desc": "Sensitive groups can maintain normal outdoor routines.", "class": "good"},
            "mask": {"status": "No Mask Needed", "desc": "Respirator masks are unnecessary under current ambient conditions.", "class": "good"},
        }
    if aqi <= 100:
        return {
            "outdoor": {"status": "Acceptable Activity", "desc": "Generally safe for healthy adults; watch for symptoms during heavy exertion.", "class": "neutral"},
            "ventilation": {"status": "Timed Ventilation", "desc": "Ventilate during breezy midday windows away from rush-hour traffic.", "class": "good"},
            "sensitive": {"status": "Moderate Caution", "desc": "People with asthma or heart conditions should pace intense outdoor effort.", "class": "warning"},
            "mask": {"status": "Optional Roadside", "desc": "Helpful only along dense, slow-moving traffic corridors.", "class": "neutral"},
        }
    if aqi <= 150:
        return {
            "outdoor": {"status": "Reduce Prolonged Effort", "desc": "Limit prolonged outdoor exertion, particularly near main roads.", "class": "warning"},
            "ventilation": {"status": "Limit Window Opening", "desc": "Keep traffic-facing windows closed during peak commute hours.", "class": "warning"},
            "sensitive": {"status": "Limit Outdoor Time", "desc": "Children, seniors, and respiratory patients should move workouts indoors.", "class": "alert"},
            "mask": {"status": "N95 for Sensitive", "desc": "Well-fitted N95/FFP2 recommended for sensitive individuals outdoors.", "class": "warning"},
        }
    return {
        "outdoor": {"status": "Move Activity Indoors", "desc": "Avoid strenuous outdoor activity until particulate dispersion improves.", "class": "alert"},
        "ventilation": {"status": "Seal & Filter Air", "desc": "Keep windows closed and operate HEPA air filtration indoors if available.", "class": "alert"},
        "sensitive": {"status": "High Caution", "desc": "Vulnerable groups should remain indoors and keep prescribed inhalers ready.", "class": "alert"},
        "mask": {"status": "N95 / FFP2 Advised", "desc": "Wear a well-fitted N95/FFP2 respirator if outdoor travel is necessary.", "class": "alert"},
    }


def _enrich_pollutants(raw_pollutants: Dict[str, Any]) -> Dict[str, Any]:
    enriched = {}
    for key, meta in POLLUTANT_META.items():
        item = raw_pollutants.get(key) or {}
        val = item.get("value")
        prev = item.get("prevValue")
        limit = item.get("limit", meta["limit"])
        percent = round((val / limit) * 100) if (val is not None and limit) else None

        if val is None:
            status = "Unavailable"
            color = "#71717A"
        elif val > limit * 2:
            status = "High"
            color = "#DC2626"
        elif val > limit:
            status = "Elevated"
            color = "#EA580C"
        elif val > limit * 0.7:
            status = "Moderate"
            color = "#D97706"
        else:
            status = "Optimal"
            color = "#16A34A"

        trend_delta = round(val - prev, 2) if (val is not None and prev is not None) else None
        trend_dir = "flat"
        if trend_delta is not None:
            if trend_delta > 0.05:
                trend_dir = "up"
            elif trend_delta < -0.05:
                trend_dir = "down"

        enriched[key] = {
            "symbol": item.get("symbol", meta["symbol"]),
            "name": item.get("name", meta["name"]),
            "value": val,
            "prevValue": prev,
            "trendDelta": trend_delta,
            "trendDirection": trend_dir,
            "unit": item.get("unit", meta["unit"]),
            "limit": limit,
            "percent": percent,
            "status": status,
            "color": color,
            "impact": item.get("impact", meta["impact"]),
            "source": item.get("source", meta["source"]),
        }
    return enriched


def _build_alerts(city_name: str, aqi_info: Dict[str, Any], pollutants: Dict[str, Any], stations: List[Dict[str, Any]], data_mode: str) -> List[Dict[str, Any]]:
    alerts = []
    aqi = aqi_info.get("aqi")
    if aqi is not None and aqi > 150:
        alerts.append({
            "id": "alert-aqi-high",
            "severity": "critical",
            "kind": "measured",
            "title": f"High Pollution Advisory • {city_name}",
            "message": f"Calculated {aqi_info['standard'].upper()} AQI is {aqi} ({aqi_info['category']}), led by {aqi_info['dominant_pollutant']}.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    elif aqi is not None and aqi > 100:
        alerts.append({
            "id": "alert-aqi-sensitive",
            "severity": "warning",
            "kind": "measured",
            "title": f"Sensitive Group Watch • {city_name}",
            "message": f"AQI {aqi} ({aqi_info['category']}) exceeds sensitive comfort thresholds.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    pm25 = pollutants.get("pm25", {})
    if pm25.get("trendDirection") == "up" and pm25.get("trendDelta", 0) >= 3.0:
        alerts.append({
            "id": "alert-pm25-rise",
            "severity": "warning",
            "kind": "measured",
            "title": "Rising Fine Particulate Concentration",
            "message": f"PM2.5 increased by +{pm25['trendDelta']} µg/m³ compared to the previous reading.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    stale_or_offline = [s for s in stations if s.get("status") in ("Offline", "Stale")]
    if stale_or_offline:
        names = ", ".join(s["name"] for s in stale_or_offline)
        alerts.append({
            "id": "alert-station-stale",
            "severity": "info",
            "kind": "system",
            "title": f"{len(stale_or_offline)} Station(s) Offline or Stale",
            "message": f"Missing or delayed telemetry reported at: {names}.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    if data_mode == "demo":
        alerts.append({
            "id": "alert-demo-notice",
            "severity": "info",
            "kind": "system",
            "title": "Demo Simulation Dataset Active",
            "message": "Displaying curated baseline telemetry. Switch to Live Providers in Settings to query Open-Meteo.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    return alerts


def get_city_telemetry(city_id: str, standard: str = "epa", source_mode: str = "demo") -> Dict[str, Any]:
    cities = load_demo_cities()
    if city_id not in cities:
        raise KeyError(f"Unknown city '{city_id}'")

    base = cities[city_id]
    if source_mode == "live":
        return _fetch_live_city_telemetry(base, standard)

    pollutant_values = {
        k: (base["pollutants"].get(k) or {}).get("value")
        for k in POLLUTANT_META
    }
    aqi_info = compute_aqi_from_pollutants(pollutant_values, standard=standard)
    enriched_pollutants = _enrich_pollutants(base["pollutants"])

    stations = []
    for st in base.get("stations", []):
        st_vals = {
            "pm25": st.get("pm25"),
            "pm10": st.get("pm10"),
            "no2": st.get("no2"),
            "o3": st.get("o3"),
            "so2": None,
            "co": None,
        }
        st_aqi = compute_aqi_from_pollutants(st_vals, standard=standard) if st.get("status") != "Offline" else {
            "aqi": None, "category": "Unavailable", "status_class": "status-unavailable", "color": "#71717A"
        }
        stations.append({
            **st,
            "aqi": st_aqi["aqi"],
            "category": st_aqi["category"],
            "statusClass": st_aqi["status_class"],
            "color": st_aqi["color"],
            "data_mode": "unavailable" if st.get("status") == "Offline" else "demo",
        })

    alerts = _build_alerts(base["name"], aqi_info, enriched_pollutants, stations, "demo")
    pm25_val = pollutant_values.get("pm25")
    who_ratio_str = (
        f"{round(((pm25_val - 15.0) / 15.0) * 100)}% vs WHO 24h (15 µg/m³)"
        if pm25_val is not None else "WHO comparison unavailable"
    )

    return {
        "id": base["id"],
        "name": base["name"],
        "state": base.get("state", ""),
        "country": base["country"],
        "timezone": base.get("timezone", "UTC"),
        "coords": base["coords"],
        "data_mode": "demo",
        "data_source": "AeroPulse Curated Simulation Dataset",
        "freshness": "Simulated Baseline Snapshot",
        "lastUpdated": base["lastUpdated"],
        "lastUpdatedLabel": base["lastUpdatedLabel"],
        "aqi": aqi_info["aqi"],
        "standard": aqi_info["standard"],
        "status": aqi_info["category"],
        "statusClass": aqi_info["status_class"],
        "statusColor": aqi_info["color"],
        "healthInterpretation": aqi_info["health_interpretation"],
        "aqiLimitations": aqi_info["limitations"],
        "subIndices": aqi_info["sub_indices"],
        "primaryPollutant": aqi_info["dominant_pollutant"] or "Unavailable",
        "whoComparison": who_ratio_str,
        "headline": base["headline"],
        "description": base["description"],
        "weather": base["weather"],
        "recommendations": _build_recommendations(aqi_info["aqi"]),
        "pollutants": enriched_pollutants,
        "stations": stations,
        "history24h": base.get("history24h", []),
        "alerts": alerts,
    }


def _extract_open_meteo_error_reason(response: Optional[httpx.Response]) -> str:
    if response is None:
        return "No upstream response"
    try:
        payload = response.json()
        if isinstance(payload, dict) and isinstance(payload.get("reason"), str) and payload["reason"].strip():
            return payload["reason"].strip()[:180]
    except Exception:
        pass
    phrase = getattr(response, "reason_phrase", None)
    if isinstance(phrase, str) and phrase.strip():
        return phrase.strip()[:120]
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()[:140]
    return f"HTTP {response.status_code}"


def _parse_retry_after_seconds(response: Optional[httpx.Response]) -> Optional[float]:
    if response is None or not getattr(response, "headers", None):
        return None
    raw = response.headers.get("retry-after") or response.headers.get("Retry-After")
    if not raw:
        return None
    try:
        secs = float(str(raw).strip())
        return min(max(0.1, secs), 2.5)
    except (TypeError, ValueError):
        return None


def fetch_open_meteo_json(
    client: httpx.Client,
    url: str,
    params: Dict[str, Any],
    provider_label: str,
    max_retries: int = 1,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Execute a GET request against Open-Meteo with bounded retries on transient failures,
    logging exact HTTP status codes and safe upstream error reasons.
    """
    last_error = f"{provider_label} request failed"
    for attempt in range(max_retries + 1):
        try:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict):
                return None, f"{provider_label} returned malformed payload"
            if payload.get("error") is True:
                reason = str(payload.get("reason") or "Unknown API error")[:180]
                logger.warning("[AeroPulse %s] Upstream API error payload: %s", provider_label, reason)
                return None, f"{provider_label} API error: {reason}"
            return payload, None
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            reason = _extract_open_meteo_error_reason(exc.response)
            last_error = f"{provider_label} failed (HTTP {status}): {reason}"
            logger.warning("[AeroPulse %s] HTTP %s: %s (attempt %d/%d)", provider_label, status, reason, attempt + 1, max_retries + 1)
            if status in (429, 500, 502, 503, 504) and attempt < max_retries:
                delay = _parse_retry_after_seconds(exc.response) or (0.5 * (attempt + 1))
                time.sleep(delay)
                continue
            return None, last_error
        except httpx.TimeoutException:
            last_error = f"{provider_label} timed out after {Config.HTTP_TIMEOUT_SECONDS}s"
            logger.warning("[AeroPulse %s] Request timed out (attempt %d/%d)", provider_label, attempt + 1, max_retries + 1)
            if attempt < max_retries:
                time.sleep(0.5)
                continue
            return None, last_error
        except (httpx.RequestError, ValueError) as exc:
            last_error = f"{provider_label} request failed: {type(exc).__name__}"
            logger.warning("[AeroPulse %s] Request error %s (attempt %d/%d)", provider_label, type(exc).__name__, attempt + 1, max_retries + 1)
            if attempt < max_retries and isinstance(exc, httpx.RequestError):
                time.sleep(0.4)
                continue
            return None, last_error
    return None, last_error


def _fetch_open_meteo_air_quality(client: httpx.Client, lat: float, lon: float) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    return fetch_open_meteo_json(
        client,
        OPEN_METEO_AQ_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "current": OPEN_METEO_AQ_CURRENT_VARS,
            "timezone": "auto",
        },
        provider_label="Open-Meteo Air Quality",
    )


_MET_SYMBOL_LABELS = {
    "clearsky": "Clear Sky",
    "fair": "Fair",
    "partlycloudy": "Partly Cloudy",
    "cloudy": "Cloudy",
    "fog": "Fog",
    "lightrainshowers": "Light Rain Showers",
    "rainshowers": "Rain Showers",
    "heavyrainshowers": "Heavy Rain Showers",
    "lightrain": "Light Rain",
    "rain": "Rain",
    "heavyrain": "Heavy Rain",
    "lightrainandthunder": "Light Rain & Thunder",
    "rainandthunder": "Rain & Thunder",
    "heavyrainandthunder": "Heavy Rain & Thunder",
    "lightrainshowersandthunder": "Light Showers & Thunder",
    "rainshowersandthunder": "Showers & Thunder",
    "heavyrainshowersandthunder": "Heavy Showers & Thunder",
    "lightsleet": "Light Sleet",
    "sleet": "Sleet",
    "heavysleet": "Heavy Sleet",
    "lightsnow": "Light Snow",
    "snow": "Snow",
    "heavysnow": "Heavy Snow",
}


def _to_float(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_nordic_coords(lat: float, lon: float) -> bool:
    return 54.0 <= lat <= 72.0 and 4.0 <= lon <= 32.0


def _parse_expires_timestamp(expires_header: Optional[str]) -> Optional[float]:
    if not expires_header or not str(expires_header).strip():
        return None
    try:
        dt = parsedate_to_datetime(str(expires_header).strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def _compute_met_cache_expiry(now_ts: float, lat: float, lon: float, expires_header: Optional[str]) -> float:
    min_ttl = MET_NORWAY_NORDIC_MIN_TTL_SECONDS if _is_nordic_coords(lat, lon) else MET_NORWAY_NON_NORDIC_MIN_TTL_SECONDS
    min_expiry = now_ts + min_ttl
    hdr_ts = _parse_expires_timestamp(expires_header)
    if hdr_ts is not None and hdr_ts > min_expiry:
        return hdr_ts
    if _is_nordic_coords(lat, lon) and hdr_ts is not None and hdr_ts > now_ts:
        return hdr_ts
    return min_expiry


def _format_met_symbol_code(symbol_code: Optional[str]) -> str:
    if not isinstance(symbol_code, str) or not symbol_code.strip():
        return "Forecast Conditions"
    cleaned = symbol_code.strip().lower()
    for suffix in ("_polartwilight", "_day", "_night"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
            break
    if cleaned in _MET_SYMBOL_LABELS:
        return _MET_SYMBOL_LABELS[cleaned]
    return cleaned.replace("_", " ").title()


def _fetch_open_meteo_weather(client: httpx.Client, lat: float, lon: float) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    return fetch_open_meteo_json(
        client,
        OPEN_METEO_WX_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "current": OPEN_METEO_WX_CURRENT_VARS,
            "timezone": "auto",
        },
        provider_label="Open-Meteo Weather",
    )


def _fetch_weatherapi_current(lat: float, lon: float) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    api_key = (Config.WEATHERAPI_KEY or "").strip()
    if not api_key:
        return None, None
    try:
        headers = {"Accept": "application/json", "User-Agent": "AeroPulse/2.0"}
        with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
            resp = client.get(
                WEATHERAPI_CURRENT_URL,
                params={"key": api_key, "q": f"{round(float(lat), 4)},{round(float(lon), 4)}", "aqi": "no"},
            )
            resp.raise_for_status()
            payload = resp.json()
        current = payload.get("current") if isinstance(payload, dict) else None
        if not isinstance(current, dict) or not current:
            return None, "WeatherAPI returned malformed payload"
        temp_c = _to_float(current.get("temp_c"))
        temp_f = _to_float(current.get("temp_f"))
        if temp_f is None and temp_c is not None:
            temp_f = round((temp_c * 9 / 5) + 32, 1)
        humidity = _to_float(current.get("humidity"))
        wind_kmh = _to_float(current.get("wind_kph"))
        pressure_mb = _to_float(current.get("pressure_mb"))
        cond_text = ((current.get("condition") or {}).get("text") or "Current Observation").strip()
        return {
            "tempC": round(temp_c, 1) if temp_c is not None else None,
            "tempF": round(temp_f, 1) if temp_f is not None else None,
            "humidity": round(humidity, 1) if humidity is not None else None,
            "windSpeedKmh": round(wind_kmh, 1) if wind_kmh is not None else None,
            "windSpeed": f"{round(wind_kmh, 1)} km/h" if wind_kmh is not None else "Unavailable",
            "windDirection": current.get("wind_dir") or _wind_deg_to_compass(_to_float(current.get("wind_degree"))),
            "pressure": f"{round(pressure_mb, 1)} hPa" if pressure_mb is not None else "Unavailable",
            "uvIndex": str(current.get("uv")) if current.get("uv") is not None else "N/A",
            "visibility": f"{current.get('vis_km')} km" if current.get("vis_km") is not None else "N/A",
            "condition": f"{cond_text} (WeatherAPI Observation)",
            "source": "WeatherAPI",
            "sourceType": "observation",
        }, None
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        logger.warning("[AeroPulse WeatherAPI] HTTP %s", status)
        return None, f"WeatherAPI failed (HTTP {status})"
    except httpx.TimeoutException:
        logger.warning("[AeroPulse WeatherAPI] Request timed out")
        return None, f"WeatherAPI timed out after {Config.HTTP_TIMEOUT_SECONDS}s"
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("[AeroPulse WeatherAPI] Request error %s", type(exc).__name__)
        return None, f"WeatherAPI request failed: {type(exc).__name__}"


def _fetch_met_norway_forecast(lat: float, lon: float) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Fetch weather forecast fallback from MET Norway Locationforecast 2.0 compact.
    Uses 4-decimal rounded coordinates, truthful User-Agent, and caches non-Nordic
    coordinates for at least 6 hours (or longer if Expires header specifies later).
    """
    r_lat = round(float(lat), 4)
    r_lon = round(float(lon), 4)
    cache_key = (r_lat, r_lon)
    now_ts = time.time()

    with _met_norway_cache_lock:
        cached = _met_norway_cache.get(cache_key)
        if cached and cached.get("expires_at", 0) > now_ts:
            return dict(cached["weather"]), None

    try:
        headers = {"Accept": "application/json", "User-Agent": MET_NORWAY_USER_AGENT}
        with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
            resp = client.get(MET_NORWAY_FORECAST_URL, params={"lat": r_lat, "lon": r_lon})
            resp.raise_for_status()
            payload = resp.json()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        logger.warning("[AeroPulse MET Norway] HTTP %s for (%s, %s)", status, r_lat, r_lon)
        return None, f"MET Norway failed (HTTP {status})"
    except httpx.TimeoutException:
        logger.warning("[AeroPulse MET Norway] Request timed out for (%s, %s)", r_lat, r_lon)
        return None, f"MET Norway timed out after {Config.HTTP_TIMEOUT_SECONDS}s"
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("[AeroPulse MET Norway] Request error %s", type(exc).__name__)
        return None, f"MET Norway request failed: {type(exc).__name__}"

    if not isinstance(payload, dict):
        return None, "MET Norway returned malformed JSON payload"
    props = payload.get("properties")
    timeseries = props.get("timeseries") if isinstance(props, dict) else None
    if not isinstance(timeseries, list) or not timeseries or not isinstance(timeseries[0], dict):
        return None, "MET Norway returned empty or malformed timeseries"

    ts0 = timeseries[0]
    data_block = ts0.get("data")
    instant = data_block.get("instant") if isinstance(data_block, dict) else None
    details = instant.get("details") if isinstance(instant, dict) else None
    if not isinstance(details, dict) or not details:
        return None, "MET Norway returned malformed forecast details"

    temp_c = _to_float(details.get("air_temperature"))
    humidity = _to_float(details.get("relative_humidity"))
    pressure_hpa = _to_float(details.get("air_pressure_at_sea_level"))
    wind_ms = _to_float(details.get("wind_speed"))
    wind_deg = _to_float(details.get("wind_from_direction"))

    if all(v is None for v in (temp_c, humidity, pressure_hpa, wind_ms)):
        return None, "MET Norway forecast details lacked numeric meteorological fields"

    temp_c_clean = round(temp_c, 1) if temp_c is not None else None
    temp_f_clean = round((temp_c_clean * 9 / 5) + 32, 1) if temp_c_clean is not None else None
    humidity_clean = round(humidity, 1) if humidity is not None else None
    if humidity_clean is not None and humidity_clean.is_integer():
        humidity_clean = int(humidity_clean)
    wind_kmh = round(wind_ms * 3.6, 1) if wind_ms is not None else None

    symbol_code = None
    for horizon in ("next_1_hours", "next_6_hours", "next_12_hours"):
        h_block = data_block.get(horizon)
        if isinstance(h_block, dict):
            summary = h_block.get("summary")
            if isinstance(summary, dict) and isinstance(summary.get("symbol_code"), str):
                symbol_code = summary["symbol_code"]
                break

    readable_symbol = _format_met_symbol_code(symbol_code)
    weather = {
        "tempC": temp_c_clean,
        "tempF": temp_f_clean,
        "humidity": humidity_clean,
        "windSpeedKmh": wind_kmh,
        "windSpeed": f"{wind_kmh} km/h" if wind_kmh is not None else "Unavailable",
        "windDirection": _wind_deg_to_compass(wind_deg),
        "pressure": f"{round(pressure_hpa, 1)} hPa" if pressure_hpa is not None else "Unavailable",
        "uvIndex": "N/A (MET Norway Forecast)",
        "visibility": "N/A",
        "condition": f"{readable_symbol} (MET Norway Forecast)",
        "source": "MET Norway Locationforecast 2.0",
        "sourceType": "forecast",
        "forecastTime": ts0.get("time"),
    }

    expires_header = resp.headers.get("expires") or resp.headers.get("Expires")
    expires_at = _compute_met_cache_expiry(time.time(), r_lat, r_lon, expires_header)
    with _met_norway_cache_lock:
        _met_norway_cache[cache_key] = {
            "weather": dict(weather),
            "expires_at": expires_at,
        }

    return weather, None


def _parse_iso_utc(raw_ts: Optional[str]) -> Optional[datetime]:
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return None
    cleaned = raw_ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _normalize_openaq_param(name: Any) -> Optional[str]:
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    mapping = {
        "pm25": "pm25",
        "pm2.5": "pm25",
        "pm10": "pm10",
        "no2": "no2",
        "so2": "so2",
        "co": "co",
        "o3": "o3",
    }
    return mapping.get(key)


def _convert_openaq_value(param_key: str, value: float, units: Optional[str]) -> Optional[float]:
    u = (units or "").strip().lower().replace("µ", "u")
    if param_key in ("pm25", "pm10"):
        if "mg/m" in u:
            return round(value * 1000.0, 2)
        return round(value, 2)
    if param_key in ("o3", "no2", "so2"):
        if "ug/m" in u:
            return ugm3_to_ppb(value, param_key)
        if "ppm" in u:
            return round(value * 1000.0, 2)
        return round(value, 2)
    if param_key == "co":
        if "ug/m" in u:
            return mgm3_to_ppm(value / 1000.0)
        if "mg/m" in u:
            return mgm3_to_ppm(value)
        if "ppb" in u:
            return round(value / 1000.0, 3)
        return round(value, 3)
    return None


def fetch_openaq_live_stations(
    lat: float,
    lon: float,
    standard: str = "epa",
    city_name: str = "",
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Fetch optional ground monitoring stations from OpenAQ v3 using X-API-Key header only.
    Returns (stations, metadata). Never exposes OPENAQ_API_KEY and never fakes live stations.
    """
    api_key = (Config.OPENAQ_API_KEY or "").strip()
    if not api_key:
        return [], {
            "openaq_configured": False,
            "openaq_status": "not_configured",
            "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            "error": None,
        }

    std = (standard or "epa").strip().lower()
    headers = {
        "Accept": "application/json",
        "User-Agent": "AeroPulse/2.0",
        "X-API-Key": api_key,
    }
    params = {
        "coordinates": f"{round(float(lat), 6)},{round(float(lon), 6)}",
        "radius": OPENAQ_RADIUS_METERS,
        "limit": OPENAQ_MAX_LOCATIONS,
    }

    try:
        with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
            loc_resp = client.get(OPENAQ_LOCATIONS_URL, params=params)
            loc_resp.raise_for_status()
            loc_payload = loc_resp.json()
            results = loc_payload.get("results") if isinstance(loc_payload, dict) else None
            if not isinstance(results, list):
                return [], {
                    "openaq_configured": True,
                    "openaq_status": "error",
                    "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
                    "error": "OpenAQ returned malformed locations payload",
                }

            valid_locs = [
                loc for loc in results[:OPENAQ_MAX_LATEST_QUERIES]
                if isinstance(loc, dict) and loc.get("id") is not None
            ]

            def _fetch_latest_rows(loc_id: Any) -> Optional[List[Any]]:
                try:
                    with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as loc_client:
                        latest_resp = loc_client.get(f"{OPENAQ_LOCATIONS_URL}/{loc_id}/latest")
                        latest_resp.raise_for_status()
                        latest_payload = latest_resp.json()
                        rows = latest_payload.get("results") if isinstance(latest_payload, dict) else None
                        return rows if isinstance(rows, list) else None
                except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.RequestError, ValueError):
                    return None

            latest_by_id: Dict[Any, Optional[List[Any]]] = {}
            if valid_locs:
                workers = min(4, len(valid_locs))
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futures = {loc["id"]: pool.submit(_fetch_latest_rows, loc["id"]) for loc in valid_locs}
                    for lid, fut in futures.items():
                        try:
                            latest_by_id[lid] = fut.result()
                        except Exception:
                            latest_by_id[lid] = None

            now_utc = datetime.now(timezone.utc)
            stations: List[Dict[str, Any]] = []
            for loc in valid_locs:
                loc_id = loc["id"]
                loc_name = str(loc.get("name") or f"{city_name} Station #{loc_id}".strip())
                provider_obj = loc.get("provider")
                provider_name = (
                    str(provider_obj.get("name"))
                    if isinstance(provider_obj, dict) and provider_obj.get("name")
                    else "OpenAQ v3"
                )
                coords_obj = loc.get("coordinates") if isinstance(loc.get("coordinates"), dict) else {}
                st_lat = _to_float(coords_obj.get("latitude"))
                st_lon = _to_float(coords_obj.get("longitude"))
                st_coords = [st_lat, st_lon] if (st_lat is not None and st_lon is not None) else [lat, lon]

                sensor_map: Dict[Any, Dict[str, str]] = {}
                for sensor in (loc.get("sensors") or []):
                    if not isinstance(sensor, dict) or sensor.get("id") is None:
                        continue
                    param_meta = sensor.get("parameter") if isinstance(sensor.get("parameter"), dict) else {}
                    norm_param = _normalize_openaq_param(param_meta.get("name"))
                    if norm_param:
                        sensor_map[sensor["id"]] = {
                            "param": norm_param,
                            "units": str(param_meta.get("units") or ""),
                        }

                pollutant_values: Dict[str, Optional[float]] = {
                    "pm25": None,
                    "pm10": None,
                    "o3": None,
                    "no2": None,
                    "so2": None,
                    "co": None,
                }
                latest_dt: Optional[datetime] = None
                latest_rows = latest_by_id.get(loc_id)

                if isinstance(latest_rows, list):
                    for meas in latest_rows:
                        if not isinstance(meas, dict):
                            continue
                        sid = meas.get("sensorsId") if meas.get("sensorsId") is not None else meas.get("sensorId")
                        s_info = sensor_map.get(sid)
                        if s_info is None and isinstance(meas.get("parameter"), dict):
                            np = _normalize_openaq_param(meas["parameter"].get("name"))
                            if np:
                                s_info = {"param": np, "units": str(meas["parameter"].get("units") or "")}
                        if s_info is None:
                            continue
                        raw_val = _to_float(meas.get("value"))
                        if raw_val is None or raw_val < 0:
                            continue
                        converted = _convert_openaq_value(s_info["param"], raw_val, s_info["units"])
                        if converted is not None:
                            pollutant_values[s_info["param"]] = converted
                        dt_obj = meas.get("datetime") if isinstance(meas.get("datetime"), dict) else {}
                        cand_dt = _parse_iso_utc(dt_obj.get("utc")) or _parse_iso_utc(dt_obj.get("local"))
                        if cand_dt is not None and (latest_dt is None or cand_dt > latest_dt):
                            latest_dt = cand_dt

                age_hours: Optional[float] = None
                if latest_dt is not None:
                    age_hours = max(0.0, (now_utc - latest_dt).total_seconds() / 3600.0)

                aqi_calc = compute_aqi_from_pollutants(pollutant_values, standard=std)
                station_aqi = aqi_calc.get("aqi")

                if station_aqi is None or latest_dt is None or age_hours is None:
                    st_status = "Unavailable"
                    st_category = "Unavailable"
                    st_class = "status-unavailable"
                    st_color = "#71717A"
                    st_mode = "unavailable"
                elif age_hours <= OPENAQ_FRESHNESS_HOURS:
                    cls = classify_aqi(station_aqi, std)
                    st_status = "Online"
                    st_category = cls["category"]
                    st_class = cls["status_class"]
                    st_color = cls["color"]
                    st_mode = "live"
                else:
                    cls = classify_aqi(station_aqi, std)
                    st_status = "Stale"
                    st_category = f"{cls['category']} (Stale)"
                    st_class = "status-stale"
                    st_color = "#D97706"
                    st_mode = "stale"

                stations.append({
                    "id": f"openaq-{loc_id}",
                    "openaqLocationId": loc_id,
                    "name": loc_name,
                    "coords": st_coords,
                    "pm25": pollutant_values["pm25"],
                    "pm10": pollutant_values["pm10"],
                    "no2": pollutant_values["no2"],
                    "so2": pollutant_values["so2"],
                    "co": pollutant_values["co"],
                    "o3": pollutant_values["o3"],
                    "status": st_status,
                    "aqi": station_aqi,
                    "category": st_category,
                    "statusClass": st_class,
                    "color": st_color,
                    "lastUpdated": latest_dt.isoformat() if latest_dt is not None else "Unavailable",
                    "freshnessHours": round(age_hours, 2) if age_hours is not None else None,
                    "provider": provider_name,
                    "source": "OpenAQ v3",
                    "hardware": f"OpenAQ v3 · {provider_name}",
                    "data_mode": st_mode,
                })

            return stations, {
                "openaq_configured": True,
                "openaq_status": "ok" if stations else "no_stations",
                "locations_found": len(results),
                "stations_returned": len(stations),
                "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
                "error": None,
            }
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        status_tag = "auth_failed" if status in (401, 403) else ("rate_limited" if status == 429 else "error")
        logger.warning("[AeroPulse OpenAQ] HTTP %s", status)
        return [], {
            "openaq_configured": True,
            "openaq_status": status_tag,
            "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            "error": f"OpenAQ v3 failed (HTTP {status})",
        }
    except httpx.TimeoutException:
        logger.warning("[AeroPulse OpenAQ] Request timed out")
        return [], {
            "openaq_configured": True,
            "openaq_status": "timeout",
            "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            "error": f"OpenAQ v3 timed out after {Config.HTTP_TIMEOUT_SECONDS}s",
        }
    except (httpx.RequestError, ValueError) as exc:
        logger.warning("[AeroPulse OpenAQ] Request error %s", type(exc).__name__)
        return [], {
            "openaq_configured": True,
            "openaq_status": "error",
            "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
            "error": f"OpenAQ v3 request failed: {type(exc).__name__}",
        }


def _build_reference_unavailable_stations(base: Dict[str, Any], obs_time: str) -> List[Dict[str, Any]]:
    return [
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
            "category": "City Grid Only",
            "statusClass": "status-unavailable",
            "color": "#71717A",
            "lastUpdated": obs_time,
            "hardware": st.get("hardware", "Reference Node"),
            "data_mode": "unavailable",
        }
        for st in base.get("stations", [])
    ]


def _is_valid_us_aqi(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 500


def _fetch_live_city_telemetry(base: Dict[str, Any], standard: str) -> Dict[str, Any]:
    """
    Fetches live air quality & weather separately.
    Open-Meteo Air Quality is the authoritative AQI source; weather falls back across
    Open-Meteo Weather -> optional WeatherAPI (when configured) -> MET Norway Forecast 2.0.
    Air-quality success is preserved even if every weather provider fails.
    """
    if not Config.ALLOW_LIVE_PROVIDERS:
        return _unavailable_payload(base, standard, "Live providers are disabled in backend configuration.")

    std = (standard or "epa").lower()
    use_cache = httpx.Client is _REAL_HTTPX_CLIENT
    cache_key = (base["id"], std)
    if use_cache:
        now = time.monotonic()
        with _LIVE_TELEMETRY_CACHE_LOCK:
            entry = _LIVE_TELEMETRY_CACHE.get(cache_key)
            if entry is not None and (now - entry[0]) < _LIVE_TELEMETRY_CACHE_TTL_SECONDS:
                return dict(entry[1])

    lat, lon = base["coords"]
    headers = {"Accept": "application/json", "User-Agent": "AeroPulse/2.0"}
    has_openaq = bool((Config.OPENAQ_API_KEY or "").strip())

    def _run_aq():
        with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
            return _fetch_open_meteo_air_quality(client, lat, lon)

    def _run_wx():
        with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
            return _fetch_open_meteo_weather(client, lat, lon)

    openaq_future = None
    with ThreadPoolExecutor(max_workers=3 if has_openaq else 2) as pool:
        aq_future = pool.submit(_run_aq)
        wx_future = pool.submit(_run_wx)
        if has_openaq:
            openaq_future = pool.submit(fetch_openaq_live_stations, lat, lon, std, base["name"])
        try:
            aq_json, aq_err = aq_future.result()
        except Exception as exc:
            aq_json, aq_err = None, f"Air quality fetch failed: {exc}"
        try:
            wx_json, wx_err = wx_future.result()
        except Exception as exc:
            wx_json, wx_err = None, f"Weather fetch failed: {exc}"

        openaq_result = None
        if openaq_future is not None and aq_json is not None:
            try:
                openaq_result = openaq_future.result()
            except Exception as exc:
                openaq_result = ([], {
                    "openaq_configured": True,
                    "openaq_status": "error",
                    "freshness_threshold_hours": OPENAQ_FRESHNESS_HOURS,
                    "error": f"OpenAQ fetch failed: {exc}",
                })

    if aq_json is None:
        return _unavailable_payload(base, standard, aq_err or "External Open-Meteo Air Quality provider request failed.")

    curr_aq = aq_json.get("current") or {}
    curr_wx = (wx_json.get("current") or {}) if isinstance(wx_json, dict) else {}

    pm25 = curr_aq.get("pm2_5")
    pm10 = curr_aq.get("pm10")
    o3_ug = curr_aq.get("ozone")
    no2_ug = curr_aq.get("nitrogen_dioxide")
    so2_ug = curr_aq.get("sulphur_dioxide")
    co_ug = curr_aq.get("carbon_monoxide")

    o3_ppb = ugm3_to_ppb(o3_ug, "o3")
    no2_ppb = ugm3_to_ppb(no2_ug, "no2")
    so2_ppb = ugm3_to_ppb(so2_ug, "so2")
    co_ppm = mgm3_to_ppm(round(co_ug / 1000.0, 4)) if co_ug is not None else None

    pollutant_values = {
        "pm25": pm25,
        "pm10": pm10,
        "o3": o3_ppb,
        "no2": no2_ppb,
        "so2": so2_ppb,
        "co": co_ppm,
    }
    std = (standard or "epa").lower()
    aqi_info = compute_aqi_from_pollutants(pollutant_values, standard=std)

    provider_us_aqi = curr_aq.get("us_aqi")
    valid_provider_us_aqi = round(provider_us_aqi) if _is_valid_us_aqi(provider_us_aqi) else None
    if std == "epa" and valid_provider_us_aqi is not None:
        display_aqi = valid_provider_us_aqi
        display_cls = classify_aqi(display_aqi, "epa")
    else:
        display_aqi = aqi_info["aqi"]
        display_cls = {
            "category": aqi_info["category"],
            "status_class": aqi_info["status_class"],
            "color": aqi_info["color"],
            "health_interpretation": aqi_info["health_interpretation"],
        }

    raw_pollutants = {k: {"value": v} for k, v in pollutant_values.items()}
    enriched_pollutants = _enrich_pollutants(raw_pollutants)

    obs_time = curr_aq.get("time") or datetime.now(timezone.utc).isoformat()
    weather_mode = "unavailable"
    weather_source = "Unavailable"
    weather_fallback_err = wx_err

    if wx_json is not None and curr_wx:
        temp_c = curr_wx.get("temperature_2m")
        temp_f = round((temp_c * 9 / 5) + 32, 1) if temp_c is not None else None
        wind_kmh = curr_wx.get("wind_speed_10m")
        wind_dir = _wind_deg_to_compass(curr_wx.get("wind_direction_10m"))
        weather = {
            "tempC": temp_c,
            "tempF": temp_f,
            "humidity": curr_wx.get("relative_humidity_2m"),
            "windSpeedKmh": wind_kmh,
            "windSpeed": f"{wind_kmh} km/h" if wind_kmh is not None else "Unavailable",
            "windDirection": wind_dir,
            "pressure": f"{curr_wx.get('surface_pressure')} hPa" if curr_wx.get("surface_pressure") is not None else "Unavailable",
            "uvIndex": "N/A (Open-Meteo)",
            "visibility": "N/A",
            "condition": "Live Atmospheric Observation",
            "source": "Open-Meteo Weather",
            "sourceType": "observation",
        }
        weather_mode = "live"
        weather_source = "Open-Meteo Weather API"
    else:
        fallback_weather = None
        if Config.WEATHERAPI_KEY:
            fallback_weather, wapi_err = _fetch_weatherapi_current(lat, lon)
            if fallback_weather is not None:
                weather = fallback_weather
                weather_mode = "live"
                weather_source = "WeatherAPI Current Observation"
            elif wapi_err:
                weather_fallback_err = wapi_err

        if fallback_weather is None:
            met_weather, met_err = _fetch_met_norway_forecast(lat, lon)
            if met_weather is not None:
                weather = met_weather
                weather_mode = "forecast"
                weather_source = "MET Norway Locationforecast 2.0 (FORECAST)"
            else:
                if met_err:
                    weather_fallback_err = f"{wx_err}; {met_err}" if wx_err else met_err
                weather = {
                    "tempC": None,
                    "tempF": None,
                    "humidity": None,
                    "windSpeedKmh": None,
                    "windSpeed": "Unavailable",
                    "windDirection": "N/A",
                    "pressure": "Unavailable",
                    "uvIndex": "Unavailable",
                    "visibility": "Unavailable",
                    "condition": "Weather Telemetry Unavailable",
                    "source": "Unavailable",
                    "sourceType": "unavailable",
                }
                weather_mode = "unavailable"
                weather_source = "Unavailable"

    # Optional OpenAQ v3 live stations when OPENAQ_API_KEY is configured
    openaq_meta: Dict[str, Any] = {"openaq_configured": has_openaq, "openaq_status": "not_configured"}
    if has_openaq and openaq_result is not None:
        openaq_stations, openaq_meta = openaq_result
        if openaq_stations:
            stations = openaq_stations
            stations_source = "OpenAQ v3"
        else:
            stations = _build_reference_unavailable_stations(base, obs_time)
            stations_source = "Reference Grid Metadata"
    else:
        stations = _build_reference_unavailable_stations(base, obs_time)
        stations_source = "Reference Grid Metadata"

    alert_aqi_info = {
        **aqi_info,
        "aqi": display_aqi,
        "category": display_cls["category"],
    }
    alerts = _build_alerts(base["name"], alert_aqi_info, enriched_pollutants, [], "live")
    if weather_mode == "unavailable" and weather_fallback_err:
        alerts.append({
            "id": "alert-weather-unavailable",
            "severity": "info",
            "kind": "system",
            "title": "Weather Dispersion Data Unavailable",
            "message": f"Live air-quality readings are active, though meteorological context could not be retrieved ({weather_fallback_err}).",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    if weather_mode == "live" and weather_source == "Open-Meteo Weather API":
        combined_data_source = "Open-Meteo Air Quality & Weather API (CAMS/ECMWF)"
        desc_text = "Live gridded atmospheric composition and meteorological observations fetched from Open-Meteo."
    elif weather_mode == "live":
        combined_data_source = f"Open-Meteo Air Quality (CAMS/ECMWF) + {weather_source}"
        desc_text = f"Live atmospheric composition from Open-Meteo paired with {weather_source}."
    elif weather_mode == "forecast":
        combined_data_source = "Open-Meteo Air Quality (CAMS/ECMWF) + MET Norway Locationforecast 2.0 (Forecast)"
        desc_text = "Live atmospheric composition from Open-Meteo paired with MET Norway Locationforecast 2.0 meteorological forecast."
    else:
        combined_data_source = "Open-Meteo Air Quality API (CAMS/ECMWF)"
        desc_text = "Live atmospheric composition from Open-Meteo (meteorological context unavailable)."

    who_ratio_str = (
        f"{round(((pm25 - 15.0) / 15.0) * 100)}% vs WHO 24h (15 µg/m³)"
        if pm25 is not None else "WHO comparison unavailable"
    )

    payload = {
        "id": base["id"],
        "name": base["name"],
        "state": base.get("state", ""),
        "country": base["country"],
        "timezone": aq_json.get("timezone_abbreviation", "UTC"),
        "coords": base["coords"],
        "data_mode": "live",
        "data_source": combined_data_source,
        "weather_mode": weather_mode,
        "weather_source": weather_source,
        "stations_source": stations_source,
        "openaq_configured": openaq_meta.get("openaq_configured", False),
        "openaq_status": openaq_meta.get("openaq_status", "not_configured"),
        "freshness": "Live Upstream Fetch",
        "lastUpdated": obs_time,
        "lastUpdatedLabel": obs_time.replace("T", " "),
        "aqi": display_aqi,
        "provider_us_aqi": valid_provider_us_aqi,
        "standard": aqi_info["standard"],
        "status": display_cls["category"],
        "statusClass": display_cls["status_class"],
        "statusColor": display_cls["color"],
        "healthInterpretation": display_cls["health_interpretation"],
        "aqiLimitations": aqi_info["limitations"],
        "subIndices": aqi_info["sub_indices"],
        "primaryPollutant": aqi_info["dominant_pollutant"] or "Unavailable",
        "whoComparison": who_ratio_str,
        "headline": f"Live {display_cls['category']} Air Quality",
        "description": desc_text,
        "weather": weather,
        "recommendations": _build_recommendations(display_aqi),
        "pollutants": enriched_pollutants,
        "stations": stations,
        "alerts": alerts,
    }
    if use_cache:
        with _LIVE_TELEMETRY_CACHE_LOCK:
            _LIVE_TELEMETRY_CACHE[cache_key] = (time.monotonic(), dict(payload))
    return payload


def _unavailable_payload(base: Dict[str, Any], standard: str, reason: str) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    empty_pollutants = _enrich_pollutants({})
    return {
        "id": base["id"],
        "name": base["name"],
        "state": base.get("state", ""),
        "country": base["country"],
        "timezone": base.get("timezone", "UTC"),
        "coords": base["coords"],
        "data_mode": "unavailable",
        "data_source": "Live Provider Unavailable",
        "freshness": "Fetch Failed",
        "error": reason,
        "lastUpdated": now_iso,
        "lastUpdatedLabel": "Unavailable",
        "aqi": None,
        "standard": standard,
        "status": "Unavailable",
        "statusClass": "status-unavailable",
        "statusColor": "#71717A",
        "healthInterpretation": "Live observations could not be retrieved. Switch to Demo Simulation Mode or retry.",
        "aqiLimitations": "No valid pollutant concentration measurements available.",
        "subIndices": {},
        "primaryPollutant": "Unavailable",
        "whoComparison": "Unavailable",
        "headline": "Live Telemetry Unavailable",
        "description": reason,
        "weather": {
            "tempC": None, "tempF": None, "humidity": None,
            "windSpeedKmh": None, "windSpeed": "Unavailable",
            "windDirection": "N/A", "pressure": "Unavailable",
            "uvIndex": "Unavailable", "visibility": "Unavailable", "condition": "Unavailable",
        },
        "recommendations": _build_recommendations(None),
        "pollutants": empty_pollutants,
        "stations": [],
        "alerts": [{
            "id": "alert-live-unavailable",
            "severity": "warning",
            "kind": "system",
            "title": "Live Data Feed Unavailable",
            "message": reason,
            "timestamp": now_iso,
        }],
    }
