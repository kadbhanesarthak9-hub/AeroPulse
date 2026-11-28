"""
AeroPulse AQI Calculation & Normalization Engine.
Implements US EPA AQI (0-500), India CPCB NAQI (0-500), EU CAQI (0-100+),
and WHO 2021 Guideline Ratio Index while preserving missing (None) values.
"""

from typing import Dict, List, Optional, Tuple, Any

# Standard molecular weights at 25°C, 1 atm for ppb -> µg/m³ conversion
# µg/m³ = ppb * (MW / 24.45)
MOLECULAR_WEIGHTS = {
    "o3": 48.00,
    "no2": 46.01,
    "so2": 64.07,
    "co": 28.01,  # ppm -> mg/m³ = ppm * (28.01 / 24.45)
}

# US EPA AQI Breakpoints: (C_low, C_high, I_low, I_high)
# Units: pm25 (µg/m³), pm10 (µg/m³), o3 (ppb 8h), no2 (ppb 1h), so2 (ppb 1h), co (ppm 8h)
EPA_BREAKPOINTS: Dict[str, List[Tuple[float, float, int, int]]] = {
    "pm25": [
        (0.0, 9.0, 0, 50),
        (9.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 125.4, 151, 200),
        (125.5, 225.4, 201, 300),
        (225.5, 500.4, 301, 500),
    ],
    "pm10": [
        (0, 54, 0, 50),
        (55, 154, 51, 100),
        (155, 254, 101, 150),
        (255, 354, 151, 200),
        (355, 424, 201, 300),
        (425, 604, 301, 500),
    ],
    "o3": [
        (0, 54, 0, 50),
        (55, 70, 51, 100),
        (71, 85, 101, 150),
        (86, 105, 151, 200),
        (106, 200, 201, 300),
        (201, 404, 301, 500),
    ],
    "no2": [
        (0, 53, 0, 50),
        (54, 100, 51, 100),
        (101, 360, 101, 150),
        (361, 649, 151, 200),
        (650, 1249, 201, 300),
        (1250, 2049, 301, 500),
    ],
    "so2": [
        (0, 35, 0, 50),
        (36, 75, 51, 100),
        (76, 185, 101, 150),
        (186, 304, 151, 200),
        (305, 604, 201, 300),
        (605, 1004, 301, 500),
    ],
    "co": [
        (0.0, 4.4, 0, 50),
        (4.5, 9.4, 51, 100),
        (9.5, 12.4, 101, 150),
        (12.5, 15.4, 151, 200),
        (15.5, 30.4, 201, 300),
        (30.5, 50.4, 301, 500),
    ],
}

# India CPCB NAQI Breakpoints (all µg/m³ except CO mg/m³)
NAQI_BREAKPOINTS: Dict[str, List[Tuple[float, float, int, int]]] = {
    "pm25": [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200), (91, 120, 201, 300), (121, 250, 301, 400), (251, 500, 401, 500)],
    "pm10": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 250, 101, 200), (251, 350, 201, 300), (351, 430, 301, 400), (431, 600, 401, 500)],
    "no2": [(0, 40, 0, 50), (41, 80, 51, 100), (81, 180, 101, 200), (181, 280, 201, 300), (281, 400, 301, 400), (401, 800, 401, 500)],
    "o3": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 168, 101, 200), (169, 208, 201, 300), (209, 748, 301, 400), (749, 1000, 401, 500)],
    "so2": [(0, 40, 0, 50), (41, 80, 51, 100), (81, 380, 101, 200), (381, 800, 201, 300), (801, 1600, 301, 400), (1601, 2400, 401, 500)],
    "co": [(0.0, 1.0, 0, 50), (1.1, 2.0, 51, 100), (2.1, 10.0, 101, 200), (10.1, 17.0, 201, 300), (17.1, 34.0, 301, 400), (34.1, 50.0, 401, 500)],
}

