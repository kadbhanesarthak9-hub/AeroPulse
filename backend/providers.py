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
import time
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List, Tuple
import httpx

from config import Config
from aqi_engine import classify_aqi, compute_aqi_from_pollutants, ugm3_to_ppb, mgm3_to_ppm

logger = logging.getLogger(__name__)

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
OPEN_METEO_WX_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_AQ_CURRENT_VARS = "us_aqi,pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone"
OPEN_METEO_WX_CURRENT_VARS = "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,wind_direction_10m"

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


def _is_valid_us_aqi(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 500


def _fetch_live_city_telemetry(base: Dict[str, Any], standard: str) -> Dict[str, Any]:
    """
    Fetches live air quality & weather separately from Open-Meteo (free, no key required).
    Air-quality success is preserved even if the separate weather request fails.
    On air-quality failure, returns explicit 'unavailable' payload—never faking live readings.
    """
    if not Config.ALLOW_LIVE_PROVIDERS:
        return _unavailable_payload(base, standard, "Live providers are disabled in backend configuration.")

    lat, lon = base["coords"]
    headers = {"Accept": "application/json", "User-Agent": "AeroPulse/2.0"}
    with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
        aq_json, aq_err = _fetch_open_meteo_air_quality(client, lat, lon)
        if aq_json is None:
            return _unavailable_payload(base, standard, aq_err or "External Open-Meteo Air Quality provider request failed.")
        wx_json, wx_err = _fetch_open_meteo_weather(client, lat, lon)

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
    if wx_json is not None:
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
        }
    else:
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
        }

    # Preserve station list metadata with unavailable live station-level sub-feeds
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
            "category": "City Grid Only",
            "statusClass": "status-unavailable",
            "color": "#71717A",
            "lastUpdated": obs_time,
            "hardware": st.get("hardware", "Reference Node"),
            "data_mode": "unavailable",
        }
        for st in base.get("stations", [])
    ]

    alert_aqi_info = {
        **aqi_info,
        "aqi": display_aqi,
        "category": display_cls["category"],
    }
    alerts = _build_alerts(base["name"], alert_aqi_info, enriched_pollutants, [], "live")
    if wx_json is None and wx_err:
        alerts.append({
            "id": "alert-weather-unavailable",
            "severity": "info",
            "kind": "system",
            "title": "Weather Dispersion Data Unavailable",
            "message": f"Live air-quality readings are active, though meteorological context could not be retrieved ({wx_err}).",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    who_ratio_str = (
        f"{round(((pm25 - 15.0) / 15.0) * 100)}% vs WHO 24h (15 µg/m³)"
        if pm25 is not None else "WHO comparison unavailable"
    )

    return {
        "id": base["id"],
        "name": base["name"],
        "state": base.get("state", ""),
        "country": base["country"],
        "timezone": aq_json.get("timezone_abbreviation", "UTC"),
        "coords": base["coords"],
        "data_mode": "live",
        "data_source": "Open-Meteo Air Quality & Weather API (CAMS/ECMWF)" if wx_json is not None else "Open-Meteo Air Quality API (CAMS/ECMWF)",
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
        "description": "Live gridded atmospheric composition and meteorological observations fetched from Open-Meteo.",
        "weather": weather,
        "recommendations": _build_recommendations(display_aqi),
        "pollutants": enriched_pollutants,
        "stations": stations,
        "alerts": alerts,
    }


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
