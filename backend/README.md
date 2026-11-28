# AeroPulse Python Flask Backend

This backend provides a RESTful interface for the AeroPulse Urban Air Quality Assistant.

## Prerequisites
- Python 3.9+
- pip

## Installation

```bash
# 1. Create a virtual environment
python -m venv .venv

# 2. Activate virtual environment
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

## Running the API

```bash
python app.py
```

The server binds to `http://127.0.0.1:5000`.

## Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health status ping |
| `GET` | `/api/cities` | List supported urban basins |
| `GET` | `/api/aqi/current?city=new-york` | Current AQI and pollutant breakdown |
| `GET` | `/api/aqi/stations?city=new-york` | Monitoring stations and geo-coordinates |
| `GET` | `/api/aqi/history?city=new-york` | Historical time-series metrics |
| `POST` | `/api/assistant/chat` | Environmental health conversational inquiry |