# European CAQI Breakpoints (hourly grid, µg/m³)
CAQI_BREAKPOINTS: Dict[str, List[Tuple[float, float, int, int]]] = {
    "pm25": [(0, 15, 0, 25), (15.1, 30, 26, 50), (30.1, 55, 51, 75), (55.1, 110, 76, 100), (110.1, 300, 101, 200)],
    "pm10": [(0, 25, 0, 25), (25.1, 50, 26, 50), (50.1, 90, 51, 75), (90.1, 180, 76, 100), (180.1, 450, 101, 200)],
    "no2": [(0, 50, 0, 25), (50.1, 100, 26, 50), (100.1, 200, 51, 75), (200.1, 400, 76, 100), (400.1, 800, 101, 200)],
    "o3": [(0, 60, 0, 25), (60.1, 120, 26, 50), (120.1, 180, 51, 75), (180.1, 240, 76, 100), (240.1, 480, 101, 200)],
}

WHO_TARGETS_UG_M3 = {
    "pm25": 15.0,
    "pm10": 45.0,
    "o3": 100.0,
    "no2": 25.0,
    "so2": 40.0,
    "co_mg_m3": 4.0,
}

POLLUTANT_LABELS = {
    "pm25": "PM2.5",
    "pm10": "PM10",
    "o3": "O₃",
    "no2": "NO₂",
    "so2": "SO₂",
    "co": "CO",
}


def ppb_to_ugm3(ppb: Optional[float], key: str) -> Optional[float]:
    if ppb is None:
        return None
    mw = MOLECULAR_WEIGHTS.get(key)
    if not mw:
        return ppb
    return round(ppb * (mw / 24.45), 2)


def ugm3_to_ppb(ugm3: Optional[float], key: str) -> Optional[float]:
    if ugm3 is None:
        return None
    mw = MOLECULAR_WEIGHTS.get(key)
    if not mw:
        return ugm3
    return round(ugm3 * (24.45 / mw), 2)


def ppm_to_mgm3(ppm: Optional[float]) -> Optional[float]:
    if ppm is None:
        return None
    return round(ppm * (MOLECULAR_WEIGHTS["co"] / 24.45), 3)


def mgm3_to_ppm(mgm3: Optional[float]) -> Optional[float]:
    if mgm3 is None:
        return None
    return round(mgm3 * (24.45 / MOLECULAR_WEIGHTS["co"]), 3)


def _linear_interpolate(conc: float, breakpoints: List[Tuple[float, float, int, int]]) -> int:
    if conc < 0:
        return 0
    for c_low, c_high, i_low, i_high in breakpoints:
        if conc <= c_high:
            if c_high == c_low:
                return i_high
            ratio = (conc - c_low) / (c_high - c_low)
            val = i_low + ratio * (i_high - i_low)
            return max(0, round(val))
    return breakpoints[-1][3]


