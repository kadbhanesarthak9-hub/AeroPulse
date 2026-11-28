"""
AeroPulse Historical & Forecast Engine.
Strictly separates observed/historical values from forecast projections.
Never invents accuracy statistics and clearly discloses demo projections.
"""

from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
import httpx

from config import Config
from aqi_engine import compute_aqi_from_pollutants, ugm3_to_ppb
from providers import OPEN_METEO_AQ_URL, fetch_open_meteo_json, load_demo_cities


def get_history_and_forecast(city_id: str, timeframe: str = "24h", standard: str = "epa", source_mode: str = "demo") -> Dict[str, Any]:
    cities = load_demo_cities()
    if city_id not in cities:
        raise KeyError(f"Unknown city '{city_id}'")

    city = cities[city_id]
    generated_at = datetime.now(timezone.utc).isoformat()

    if source_mode == "live" and Config.ALLOW_LIVE_PROVIDERS:
        live_result, live_err = _fetch_open_meteo_series(city, standard)
        if live_result is not None:
            return live_result
        return {
            "city": city_id,
            "city_name": city["name"],
            "standard": standard,
            "timeframe": timeframe,
            "data_mode": "unavailable",
            "generated_at": generated_at,
            "error": live_err or "Live historical/forecast series could not be retrieved from Open-Meteo.",
            "historical": {"labels": [], "aqi": [], "pm25": [], "pm10": [], "data_mode": "unavailable"},
            "forecast": {"labels": [], "aqi": [], "lower": [], "upper": [], "data_mode": "unavailable", "source": "Unavailable"},
        }

    # Demo historical & forecast generation grounded in city's baseline pollutants
    base_pm25 = (city["pollutants"].get("pm25") or {}).get("value") or 12.0
    base_pm10 = (city["pollutants"].get("pm10") or {}).get("value") or 24.0
    base_no2 = (city["pollutants"].get("no2") or {}).get("value") or 18.0
    base_o3 = (city["pollutants"].get("o3") or {}).get("value") or 30.0

    # Compute current baseline AQI in requested standard
    current_aqi = compute_aqi_from_pollutants(
        {"pm25": base_pm25, "pm10": base_pm10, "no2": base_no2, "o3": base_o3},
        standard=standard,
    )["aqi"] or 50

    if timeframe == "7d":
        hist_labels = ["Day -6", "Day -5", "Day -4", "Day -3", "Day -2", "Yesterday", "Today"]
        factors = [0.92, 0.96, 1.08, 1.03, 0.89, 0.95, 1.00]
    elif timeframe == "30d":
        hist_labels = ["W-4", "W-3", "W-2", "W-1", "Current Wk"]
        factors = [0.90, 1.04, 0.97, 0.93, 1.00]
    else:
        hist_labels = ["00:00", "03:00", "06:00", "09:00", "12:00", "15:00", "18:00", "Now"]
        factors = [0.88, 0.82, 0.89, 1.04, 1.08, 1.02, 0.96, 1.00]

    hist_aqi = [max(5, round(current_aqi * f)) for f in factors]
    hist_pm25 = [round(base_pm25 * f, 1) for f in factors]
    hist_pm10 = [round(base_pm10 * f, 1) for f in factors]

    # Separate Demo Forecast Horizon (+3h .. +24h) with heuristic spread
    fc_labels = ["+3h", "+6h", "+9h", "+12h", "+15h", "+18h", "+21h", "+24h"]
    fc_factors = [1.04, 1.09, 1.06, 0.98, 0.92, 0.90, 0.95, 0.99]
    fc_aqi: List[int] = []
    fc_lower: List[int] = []
    fc_upper: List[int] = []

    for idx, f in enumerate(fc_factors):
        pt = max(5, round(current_aqi * f))
        spread = round(max(4, pt * (0.07 + idx * 0.02)))
        fc_aqi.append(pt)
        fc_lower.append(max(0, pt - spread))
        fc_upper.append(pt + spread)

    diurnal_hours = ["00h", "03h", "06h", "09h", "12h", "15h", "18h", "21h"]
    diurnal_factors = [0.85, 0.78, 0.90, 1.12, 1.04, 0.98, 1.16, 0.95]
    diurnal_pm25 = [round(base_pm25 * f, 1) for f in diurnal_factors]

    return {
        "city": city_id,
        "city_name": city["name"],
        "standard": standard,
        "timeframe": timeframe,
        "data_mode": "demo",
        "generated_at": generated_at,
        "historical": {
            "labels": hist_labels,
            "aqi": hist_aqi,
            "pm25": hist_pm25,
            "pm10": hist_pm10,
            "diurnal_labels": diurnal_hours,
            "diurnal_pm25": diurnal_pm25,
            "data_mode": "demo_historical",
            "source": "AeroPulse Simulated Historical Series",
        },
        "forecast": {
            "labels": fc_labels,
            "aqi": fc_aqi,
            "lower": fc_lower,
            "upper": fc_upper,
            "horizon_hours": 24,
            "generated_at": generated_at,
            "data_mode": "demo_forecast",
            "source": "AeroPulse Demo Diurnal Projection (Illustrative Only)",
            "uncertainty_note": "Shaded band shows illustrative heuristic spread widening with forecast horizon; not a calibrated statistical confidence interval or guaranteed outcome.",
        },
    }


