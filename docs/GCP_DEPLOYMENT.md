# Google Cloud Deployment & Readiness Guide

This document describes the architecture and step-by-step plan for deploying **AeroPulse** on Google Cloud.

> **Transparency Note:** Local development uses the modular Flask backend (`backend/app.py`), `data/cities.json`, optional Open-Meteo APIs, and optional Gemini API (`GEMINI_API_KEY`). Google Cloud services below are **deployment targets** prepared in configuration (`Dockerfile`, `.env.example`), not active pre-provisioned cloud connections.

---

## 1. Target Google Cloud Architecture

| Layer | Google Cloud Service | Role in AeroPulse |
|---|---|---|
| Backend & Static Hosting | **Cloud Run** | Serverless container hosting Flask + Gunicorn (`Dockerfile`) |
| Secrets Management | **Secret Manager** | Stores `GEMINI_API_KEY`, `OPENAQ_API_KEY`, `WEATHERAPI_KEY` |
| Historical Analytics | **BigQuery** | Long-term storage for hourly city/station observations and trend queries |
| Raw Snapshots & Exports | **Cloud Storage** | Archiving daily station telemetry snapshots and exported reports |
| AI Air Copilot | **Gemini API (`google-genai`) / Vertex AI** | Grounded natural-language environmental explanations (`gemini-4-hydrogen`) |

---

## 2. Cloud Run Deployment Steps

### Prerequisites
- Google Cloud CLI (`gcloud`) installed and authenticated
- Billing-enabled Google Cloud project

### Step 1: Set Project & Enable APIs
```bash
gcloud config set project YOUR_GCP_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com artifactregistry.googleapis.com
```

### Step 2: Store Secrets in Secret Manager
```bash
echo -n "YOUR_GEMINI_API_KEY" | gcloud secrets create GEMINI_API_KEY --data-file=-
```

### Step 3: Build & Deploy to Cloud Run
```bash
gcloud run deploy aeropulse \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars "ALLOW_LIVE_PROVIDERS=true,GEMINI_PROVIDER=google_ai_studio,GEMINI_MODEL=gemini-4-hydrogen,GEMINI_TIMEOUT_SECONDS=30,AI_MAX_HISTORY_TURNS=12" \
  --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest"
```

> **Optional Vertex AI Provider Target:** When running inside Google Cloud with IAM ADC credentials instead of a Google AI Studio key, omit `GEMINI_API_KEY` and set `GEMINI_PROVIDER=vertex_ai`, `GCP_PROJECT_ID=YOUR_PROJECT`, and `GCP_LOCATION=us-central1` (never mix `GEMINI_API_KEY` and Vertex AI credentials).

---

## 3. Recommended BigQuery Schema (Future Historical Store)

Table: `aeropulse_telemetry.station_observations`

| Column | Type | Description |
|---|---|---|
| `observed_at` | `TIMESTAMP` | UTC timestamp of observation |
| `city_id` | `STRING` | Normalized city identifier (e.g., `pune`, `new-york`) |
| `station_id` | `STRING` | Monitoring station ID (`PNQ-STA-01`) |
| `data_source` | `STRING` | Upstream provider (`open-meteo`, `openaq`, `cpcb`) |
| `pm25_ugm3` | `FLOAT64` | Fine particulate matter (`NULL` when unavailable) |
| `pm10_ugm3` | `FLOAT64` | Coarse particulate matter (`NULL` when unavailable) |
| `no2_ppb` | `FLOAT64` | Nitrogen dioxide |
| `so2_ppb` | `FLOAT64` | Sulfur dioxide |
| `co_ppm` | `FLOAT64` | Carbon monoxide |
| `o3_ppb` | `FLOAT64` | Ground-level ozone |
| `epa_aqi` | `INT64` | Computed US EPA AQI |
| `naqi` | `INT64` | Computed India CPCB NAQI |