def classify_aqi(aqi: Optional[int], standard: str = "epa") -> Dict[str, str]:
    if aqi is None:
        return {
            "category": "Unavailable",
            "status_class": "status-unavailable",
            "color": "#71717A",
            "health_interpretation": "Insufficient recent pollutant measurements to compute an index.",
        }

    std = (standard or "epa").lower()
    if std == "in":
        if aqi <= 50:
            return {"category": "Good", "status_class": "status-good", "color": "#16A34A", "health_interpretation": "Minimal impact on general health."}
        if aqi <= 100:
            return {"category": "Satisfactory", "status_class": "status-good", "color": "#22C55E", "health_interpretation": "Minor breathing discomfort to sensitive people."}
        if aqi <= 200:
            return {"category": "Moderate", "status_class": "status-moderate", "color": "#D97706", "health_interpretation": "Breathing discomfort to people with lung, asthma, and heart conditions."}
        if aqi <= 300:
            return {"category": "Poor", "status_class": "status-sensitive", "color": "#EA580C", "health_interpretation": "Breathing discomfort to most people on prolonged exposure."}
        if aqi <= 400:
            return {"category": "Very Poor", "status_class": "status-unhealthy", "color": "#DC2626", "health_interpretation": "Respiratory illness on prolonged exposure."}
        return {"category": "Severe", "status_class": "status-hazardous", "color": "#7F1D1D", "health_interpretation": "Affects healthy people and seriously impacts those with existing conditions."}

    if std == "eu":
        if aqi <= 25:
            return {"category": "Very Low", "status_class": "status-good", "color": "#16A34A", "health_interpretation": "Very clean ambient air; ideal for outdoor activities."}
        if aqi <= 50:
            return {"category": "Low", "status_class": "status-good", "color": "#22C55E", "health_interpretation": "Low pollution burden across monitored pollutants."}
        if aqi <= 75:
            return {"category": "Medium", "status_class": "status-moderate", "color": "#D97706", "health_interpretation": "Moderate urban pollution; sensitive individuals monitor symptoms."}
        if aqi <= 100:
            return {"category": "High", "status_class": "status-sensitive", "color": "#EA580C", "health_interpretation": "Elevated pollution; consider reducing strenuous outdoor activity."}
        return {"category": "Very High", "status_class": "status-unhealthy", "color": "#DC2626", "health_interpretation": "High pollution alert; limit outdoor exertion."}

    if std == "who":
        if aqi <= 50:
            return {"category": "Within WHO 24h", "status_class": "status-good", "color": "#16A34A", "health_interpretation": "Pollutants remain at or below WHO 2021 24-hour reference guidelines."}
        if aqi <= 100:
            return {"category": "Near WHO Target", "status_class": "status-moderate", "color": "#D97706", "health_interpretation": "Approaching or slightly exceeding WHO 2021 24-hour guideline targets."}
        if aqi <= 150:
            return {"category": "Above WHO Target", "status_class": "status-sensitive", "color": "#EA580C", "health_interpretation": "Noticeably above WHO 2021 24-hour reference thresholds."}
        return {"category": "High WHO Exceedance", "status_class": "status-unhealthy", "color": "#DC2626", "health_interpretation": "Substantially above WHO 2021 24-hour guideline thresholds."}

    # Default: US EPA
    if aqi <= 50:
        return {"category": "Good", "status_class": "status-good", "color": "#16A34A", "health_interpretation": "Air quality is satisfactory and poses little or no risk."}
    if aqi <= 100:
        return {"category": "Moderate", "status_class": "status-moderate", "color": "#D97706", "health_interpretation": "Acceptable air quality; unusually sensitive people may experience mild effects."}
    if aqi <= 150:
        return {"category": "Unhealthy for Sensitive Groups", "status_class": "status-sensitive", "color": "#EA580C", "health_interpretation": "Sensitive groups (asthma, children, older adults) may experience health effects."}
    if aqi <= 200:
        return {"category": "Unhealthy", "status_class": "status-unhealthy", "color": "#DC2626", "health_interpretation": "Everyone may begin to experience health effects; sensitive groups more seriously."}
    if aqi <= 300:
        return {"category": "Very Unhealthy", "status_class": "status-very-unhealthy", "color": "#9333EA", "health_interpretation": "Health alert: risk of health effects is increased for everyone."}
    return {"category": "Hazardous", "status_class": "status-hazardous", "color": "#7F1D1D", "health_interpretation": "Emergency conditions: entire population is likely to be affected."}