def _fetch_open_meteo_series(city: Dict[str, Any], standard: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    lat, lon = city["coords"]
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "pm2_5,pm10,ozone,nitrogen_dioxide",
        "past_days": 1,
        "forecast_days": 2,
        "timezone": "auto",
    }
    headers = {"Accept": "application/json", "User-Agent": "AeroPulse/2.0"}
    with httpx.Client(timeout=Config.HTTP_TIMEOUT_SECONDS, headers=headers) as client:
        payload, err = fetch_open_meteo_json(
            client,
            OPEN_METEO_AQ_URL,
            params,
            provider_label="Open-Meteo Air Quality Series",
        )
    if payload is None:
        return None, err

    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    pm25_list = hourly.get("pm2_5") or []
    pm10_list = hourly.get("pm10") or []
    o3_list = hourly.get("ozone") or []
    no2_list = hourly.get("nitrogen_dioxide") or []

    if not times:
        return None, "Open-Meteo Air Quality Series returned empty hourly timestamps."

    # First 24 points = past 24h observations/reanalysis; next 24 points = +24h forecast
    hist_slice = range(0, min(24, len(times)), 3)
    fc_slice = range(24, min(48, len(times)), 3)

    hist_labels, hist_aqi, hist_pm25, hist_pm10 = [], [], [], []
    for i in hist_slice:
        hist_labels.append(times[i][-5:])
        p25 = pm25_list[i] if i < len(pm25_list) else None
        p10 = pm10_list[i] if i < len(pm10_list) else None
        o3_ppb = ugm3_to_ppb(o3_list[i], "o3") if i < len(o3_list) else None
        no2_ppb = ugm3_to_ppb(no2_list[i], "no2") if i < len(no2_list) else None
        aqi_val = compute_aqi_from_pollutants({"pm25": p25, "pm10": p10, "o3": o3_ppb, "no2": no2_ppb}, standard=standard)["aqi"]
        hist_aqi.append(aqi_val)
        hist_pm25.append(p25)
        hist_pm10.append(p10)

    fc_labels, fc_aqi, fc_lower, fc_upper = [], [], [], []
    for idx, i in enumerate(fc_slice):
        fc_labels.append(times[i][-5:])
        p25 = pm25_list[i] if i < len(pm25_list) else None
        p10 = pm10_list[i] if i < len(pm10_list) else None
        o3_ppb = ugm3_to_ppb(o3_list[i], "o3") if i < len(o3_list) else None
        no2_ppb = ugm3_to_ppb(no2_list[i], "no2") if i < len(no2_list) else None
        aqi_val = compute_aqi_from_pollutants({"pm25": p25, "pm10": p10, "o3": o3_ppb, "no2": no2_ppb}, standard=standard)["aqi"]
        fc_aqi.append(aqi_val)
        if aqi_val is not None:
            spread = round(max(4, aqi_val * (0.08 + idx * 0.02)))
            fc_lower.append(max(0, aqi_val - spread))
            fc_upper.append(aqi_val + spread)
        else:
            fc_lower.append(None)
            fc_upper.append(None)

    generated_at = datetime.now(timezone.utc).isoformat()
    return {
        "city": city["id"],
        "city_name": city["name"],
        "standard": standard,
        "timeframe": "24h",
        "data_mode": "live",
        "generated_at": generated_at,
        "historical": {
            "labels": hist_labels,
            "aqi": hist_aqi,
            "pm25": hist_pm25,
            "pm10": hist_pm10,
            "diurnal_labels": hist_labels,
            "diurnal_pm25": hist_pm25,
            "data_mode": "historical",
            "source": "Open-Meteo Hourly Air Quality Reanalysis",
        },
        "forecast": {
            "labels": fc_labels,
            "aqi": fc_aqi,
            "lower": fc_lower,
            "upper": fc_upper,
            "horizon_hours": 24,
            "generated_at": generated_at,
            "data_mode": "forecast",
            "source": "Open-Meteo CAMS Atmospheric Forecast",
            "uncertainty_note": "Forecast values are model outputs subject to meteorological uncertainty; shaded band illustrates increasing dispersion uncertainty over time.",
        },
    }, None
