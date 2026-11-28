# AeroPulse Architecture & Technical Specification (v2.0)

## 1. System Overview

AeroPulse is a modular Urban Air Quality Intelligence Platform built with a zero-bundler Vanilla JS + CSS design system frontend and a modular Python Flask REST backend.

```
+------------------------------------------------------------------------------+
|                       AEROPULSE FRONTEND (10-VIEW SPA)                       |
|  Command Centre • Live Air Intelligence • Geo Intelligence (Leaflet)         |
|  Monitoring Stations • Predictive Analytics (Chart.js) • AI Air Copilot      |
|  City Comparison • Family Wellness • Indoor Air Advisor • Settings           |
+------------------------------------------------------------------------------+
                                      |
                                      v
+------------------------------------------------------------------------------+
|                    AeroDataService + AeroAqiEngine                           |
|  Modes: [demo (client)] | [flask-demo] | [flask-live (Open-Meteo)]          |
+------------------------------------------------------------------------------+
                                      |
                                      v
+------------------------------------------------------------------------------+
|                       MODULAR PYTHON FLASK BACKEND                           |
|  • config.py         -> Environment variables (.env / Secret Manager)        |
|  • aqi_engine.py     -> US EPA, India NAQI, EU CAQI, WHO Ratio breakpoints   |
|  • providers.py      -> Demo dataset + Open-Meteo live provider + error safe |
|  • forecast_engine.py-> Strictly separated historical vs 24h forecast series |
|  • ai_copilot.py     -> Google Gemini (google-genai) + grounded fallback     |
|  • routes.py         -> Validated REST endpoints (/health, /api/*)           |
+------------------------------------------------------------------------------+
```

## 2. Scientific & Data Integrity Principles

1. **Missing ≠ Zero**: Unavailable sensor readings remain `null` / `Unavailable` across backend and UI.
2. **Concentration ≠ AQI**: Raw physical units (`µg/m³`, `ppb`, `ppm`) are displayed separately from composite AQI scores.
3. **Standard Consistency**: Switching between US EPA, India CPCB NAQI, EU CAQI, and WHO 2021 Ratio recalculates values consistently across all views and comparisons.
4. **Transparent Data States**: Every screen explicitly badges `DEMO DATA`, `LIVE DATA`, `HISTORICAL`, `FORECAST`, or `UNAVAILABLE`.
