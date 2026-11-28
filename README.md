# AeroPulse • Urban Air Quality Intelligence Platform

> **Understand Your Air. Protect Your Tomorrow.**  
> A production-minded Urban Environmental Intelligence SaaS built with semantic HTML5, CSS design tokens, Vanilla JavaScript (Chart.js + Leaflet.js + Lucide), and a modular Python Flask backend ready for Google Gemini and Google Cloud Run.

---

## 1. Key Platform Modules (10 Integrated Views)

1. **Command Centre**: Personalized greeting, city selector, real-time AQI gauge computed under the chosen AQI standard, data mode & freshness badges, weather dispersion context, environmental insights, alert centre, and 6 pollutant intelligence cards.
2. **Live Air Intelligence**: Granular breakdown of PM2.5, PM10, NO₂, SO₂, CO, and O₃ with concentrations, units, trend deltas, WHO 2021 / EPA benchmarks, and timestamps.
3. **Geo Intelligence**: Interactive Leaflet.js map with AQI-styled station markers, offline-node indicators, station popups, filter pills, wind vector overlay, and clearly disclosed 2.4 km estimated coverage rings.
4. **Monitoring Stations**: Searchable, filterable station directory across 12 cities (including Pune, Mumbai, Bengaluru, Delhi, New York, Tokyo, London, Paris, San Francisco, Zurich, Singapore, Sydney) with accurate N/S E/W coordinates, offline/unavailable states, and station historical chart modal.
5. **Predictive Analytics**: Historical observations (`24h`, `7d`, `30d`) strictly separated from 24-hour forecast projections with uncertainty bands, forecast source, and generation timestamp.
6. **AI Air Copilot**: Grounded environmental assistant supporting Gemini (`gemini-4-hydrogen` via `google-genai`) when `GEMINI_API_KEY` is configured on the backend, with a grounded demo fallback that handles city comparisons (e.g., *"Compare Pune and Mumbai"*), pollutant meanings, trends, and non-diagnostic precautions.
7. **City Comparison**: Multi-city side-by-side comparison normalized under one compatible AQI standard with comparability warnings and Chart.js visualizations.
8. **Family Wellness**: Non-diagnostic environmental awareness tailored for General Public, Children & Schools, Older Adults, Sensitive Airways, and Outdoor Exercisers.
9. **Indoor Air Advisor**: Educational indoor source awareness and outdoor-linked ventilation guidance, explicitly disclosing that AeroPulse does not measure indoor air without a connected sensor.
10. **Settings**: Switch between **Local Demo Mode**, **Flask Backend (Demo)**, and **Flask Backend (Live Open-Meteo)**, switch AQI standards (`US EPA`, `India NAQI`, `EU CAQI`, `WHO Ratio`), toggle °C/°F, adjust alert thresholds, and export JSON/CSV.

---

## 2. Quick Start

### Option A: Run Full-Stack Flask Server (Recommended)
Serves both the REST API and the frontend from `http://127.0.0.1:5000`:

```bash
cd backend
pip install -r requirements.txt
python app.py
```
Then open `http://127.0.0.1:5000` in your browser.  
To enable Live Open-Meteo telemetry or Gemini AI Copilot, copy `.env.example` to `.env`, add `GEMINI_API_KEY`, and select **Flask Backend** in Settings.

### Option B: Frontend Only (Local Demo Mode)
```bash
cd frontend
python -m http.server 8080
```
Open `http://localhost:8080` (runs immediately using the built-in curated simulation dataset and client AQI calculation engine).

---

## 3. Running Backend Tests

```bash
python -m unittest backend/tests/test_api.py -v
```

---

## 4. Documentation & Google Cloud Readiness

- [API Contract](docs/API_CONTRACT.md)
- [Architecture Specification](docs/ARCHITECTURE.md)
- [Google Cloud Deployment Guide](docs/GCP_DEPLOYMENT.md)
- [Environment Template](.env.example) & [Cloud Run Dockerfile](Dockerfile)