def compute_aqi_from_pollutants(pollutant_values: Dict[str, Optional[float]], standard: str = "epa") -> Dict[str, Any]:
    """
    Computes AQI and sub-indices from normalized pollutant concentrations.
    Expected input units:
      pm25: µg/m³, pm10: µg/m³, o3: ppb, no2: ppb, so2: ppb, co: ppm
    Missing values must be None and are never coerced to 0.
    """
    std = (standard or "epa").lower()
    sub_indices: Dict[str, int] = {}

    if std == "in":
        converted = {
            "pm25": pollutant_values.get("pm25"),
            "pm10": pollutant_values.get("pm10"),
            "o3": ppb_to_ugm3(pollutant_values.get("o3"), "o3"),
            "no2": ppb_to_ugm3(pollutant_values.get("no2"), "no2"),
            "so2": ppb_to_ugm3(pollutant_values.get("so2"), "so2"),
            "co": ppm_to_mgm3(pollutant_values.get("co")),
        }
        for key, bps in NAQI_BREAKPOINTS.items():
            val = converted.get(key)
            if val is not None:
                sub_indices[key] = _linear_interpolate(float(val), bps)
        limitation = (
            "India CPCB NAQI normally requires 24-hour averages (8-hour for CO/O3) and at least 3 pollutants "
            "including PM2.5 or PM10. Instantaneous hourly readings are mapped onto NAQI breakpoints for situational comparison."
        )
    elif std == "eu":
        converted = {
            "pm25": pollutant_values.get("pm25"),
            "pm10": pollutant_values.get("pm10"),
            "o3": ppb_to_ugm3(pollutant_values.get("o3"), "o3"),
            "no2": ppb_to_ugm3(pollutant_values.get("no2"), "no2"),
        }
        for key, bps in CAQI_BREAKPOINTS.items():
            val = converted.get(key)
            if val is not None:
                sub_indices[key] = _linear_interpolate(float(val), bps)
        limitation = "European CAQI grid evaluates hourly PM2.5, PM10, NO2, and O3 in µg/m³."
    elif std == "who":
        converted = {
            "pm25": pollutant_values.get("pm25"),
            "pm10": pollutant_values.get("pm10"),
            "o3": ppb_to_ugm3(pollutant_values.get("o3"), "o3"),
            "no2": ppb_to_ugm3(pollutant_values.get("no2"), "no2"),
            "so2": ppb_to_ugm3(pollutant_values.get("so2"), "so2"),
            "co": ppm_to_mgm3(pollutant_values.get("co")),
        }
        targets = {
            "pm25": WHO_TARGETS_UG_M3["pm25"],
            "pm10": WHO_TARGETS_UG_M3["pm10"],
            "o3": WHO_TARGETS_UG_M3["o3"],
            "no2": WHO_TARGETS_UG_M3["no2"],
            "so2": WHO_TARGETS_UG_M3["so2"],
            "co": WHO_TARGETS_UG_M3["co_mg_m3"],
        }
        for key, target in targets.items():
            val = converted.get(key)
            if val is not None and target > 0:
                sub_indices[key] = max(0, round((float(val) / target) * 50))
        limitation = (
            "WHO 2021 Ratio Index scales each pollutant so 50 equals the WHO 24-hour guideline target "
            "(8-hour peak for O3). Useful for health-benchmark comparison; not an official regulatory AQI."
        )
    else:
        std = "epa"
        for key, bps in EPA_BREAKPOINTS.items():
            val = pollutant_values.get(key)
            if val is not None:
                sub_indices[key] = _linear_interpolate(float(val), bps)
        limitation = (
            "US EPA AQI (2024 PM2.5 breakpoints) normally uses 24-hour averages for PM2.5/PM10 and 8-hour averages for O3/CO. "
            "Applying breakpoints to instantaneous readings provides a NowCast-style snapshot."
        )

    if not sub_indices:
        classification = classify_aqi(None, std)
        return {
            "aqi": None,
            "standard": std,
            "dominant_pollutant": None,
            "dominant_pollutant_key": None,
            "sub_indices": {},
            "limitations": limitation,
            **classification,
        }

    dom_key = max(sub_indices, key=lambda k: sub_indices[k])
    overall_aqi = sub_indices[dom_key]
    classification = classify_aqi(overall_aqi, std)

    return {
        "aqi": overall_aqi,
        "standard": std,
        "dominant_pollutant": POLLUTANT_LABELS.get(dom_key, dom_key.upper()),
        "dominant_pollutant_key": dom_key,
        "sub_indices": sub_indices,
        "limitations": limitation,
        **classification,
    }


def get_standards_documentation() -> Dict[str, Any]:
    return {
        "standards": [
            {
                "id": "epa",
                "name": "US EPA AQI (0-500)",
                "scale": "0 - 500",
                "summary": "Breakpoint piecewise linear interpolation across PM2.5, PM10, O3, NO2, SO2, and CO.",
                "limitation": "Instantaneous readings approximate 24h/8h averaging windows.",
            },
            {
                "id": "in",
                "name": "India CPCB NAQI (0-500)",
                "scale": "0 - 500",
                "summary": "National Air Quality Index defined by CPCB India across 6 criteria pollutants in µg/m³ / mg/m³.",
                "limitation": "Official CPCB daily NAQI requires 24h averages and minimum 3 pollutants.",
            },
            {
                "id": "eu",
                "name": "European CAQI (0-100+)",
                "scale": "0 - 100+",
                "summary": "Common Air Quality Index evaluating hourly urban background PM2.5, PM10, NO2, and O3.",
                "limitation": "SO2 and CO are not primary drivers in the standard urban CAQI grid.",
            },
            {
                "id": "who",
                "name": "WHO 2021 Guideline Ratio",
                "scale": "50 = WHO 24h Limit",
                "summary": "Normalizes pollutants against World Health Organization 2021 24-hour guideline limits.",
                "limitation": "Analytical comparison index, not a national statutory scale.",
            },
        ],
        "who_2021_targets": WHO_TARGETS_UG_M3,
    }
