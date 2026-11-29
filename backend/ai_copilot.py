"""
AeroPulse AI Air Copilot Integration.
Uses Google Gemini via the official `google-genai` Python SDK (Interactions API)
supporting isolated Google AI Studio (`GEMINI_API_KEY`) or Vertex AI
(`GCP_PROJECT_ID` + `GCP_LOCATION`) provider configurations.
When no Gemini provider is configured, runs a clearly labelled DEMO AI MODE assistant;
when Gemini is configured and fails, returns structured error metadata without
masking failures behind unrelated static AQI reports.
"""

import json
import logging
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, Any, List, Optional, Tuple
import httpx

from config import Config
from providers import get_city_telemetry, load_demo_cities
from forecast_engine import get_history_and_forecast

logger = logging.getLogger(__name__)


SYSTEM_INSTRUCTION = """You are AeroPulse AI, an intelligent, friendly, accurate, and naturally conversational AI assistant with specialized urban air-quality and environmental intelligence.

Capabilities:
- General knowledge across science, technology, everyday topics, and explanations.
- Programming explanations, debugging help, and technical assistance.
- Environmental intelligence: AQI explanations, criteria pollutants, city comparisons, historical trend analysis, forecast interpretation, and everyday precautions.

Communication Rules:
1. Understand the user's actual question and answer directly in clear, natural language.
2. Do NOT force greetings, general questions, or coding help into air-quality summaries.
3. Adapt explanations to the user's level, simplify when asked, and use helpful examples.
4. Maintain conversation continuity across multi-turn follow-ups (resolve pronouns like "it", "that", or "What about Mumbai?" using prior turns).
5. Ask one brief, polite clarification question when a request is genuinely ambiguous.

Environmental Telemetry Integrity (when environmental Context JSON is supplied):
- Ground EVERY quantitative AQI, pollutant, weather, alert, forecast, and timestamp claim strictly in the provided JSON context. Never fabricate measurements.
- Distinguish missing/null ("Unavailable") values from 0. Never report null/unavailable readings as 0.
- Clearly state whether cited values come from DEMO SIMULATION DATA, LIVE DATA, or UNAVAILABLE DATA, and separate observed historical readings from forecast projections.
- Provide general environmental awareness only; never diagnose medical conditions or claim to replace professional medical care."""


MAX_HISTORY_CHARS_PER_TURN = 4000


class MalformedProviderResponseError(RuntimeError):
    """Raised when the upstream AI provider returns an invalid or empty structure."""


class ProviderConfigError(RuntimeError):
    """Raised when Gemini provider or model configuration is incomplete or conflicting."""

    def __init__(self, message: str, error_code: str = "provider_config_error") -> None:
        super().__init__(message)
        self.error_code = error_code


_GREETING_RE = re.compile(
    r"^\s*(?:(?:hi+|hello+|hey+|heya|yo|good\s+(?:morning|afternoon|evening|night)|howdy|greetings)"
    r"(?:\s+there)?(?:\s*[,!.]\s*|\s+)?)?"
    r"(?:how\s+are\s+you(?:\s+doing)?|how'?s\s+it\s+going|how\s+is\s+it\s+going|what'?s\s+up|sup|"
    r"thank\s*you|thanks(?:\s+a\s+lot)?|ty|bye|goodbye|see\s+you|who\s+are\s+you|what\s+can\s+you\s+do|"
    r"introduce\s+yourself|hi+|hello+|hey+|heya|yo|good\s+(?:morning|afternoon|evening|night)|howdy|greetings)"
    r"\s*[!?.]*\s*$",
    re.IGNORECASE,
)

_CLARIFY_ONLY_RE = re.compile(
    r"^\s*(?:\?+|!+|\.+|hmm+|uh+|idk|ok(?:ay)?|yes|no|help|more|details|tell\s+me|what|why|how)\s*[!?.]*\s*$",
    re.IGNORECASE,
)

_ENV_KEYWORDS = (
    "aqi", "air quality", "air-quality", "pollution", "pollutant", "pm2.5", "pm25", "pm 2.5",
    "pm10", "pm 10", "no2", "o3", "ozone", "so2", "co ", "carbon monoxide", "smog", "haze",
    "smoke", "dust", "particulate", "forecast", "trend", "precaution", "mask", "n95", "ffp2",
    "outdoor", "exercise", "run outside", "jog", "asthma", "allergy", "allergies", "respiratory",
    "ventilat", "window", "hepa", "purifier", "wind", "humidity", "weather", "dispersion",
    "station", "sensor", "compare", "who guideline", "cpcb", "naqi", "epa", "eu index",
    "air reading", "current reading", "today's reading", "breathe", "visibility", "emission",
)

_PROGRAMMING_KEYWORDS = (
    "python", "javascript", "js ", "typescript", "html", "css", "sql", "flask", "react",
    "api", "bug", "debug", "traceback", "exception", "syntaxerror", "typeerror", "function",
    "algorithm", "git ", "docker", "code", "programming", "loop", "regex", "json", "http",
)

_FOLLOWUP_SIMPLIFY_RE = re.compile(
    r"\b(?:simpler|more\s+simply|simplify|eli5|plain\s+english|shorter|briefly|in\s+short|tldr|tl;dr)\b",
    re.IGNORECASE,
)

_FOLLOWUP_CUE_RE = re.compile(
    r"^(?:what\s+about|how\s+about|and\s+(?:what\s+about\s+)?|why(?:\s+is|\s+are|\s+does|\s+do)?\b|"
    r"what\s+does\s+\d+\s+mean|explain\s+that|can\s+you\s+explain|simpler|more\s+simply|"
    r"tell\s+me\s+more|elaborate|go\s+on|and\s+tomorrow|what\s+else)\b",
    re.IGNORECASE,
)


def resolve_city_id(raw_city: str, cities: Dict[str, Any]) -> Optional[str]:
    """Resolve either city ID ('pune') or case-insensitive display name ('Pune')."""
    candidate = (raw_city or "").strip().lower()
    if not candidate:
        return "new-york" if "new-york" in cities else next(iter(cities))
    if candidate in cities:
        return candidate
    for cid, cobj in cities.items():
        if cobj["name"].strip().lower() == candidate:
            return cid
    return None


def resolve_gemini_provider() -> Dict[str, Any]:
    """
    Detect and validate active Gemini provider without ever mixing AI Studio
    API-key authentication and Vertex AI project/location configuration.
    """
    explicit = (Config.GEMINI_PROVIDER or "auto").strip().lower()
    has_key = bool(Config.GEMINI_API_KEY)
    has_vertex_fields = bool(Config.GCP_PROJECT_ID and Config.GCP_LOCATION)

    if explicit in ("none", "demo", "off"):
        return {"provider": "demo", "configured": False, "error": None}

    if explicit == "google_ai_studio":
        if Config.GOOGLE_GENAI_USE_VERTEXAI:
            return {
                "provider": "google_ai_studio",
                "configured": True,
                "error": ProviderConfigError(
                    "Conflicting provider configuration: GEMINI_PROVIDER=google_ai_studio cannot be combined with GOOGLE_GENAI_USE_VERTEXAI=true."
                ),
            }
        if not has_key:
            return {"provider": "demo", "configured": False, "error": None}
        return {"provider": "google_ai_studio", "configured": True, "error": None}

    if explicit == "vertex_ai":
        if has_key:
            return {
                "provider": "vertex_ai",
                "configured": True,
                "error": ProviderConfigError(
                    "Conflicting credentials: Do not mix GEMINI_API_KEY with GEMINI_PROVIDER=vertex_ai. Use GCP_PROJECT_ID, GCP_LOCATION, and Application Default Credentials."
                ),
            }
        if not has_vertex_fields:
            return {
                "provider": "vertex_ai",
                "configured": True,
                "error": ProviderConfigError(
                    "Incomplete Vertex AI configuration: GCP_PROJECT_ID and GCP_LOCATION are both required when GEMINI_PROVIDER=vertex_ai."
                ),
            }
        return {
            "provider": "vertex_ai",
            "configured": True,
            "project": Config.GCP_PROJECT_ID,
            "location": Config.GCP_LOCATION,
            "error": None,
        }

    if explicit != "auto":
        return {
            "provider": explicit,
            "configured": True,
            "error": ProviderConfigError(
                f"Unsupported GEMINI_PROVIDER '{explicit}'. Use 'google_ai_studio', 'vertex_ai', or 'auto'."
            ),
        }

    # Auto mode: pick strictly one clean provider if configured
    if has_key:
        return {"provider": "google_ai_studio", "configured": True, "error": None}
    if Config.GOOGLE_GENAI_USE_VERTEXAI or has_vertex_fields:
        if not has_vertex_fields:
            return {
                "provider": "vertex_ai",
                "configured": True,
                "error": ProviderConfigError(
                    "Vertex AI mode requested without both GCP_PROJECT_ID and GCP_LOCATION configured."
                ),
            }
        return {
            "provider": "vertex_ai",
            "configured": True,
            "project": Config.GCP_PROJECT_ID,
            "location": Config.GCP_LOCATION,
            "error": None,
        }
    return {"provider": "demo", "configured": False, "error": None}


def validate_and_sanitize_history(raw_history: Any, max_turns: Optional[int] = None) -> Tuple[List[Dict[str, str]], Optional[str]]:
    """
    Strictly validate and bound client-provided conversation history.
    Returns (cleaned_history, error_message_if_malformed).
    """
    if raw_history is None:
        return [], None
    if not isinstance(raw_history, list):
        return [], "Conversation history must be a JSON array of {role, content} objects."

    limit = max_turns if max_turns is not None else max(2, Config.AI_MAX_HISTORY_TURNS)
    cleaned: List[Dict[str, str]] = []
    for idx, item in enumerate(raw_history):
        if not isinstance(item, dict):
            return [], f"Malformed history entry at index {idx}: expected an object with 'role' and 'content'."
        role_raw = item.get("role")
        content_raw = item.get("content")
        if not isinstance(role_raw, str) or not isinstance(content_raw, str):
            return [], f"Malformed history entry at index {idx}: 'role' and 'content' must be strings."
        role_norm = role_raw.strip().lower()
        if role_norm in ("user", "human"):
            role = "user"
        elif role_norm in ("assistant", "model", "copilot"):
            role = "assistant"
        else:
            return [], f"Invalid role '{role_raw}' in history entry at index {idx}."
        content = content_raw.strip()
        if not content:
            continue
        if len(content) > MAX_HISTORY_CHARS_PER_TURN:
            content = content[:MAX_HISTORY_CHARS_PER_TURN] + "…"
        cleaned.append({"role": role, "content": content})

    return cleaned[-limit:], None


def sanitize_history(raw_history: Any, max_turns: Optional[int] = None) -> List[Dict[str, str]]:
    """Convenience wrapper returning bounded valid history (empty list on None/malformed)."""
    cleaned, err = validate_and_sanitize_history(raw_history, max_turns=max_turns)
    return [] if err else cleaned


def _find_mentioned_cities(text: str, cities: Dict[str, Any], exclude_city_id: Optional[str] = None) -> List[str]:
    lowered = text.lower()
    found: List[str] = []
    for cid, cobj in cities.items():
        if exclude_city_id and cid == exclude_city_id:
            continue
        cname = cobj["name"].lower()
        if re.search(rf"\b{re.escape(cname)}\b", lowered) or re.search(rf"\b{re.escape(cid)}\b", lowered):
            found.append(cid)
    return found


def _text_has_env_signal(text: str, cities: Dict[str, Any]) -> bool:
    lowered = text.lower()
    if any(kw in lowered for kw in _ENV_KEYWORDS):
        return True
    return bool(_find_mentioned_cities(lowered, cities))


def classify_intent(prompt: str, history: List[Dict[str, str]], cities: Dict[str, Any]) -> Dict[str, Any]:
    """Classify prompt intent into one of the 10 supported conversational categories."""
    p_clean = prompt.strip()
    p_lower = p_clean.lower()

    mentioned_in_prompt = _find_mentioned_cities(p_lower, cities)
    has_env_in_prompt = _text_has_env_signal(p_lower, cities)
    has_followup_cue = bool(_FOLLOWUP_CUE_RE.search(p_clean) or _FOLLOWUP_SIMPLIFY_RE.search(p_clean))
    recent_env_history = any(_text_has_env_signal(turn["content"], cities) for turn in history[-4:])

    history_cities: List[str] = []
    if has_followup_cue or mentioned_in_prompt:
        for turn in reversed(history[-4:]):
            for cid in _find_mentioned_cities(turn["content"], cities):
                if cid not in history_cities:
                    history_cities.append(cid)

    if _GREETING_RE.match(p_clean) and not has_env_in_prompt:
        return {
            "intent": "greeting",
            "is_followup": False,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    if _CLARIFY_ONLY_RE.match(p_clean) and not history:
        return {
            "intent": "clarification",
            "is_followup": False,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    if has_env_in_prompt or (has_followup_cue and recent_env_history):
        combined_cities = list(dict.fromkeys(mentioned_in_prompt + history_cities))
        if (any(w in p_lower for w in ("compare", " vs ", "difference", "between")) and len(combined_cities) >= 1):
            intent_label = "city_comparison"
        elif any(w in p_lower for w in ("forecast", "tomorrow", "next 24", "prediction", "outlook")):
            intent_label = "forecast"
        elif any(w in p_lower for w in ("history", "historical", "past ", "last week", "trend")):
            intent_label = "historical_analysis"
        elif history and (has_followup_cue or (mentioned_in_prompt and not any(k in p_lower for k in _ENV_KEYWORDS))):
            intent_label = "followup"
        else:
            intent_label = "environmental"

        return {
            "intent": intent_label,
            "is_followup": bool(history) and (has_followup_cue or bool(mentioned_in_prompt)),
            "mentioned_city_ids": mentioned_in_prompt,
            "history_city_ids": combined_cities,
            "include_env_context": True,
        }

    if len(p_clean) <= 2 or (len(p_clean.split()) == 1 and len(p_clean) < 4 and not history):
        return {
            "intent": "clarification",
            "is_followup": False,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    if history and has_followup_cue:
        return {
            "intent": "followup",
            "is_followup": True,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    if any(kw in p_lower for kw in _PROGRAMMING_KEYWORDS):
        return {
            "intent": "programming_help",
            "is_followup": False,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    if any(w in p_lower for w in ("explain", "what is", "what are", "how does", "define", "why does", "help me understand")):
        return {
            "intent": "general_knowledge",
            "is_followup": False,
            "mentioned_city_ids": [],
            "history_city_ids": [],
            "include_env_context": False,
        }

    return {
        "intent": "conversational",
        "is_followup": False,
        "mentioned_city_ids": [],
        "history_city_ids": [],
        "include_env_context": False,
    }


def _summarize_telemetry(d: Dict[str, Any], series: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "city": d["name"],
        "country": d["country"],
        "data_mode": d["data_mode"],
        "data_source": d["data_source"],
        "timestamp": d["lastUpdatedLabel"],
        "standard": d["standard"],
        "aqi": d["aqi"],
        "category": d["status"],
        "dominant_pollutant": d["primaryPollutant"],
        "weather": d["weather"],
        "pollutants": {
            k: {
                "symbol": v["symbol"],
                "value": v["value"],
                "unit": v["unit"],
                "limit": v["limit"],
                "trendDelta": v["trendDelta"],
            }
            for k, v in d["pollutants"].items()
        },
        "stations": [
            {
                "name": s["name"],
                "status": s["status"],
                "aqi": s.get("aqi"),
                "pm25": s.get("pm25"),
                "lastUpdated": s.get("lastUpdated"),
            }
            for s in d.get("stations", [])
        ],
        "alerts": [{"title": a["title"], "message": a["message"]} for a in d.get("alerts", [])],
    }
    if series:
        hist = series.get("historical") or {}
        fc = series.get("forecast") or {}
        hist_aqi = [v for v in (hist.get("aqi") or []) if v is not None]
        fc_aqi = [v for v in (fc.get("aqi") or []) if v is not None]
        summary["history_and_forecast_24h"] = {
            "historical_data_mode": hist.get("data_mode"),
            "historical_mean_aqi": round(sum(hist_aqi) / len(hist_aqi)) if hist_aqi else None,
            "forecast_data_mode": fc.get("data_mode"),
            "forecast_peak_aqi": max(fc_aqi) if fc_aqi else None,
            "forecast_points": list(zip(fc.get("labels") or [], fc.get("aqi") or []))[:6],
        }
    return summary


def _build_grounding_context(
    city_id: str,
    standard: str,
    source_mode: str,
    focus_city_ids: List[str],
) -> Dict[str, Any]:
    cities = load_demo_cities()
    if city_id not in cities:
        raise KeyError(f"Unknown city '{city_id}'")

    extra_ids: List[str] = []
    for cid in focus_city_ids:
        if cid != city_id and cid in cities and cid not in extra_ids:
            extra_ids.append(cid)
            if len(extra_ids) >= 2:
                break

    def _fetch_extra(cid: str) -> Optional[Dict[str, Any]]:
        try:
            with ThreadPoolExecutor(max_workers=2) as sub_pool:
                t_fut = sub_pool.submit(get_city_telemetry, cid, standard=standard, source_mode=source_mode)
                s_fut = sub_pool.submit(get_history_and_forecast, cid, timeframe="24h", standard=standard, source_mode=source_mode)
                return _summarize_telemetry(t_fut.result(), s_fut.result())
        except Exception:
            return None

    max_workers = 2 + len(extra_ids)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        active_data_fut = pool.submit(get_city_telemetry, city_id, standard=standard, source_mode=source_mode)
        active_series_fut = pool.submit(get_history_and_forecast, city_id, timeframe="24h", standard=standard, source_mode=source_mode)
        extra_futs = [pool.submit(_fetch_extra, cid) for cid in extra_ids]

        active_data = active_data_fut.result()
        active_series = active_series_fut.result()
        extra_cities = [item for fut in extra_futs if (item := fut.result()) is not None]

    return {
        "active_city": _summarize_telemetry(active_data, active_series),
        "referenced_cities": extra_cities,
    }


def _extract_interaction_text(interaction: Any) -> str:
    if interaction is None or isinstance(interaction, (str, int, float, bool, list, dict)):
        raise MalformedProviderResponseError("Gemini returned a malformed interaction payload.")

    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct.strip()

    texts: List[str] = []
    for attr in ("outputs", "steps"):
        items = getattr(interaction, attr, None)
        if items is not None and not isinstance(items, list):
            raise MalformedProviderResponseError("Gemini interaction steps/outputs had an unexpected type.")
        if not isinstance(items, list):
            continue
        for item in items:
            if getattr(item, "type", None) in ("text", None) and isinstance(getattr(item, "text", None), str):
                texts.append(item.text)
            content = getattr(item, "content", None)
            if isinstance(content, list):
                for part in content:
                    if isinstance(getattr(part, "text", None), str):
                        texts.append(part.text)
    result = "\n".join(t.strip() for t in texts if t and t.strip()).strip()
    if not result:
        raise MalformedProviderResponseError("Gemini returned an empty or unreadable response.")
    return result


_RUNTIME_LOCK = threading.Lock()
_GEMINI_RUNTIME_STATE: Dict[str, Any] = {
    "status": "unverified",  # unverified | live | rate_limited | service_unavailable | auth_error | timeout | error
    "verified": False,
    "last_error": None,
    "retry_after": None,
    "quota_exhausted": False,
}


def _set_gemini_runtime_state(
    status: str,
    verified: bool,
    last_error: Optional[str] = None,
    retry_after: Optional[str] = None,
    quota_exhausted: bool = False,
) -> None:
    with _RUNTIME_LOCK:
        _GEMINI_RUNTIME_STATE["status"] = status
        _GEMINI_RUNTIME_STATE["verified"] = verified
        _GEMINI_RUNTIME_STATE["last_error"] = last_error
        _GEMINI_RUNTIME_STATE["retry_after"] = retry_after
        _GEMINI_RUNTIME_STATE["quota_exhausted"] = quota_exhausted


def get_gemini_runtime_status() -> Dict[str, Any]:
    """Return honest Gemini runtime availability without claiming live status from key presence alone."""
    p_info = resolve_gemini_provider()
    if not p_info["configured"]:
        return {
            "gemini_configured": False,
            "gemini_verified": False,
            "gemini_status": "demo",
            "gemini_provider": p_info["provider"],
            "gemini_model": None,
            "gemini_last_error": None,
            "gemini_retry_after": None,
            "gemini_quota_exhausted": False,
        }
    if p_info.get("error") is not None:
        return {
            "gemini_configured": False,
            "gemini_verified": False,
            "gemini_status": "provider_config_error",
            "gemini_provider": p_info["provider"],
            "gemini_model": None,
            "gemini_last_error": str(p_info["error"]),
            "gemini_retry_after": None,
            "gemini_quota_exhausted": False,
        }
    with _RUNTIME_LOCK:
        state = dict(_GEMINI_RUNTIME_STATE)
    return {
        "gemini_configured": True,
        "gemini_verified": bool(state["verified"]),
        "gemini_status": state["status"],
        "gemini_provider": p_info["provider"],
        "gemini_model": Config.GEMINI_MODEL or None,
        "gemini_last_error": state["last_error"],
        "gemini_retry_after": state["retry_after"],
        "gemini_quota_exhausted": bool(state["quota_exhausted"]),
    }


def _extract_retry_after_seconds(exc: Exception) -> Optional[float]:
    """Extract numeric Retry-After seconds from HTTP response headers or exception text."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        raw_hdr = headers.get("retry-after") or headers.get("Retry-After")
        if raw_hdr:
            val_str = str(raw_hdr).strip()
            try:
                return max(0.5, float(val_str))
            except ValueError:
                try:
                    dt = parsedate_to_datetime(val_str)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    delta = (dt - datetime.now(timezone.utc)).total_seconds()
                    if delta > 0:
                        return max(0.5, delta)
                except Exception:
                    pass
    msg = str(exc)
    m = re.search(r"retry\s+(?:in|after)\s+([0-9]+(?:\.[0-9]+)?)\s*s", msg, re.IGNORECASE)
    if m:
        try:
            return max(0.5, float(m.group(1)))
        except ValueError:
            pass
    return None


def _extract_retry_after(msg: str) -> Optional[str]:
    m = re.search(r"retry\s+in\s+([0-9hms.\s]+)", msg, re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1).strip().rstrip(".")
    # Format e.g. '9h1m22.61988284s' -> '9h 1m' or '45s'
    hm = re.search(r"(\d+)h(\d+)m", raw)
    if hm:
        return f"{hm.group(1)}h {hm.group(2)}m"
    ms = re.search(r"(\d+)m(\d+)", raw)
    if ms:
        return f"{ms.group(1)}m {ms.group(2)}s"
    sec = re.search(r"(\d+(?:\.\d+)?)s", raw)
    if sec:
        return f"{max(1, round(float(sec.group(1))))}s"
    return raw[:24]


def _extract_error_status_code(exc: Exception) -> Optional[int]:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and not isinstance(val, bool) and 100 <= val <= 599:
            return val
    resp = getattr(exc, "response", None)
    resp_code = getattr(resp, "status_code", None)
    if isinstance(resp_code, int) and not isinstance(resp_code, bool) and 100 <= resp_code <= 599:
        return resp_code
    return None


def _classify_gemini_error(exc: Exception) -> Tuple[int, str, str, bool]:
    """Return safe (http_status, error_code, user_message, retryable) without leaking secrets."""
    details = _classify_gemini_error_details(exc)
    return (details["http_status"], details["error_code"], details["message"], details["retryable"])


def _classify_gemini_error_details(exc: Exception) -> Dict[str, Any]:
    """Return structured safe error metadata without exposing credentials."""
    if isinstance(exc, ProviderConfigError):
        return {
            "http_status": 503,
            "error_code": exc.error_code,
            "message": str(exc),
            "retryable": False,
            "runtime_status": "error",
            "retry_after": None,
            "quota_exhausted": False,
        }
    if isinstance(exc, MalformedProviderResponseError):
        return {
            "http_status": 502,
            "error_code": "malformed_response",
            "message": "The AI provider returned an unexpected response format. Please retry.",
            "retryable": True,
            "runtime_status": "error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    msg = str(exc)
    msg_lower = msg.lower()
    err_type_lower = type(exc).__name__.lower()
    status_code = _extract_error_status_code(exc)

    if (
        isinstance(exc, (httpx.TimeoutException, TimeoutError))
        or status_code == 504
        or "timeout" in err_type_lower
        or "timeout" in msg_lower
        or "timed out" in msg_lower
        or "deadline_exceeded" in msg_lower
        or "deadline exceeded" in msg_lower
    ):
        return {
            "http_status": 504,
            "error_code": "timeout",
            "message": "The AI request timed out while waiting for Gemini. Please try again in a moment.",
            "retryable": True,
            "runtime_status": "timeout",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if status_code == 429 or "429" in msg_lower or "rate limit" in msg_lower or "resource_exhausted" in msg_lower or "quota" in msg_lower:
        retry_after = _extract_retry_after(msg)
        if not retry_after:
            ra_secs = _extract_retry_after_seconds(exc)
            if ra_secs is not None:
                retry_after = f"{max(1, round(ra_secs))}s"
        is_daily_quota = any(
            tok in msg_lower
            for tok in ("free_tier", "free tier", "per day", "exceeded your current quota", "billing")
        )
        if is_daily_quota:
            retry_note = f" Retry in {retry_after}." if retry_after else ""
            user_msg = (
                f"Gemini API free-tier quota exceeded for '{Config.GEMINI_MODEL or 'configured model'}' "
                f"(HTTP 429 RESOURCE_EXHAUSTED).{retry_note} Check your Google AI Studio plan or billing details."
            )
        else:
            retry_note = f" Please wait {retry_after} and retry." if retry_after else " Please wait a few seconds and retry your message."
            user_msg = f"Gemini rate limit or quota reached (HTTP 429).{retry_note}"
        return {
            "http_status": 429,
            "error_code": "rate_limit",
            "message": user_msg,
            "retryable": True,
            "runtime_status": "rate_limited",
            "retry_after": retry_after,
            "quota_exhausted": is_daily_quota,
        }

    if status_code == 401 or "api_key_invalid" in msg_lower or "api key not valid" in msg_lower or "unauthorized" in msg_lower or "unauthenticated" in msg_lower:
        return {
            "http_status": 502,
            "error_code": "auth_error",
            "message": "Gemini API authentication failed (HTTP 401). Please check GEMINI_API_KEY in the backend environment configuration.",
            "retryable": False,
            "runtime_status": "auth_error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if status_code == 403 or "permission_denied" in msg_lower or "forbidden" in msg_lower or "permission denied" in msg_lower:
        return {
            "http_status": 502,
            "error_code": "permission_denied",
            "message": "Gemini API access denied (HTTP 403). Verify API key permissions, billing, or regional availability.",
            "retryable": False,
            "runtime_status": "auth_error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if "api_key" in msg_lower or "api key" in msg_lower:
        return {
            "http_status": 502,
            "error_code": "auth_error",
            "message": "Gemini API authentication failed (HTTP 401/403). Please check credentials in the backend environment configuration.",
            "retryable": False,
            "runtime_status": "auth_error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if _is_transient_503_unavailable(exc):
        ra_secs = _extract_retry_after_seconds(exc)
        retry_after = f"{max(1, round(ra_secs))}s" if ra_secs is not None else _extract_retry_after(msg)
        return {
            "http_status": 503,
            "error_code": "service_unavailable",
            "message": f"Gemini service is temporarily unavailable or experiencing high demand (HTTP 503) for '{Config.GEMINI_MODEL or 'configured model'}'. Please retry shortly.",
            "retryable": True,
            "runtime_status": "service_unavailable",
            "retry_after": retry_after,
            "quota_exhausted": False,
        }

    if status_code == 500 or "internal server error" in msg_lower:
        return {
            "http_status": 502,
            "error_code": "upstream_server_error",
            "message": "Gemini encountered an upstream internal server error (HTTP 500). Please retry shortly.",
            "retryable": True,
            "runtime_status": "error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if (
        status_code == 404
        or ("model" in msg_lower and any(tok in msg_lower for tok in ("not found", "unsupported", "not supported", "unavailable", "does not exist")))
    ):
        return {
            "http_status": 502,
            "error_code": "model_unavailable",
            "message": f"Configured model '{Config.GEMINI_MODEL or '(unset)'}' is unavailable or unsupported for the active Gemini provider. Update GEMINI_MODEL to a supported model.",
            "retryable": False,
            "runtime_status": "error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    if status_code == 400 or "invalid argument" in msg_lower:
        return {
            "http_status": 502,
            "error_code": "bad_upstream_request",
            "message": "Gemini rejected the request parameters or model configuration. Check GEMINI_MODEL on the backend.",
            "retryable": False,
            "runtime_status": "error",
            "retry_after": None,
            "quota_exhausted": False,
        }

    return {
        "http_status": 502,
        "error_code": "upstream_error",
        "message": "Gemini service is temporarily unavailable right now. Please try again shortly.",
        "retryable": True,
        "runtime_status": "error",
        "retry_after": None,
        "quota_exhausted": False,
    }


_GENAI_CLIENT_CACHE_LOCK = threading.Lock()
_GENAI_CLIENT_CACHE: Dict[Tuple[str, str, str, str], Any] = {}


def _create_genai_client(provider_info: Dict[str, Any]):
    from google import genai  # type: ignore

    if provider_info["provider"] == "google_ai_studio":
        return genai.Client(api_key=Config.GEMINI_API_KEY)
    if provider_info["provider"] == "vertex_ai":
        return genai.Client(
            vertexai=True,
            project=provider_info["project"],
            location=provider_info["location"],
        )
    raise ProviderConfigError("No active Gemini provider configured.")


def _get_or_create_genai_client(provider_info: Dict[str, Any]) -> Tuple[Any, bool]:
    """Return (client, is_cached). Reuses real SDK clients safely; bypasses cache when mocked."""
    try:
        from google import genai  # type: ignore
        sdk_unmocked = isinstance(genai.Client, type) and genai.Client.__module__.startswith("google.genai")
    except Exception:
        sdk_unmocked = False

    if not sdk_unmocked:
        return _create_genai_client(provider_info), False

    cache_key = (
        str(provider_info.get("provider") or ""),
        str(Config.GEMINI_API_KEY or "") if provider_info.get("provider") == "google_ai_studio" else "",
        str(provider_info.get("project") or ""),
        str(provider_info.get("location") or ""),
    )
    with _GENAI_CLIENT_CACHE_LOCK:
        cached = _GENAI_CLIENT_CACHE.get(cache_key)
        if cached is not None:
            return cached, True

    client = _create_genai_client(provider_info)
    if type(client).__module__.startswith("google.genai"):
        with _GENAI_CLIENT_CACHE_LOCK:
            existing = _GENAI_CLIENT_CACHE.get(cache_key)
            if existing is not None:
                try:
                    client.close()
                except Exception:
                    pass
                return existing, True
            _GENAI_CLIENT_CACHE[cache_key] = client
        return client, True
    return client, False


def _is_transient_503_unavailable(exc: Exception) -> bool:
    """Return True when the upstream specifically reports HTTP 503 / Service Unavailable / High Demand."""
    status_code = _extract_error_status_code(exc)
    msg_lower = str(exc).lower()
    return (
        status_code == 503
        or "error code: 503" in msg_lower
        or "service_unavailable" in msg_lower
        or "unavailable" in str(getattr(exc, "status", "") or "").lower()
        or "high demand" in msg_lower
    )


_VERIFIED_MODELS_LOCK = threading.Lock()
_VERIFIED_GENERATE_MODELS: Dict[Tuple[str, str], bool] = {}


def clear_verified_model_cache() -> None:
    """Reset cached model verification entries (used in unit tests)."""
    with _VERIFIED_MODELS_LOCK:
        _VERIFIED_GENERATE_MODELS.clear()


def _verify_model_supports_generate_content(
    client: Any,
    model_name: str,
    provider_info: Dict[str, Any],
) -> None:
    """
    Verify via Google's models.get API that the configured model exists and supports generateContent.
    Cached per (provider, model) after first successful check.
    """
    cache_key = (provider_info["provider"], model_name)
    with _VERIFIED_MODELS_LOCK:
        if _VERIFIED_GENERATE_MODELS.get(cache_key):
            return

    models_api = getattr(client, "models", None)
    get_fn = getattr(models_api, "get", None)
    if not callable(get_fn):
        return

    model_info = get_fn(model=model_name)
    actions = getattr(model_info, "supported_actions", None)
    if isinstance(actions, (list, tuple, set)):
        normalized = {str(a) for a in actions}
        if "generateContent" not in normalized:
            raise ProviderConfigError(
                f"Configured model '{model_name}' does not support generateContent (supported actions: {', '.join(sorted(normalized)) or 'none'}).",
                error_code="model_unavailable",
            )

    with _VERIFIED_MODELS_LOCK:
        _VERIFIED_GENERATE_MODELS[cache_key] = True


def _build_generate_contents(
    prompt: str,
    history: List[Dict[str, str]],
    context_payload: Optional[Dict[str, Any]],
) -> List[Any]:
    from google.genai import types  # type: ignore

    contents: List[Any] = []
    for turn in history:
        role = "user" if turn["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=turn["content"])]))

    if context_payload is not None:
        final_text = (
            f"AeroPulse Environmental Context JSON (use strictly if answering an air-quality/weather/city question):\n"
            f"{json.dumps(context_payload, ensure_ascii=False)}\n\n"
            f"User Message: {prompt}"
        )
    else:
        final_text = prompt
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=final_text)]))
    return contents


def _extract_generate_content_text(resp: Any) -> str:
    text = getattr(resp, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    texts: List[str] = []
    candidates = getattr(resp, "candidates", None)
    if isinstance(candidates, list):
        for cand in candidates:
            content = getattr(cand, "content", None)
            parts = getattr(content, "parts", None)
            if isinstance(parts, list):
                for part in parts:
                    ptext = getattr(part, "text", None)
                    if isinstance(ptext, str) and ptext.strip():
                        texts.append(ptext.strip())
    joined = "\n".join(texts).strip()
    if not joined:
        raise MalformedProviderResponseError("Gemini returned an empty or unreadable response.")
    return joined


def _call_gemini_generate_content(
    client: Any,
    prompt: str,
    history: List[Dict[str, str]],
    context_payload: Optional[Dict[str, Any]],
    per_attempt_timeout: Optional[float] = None,
) -> str:
    """Invoke standard `models.generate_content` with system instructions, history, and timeout."""
    from google.genai import types  # type: ignore

    contents = _build_generate_contents(prompt, history, context_payload)
    cfg_kwargs: Dict[str, Any] = {
        "system_instruction": SYSTEM_INSTRUCTION,
        "temperature": 0.65,
        "max_output_tokens": 2048,
    }
    if per_attempt_timeout is not None and per_attempt_timeout > 0:
        cfg_kwargs["http_options"] = types.HttpOptions(
            timeout=int(per_attempt_timeout * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )

    resp = client.models.generate_content(
        model=Config.GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(**cfg_kwargs),
    )
    return _extract_generate_content_text(resp)


def _call_gemini(
    prompt: str,
    history: List[Dict[str, str]],
    context_payload: Optional[Dict[str, Any]],
    provider_info: Dict[str, Any],
) -> str:
    if not Config.GEMINI_MODEL:
        raise ProviderConfigError("GEMINI_MODEL is empty. Configure a supported model identifier.", error_code="model_unavailable")

    client, is_cached_client = _get_or_create_genai_client(provider_info)
    is_real_sdk_client = type(client).__module__.startswith("google.genai")
    per_attempt_timeout = min(20.0, max(5.0, Config.GEMINI_TIMEOUT_SECONDS))
    total_budget = max(per_attempt_timeout, Config.GEMINI_TIMEOUT_SECONDS, 40.0)
    deadline = time.monotonic() + total_budget
    max_retries = max(0, min(3, Config.GEMINI_MAX_RETRIES))

    try:
        last_exc: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            try:
                _verify_model_supports_generate_content(client, Config.GEMINI_MODEL, provider_info)
                remaining = max(1.0, deadline - time.monotonic())
                attempt_timeout = min(per_attempt_timeout, remaining) if is_real_sdk_client else None
                return _call_gemini_generate_content(
                    client,
                    prompt,
                    history,
                    context_payload,
                    per_attempt_timeout=attempt_timeout,
                )
            except Exception as exc:
                last_exc = exc
                status_code = _extract_error_status_code(exc)
                logger.warning(
                    "[AeroPulse Gemini] Request failed (model=%s, status=%s, err=%s, attempt=%d/%d)",
                    Config.GEMINI_MODEL,
                    status_code,
                    type(exc).__name__,
                    attempt + 1,
                    max_retries + 1,
                )
                if _is_transient_503_unavailable(exc) and attempt < max_retries:
                    ra_secs = _extract_retry_after_seconds(exc)
                    delay = min(8.0, ra_secs) if ra_secs is not None else min(8.0, (1.2 * (2 ** attempt)) + random.uniform(0.0, 0.3))
                    if time.monotonic() + delay >= deadline:
                        raise
                    time.sleep(delay)
                    continue
                raise
        assert last_exc is not None
        raise last_exc
    finally:
        if is_real_sdk_client and not is_cached_client and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass


def generate_copilot_reply(
    prompt: str,
    city_id: str = "new-york",
    standard: str = "epa",
    source_mode: str = "demo",
    history: Optional[List[Dict[str, str]]] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    cities = load_demo_cities()
    resolved_city = resolve_city_id(city_id, cities)
    if not resolved_city:
        raise KeyError(f"Unknown city '{city_id}'")
    city_id = resolved_city

    clean_history, hist_err = validate_and_sanitize_history(history)
    if hist_err:
        raise ValueError(hist_err)

    intent_info = classify_intent(prompt, clean_history, cities)
    provider_info = resolve_gemini_provider()

    context: Optional[Dict[str, Any]] = None
    if intent_info["include_env_context"]:
        focus_ids = intent_info["mentioned_city_ids"] or intent_info["history_city_ids"]
        context = _build_grounding_context(city_id, standard, source_mode, focus_ids)
        data_mode = context["active_city"]["data_mode"]
    else:
        data_mode = "live" if (source_mode == "live" and Config.ALLOW_LIVE_PROVIDERS) else ("unavailable" if source_mode == "live" else "demo")

    if provider_info["configured"]:
        if provider_info.get("error") is not None:
            details = _classify_gemini_error_details(provider_info["error"])
            _set_gemini_runtime_state(details["runtime_status"], False, details["message"], details["retry_after"], details["quota_exhausted"])
            return {
                "success": False,
                "error": details["message"],
                "error_code": details["error_code"],
                "status_code": details["http_status"],
                "retryable": details["retryable"],
                "retry_after": details["retry_after"],
                "quota_exhausted": details["quota_exhausted"],
                "gemini_status": details["runtime_status"],
                "city": city_id,
                "provider": provider_info["provider"],
                "model": Config.GEMINI_MODEL or None,
                "mode": "error",
                "intent": intent_info["intent"],
                "gemini_configured": True,
                "data_mode": data_mode,
                "session_id": session_id,
            }
        try:
            reply_text = _call_gemini(prompt, clean_history, context, provider_info)
            _set_gemini_runtime_state("live", True, None, None, False)
            return {
                "success": True,
                "reply": reply_text,
                "city": city_id,
                "provider": provider_info["provider"],
                "model": Config.GEMINI_MODEL,
                "mode": "gemini",
                "gemini_status": "live",
                "gemini_verified": True,
                "intent": intent_info["intent"],
                "gemini_configured": True,
                "data_mode": data_mode,
                "context_injected": context is not None,
                "session_id": session_id,
            }
        except Exception as exc:
            details = _classify_gemini_error_details(exc)
            _set_gemini_runtime_state(details["runtime_status"], False, details["message"], details["retry_after"], details["quota_exhausted"])
            return {
                "success": False,
                "error": details["message"],
                "error_code": details["error_code"],
                "status_code": details["http_status"],
                "retryable": details["retryable"],
                "retry_after": details["retry_after"],
                "quota_exhausted": details["quota_exhausted"],
                "gemini_status": details["runtime_status"],
                "city": city_id,
                "provider": provider_info["provider"],
                "model": Config.GEMINI_MODEL or None,
                "mode": "error",
                "intent": intent_info["intent"],
                "gemini_configured": True,
                "data_mode": data_mode,
                "session_id": session_id,
            }

    return _demo_ai_reply(
        prompt=prompt,
        history=clean_history,
        intent_info=intent_info,
        context=context,
        city_id=city_id,
        standard=standard,
        source_mode=source_mode,
        session_id=session_id,
    )


def _fmt_val(v: Any, unit: str) -> str:
    if v is None:
        return "Unavailable"
    return f"{v} {unit}"


def _format_city_snapshot_md(summary: Dict[str, Any]) -> str:
    mode_tag = (
        "DEMO SIMULATION DATA"
        if summary["data_mode"] == "demo"
        else ("LIVE DATA" if summary["data_mode"] == "live" else "UNAVAILABLE DATA")
    )
    if summary["data_mode"] == "unavailable":
        return (
            f"**Telemetry Unavailable ({mode_tag})**\n\n"
            f"Live air-quality telemetry for **{summary['city']}** could not be retrieved right now, "
            f"so I will not guess or invent AQI numbers.\n\n"
            f"- Switch to **Demo Simulation** in Settings or retry the live feed.\n"
            f"- Check local municipal monitoring bulletins before vigorous outdoor activity."
        )

    pm25 = summary["pollutants"]["pm25"]
    pm10 = summary["pollutants"]["pm10"]
    no2 = summary["pollutants"]["no2"]
    o3 = summary["pollutants"]["o3"]
    return (
        f"**{summary['city']} Air Quality ({mode_tag} • {summary['timestamp']})**\n\n"
        f"- **AQI ({summary['standard'].upper()}):** {summary['aqi']} ({summary['category']})\n"
        f"- **Primary Pollutant:** {summary['dominant_pollutant']}\n"
        f"- **PM2.5:** {_fmt_val(pm25['value'], pm25['unit'])} | **PM10:** {_fmt_val(pm10['value'], pm10['unit'])} | "
        f"**NO2:** {_fmt_val(no2['value'], no2['unit'])} | **O3:** {_fmt_val(o3['value'], o3['unit'])}"
    )


def _simplify_previous_reply(last_assistant_text: str, active: Optional[Dict[str, Any]]) -> str:
    plain = re.sub(r"[*_`#]+", "", last_assistant_text).strip()
    lines = [ln.strip("•- ") for ln in plain.splitlines() if ln.strip()]
    concise = " ".join(lines[:3])
    if active and active.get("aqi") is not None:
        aqi_val = active["aqi"]
        feel = (
            "clean and comfortable for normal outdoor plans"
            if aqi_val <= 50
            else "moderate—fine for most people, though very sensitive individuals should watch symptoms"
            if aqi_val <= 100
            else "elevated, so lighter outdoor exertion and indoor filtration help"
        )
        return (
            f"**In simpler terms:** Right now in **{active['city']}** ({active['data_mode'].upper()} data), "
            f"the air quality index is **{aqi_val} ({active['category']})**—meaning the air is {feel}, "
            f"mostly driven by **{active['dominant_pollutant']}**."
        )
    if concise:
        return f"**In simpler terms:** {concise[:280]}"
    return "Could you share which part you'd like me to simplify?"


def _demo_ai_reply(
    prompt: str,
    history: List[Dict[str, str]],
    intent_info: Dict[str, Any],
    context: Optional[Dict[str, Any]],
    city_id: str,
    standard: str,
    source_mode: str,
    session_id: Optional[str],
) -> Dict[str, Any]:
    cities = load_demo_cities()
    city_name = cities[city_id]["name"]
    intent = intent_info["intent"]
    p = prompt.lower().strip()

    def _resp(reply_text: str, data_mode: str = source_mode, notice: Optional[str] = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "success": True,
            "reply": reply_text,
            "city": city_id,
            "provider": "demo",
            "model": "AeroPulse-Demo-AI",
            "mode": "demo",
            "intent": intent,
            "gemini_configured": False,
            "data_mode": data_mode,
            "context_injected": context is not None,
            "session_id": session_id,
        }
        if notice:
            payload["notice"] = notice
        return payload

    if intent == "greeting":
        if any(w in p for w in ("thank", "thanks", "ty")):
            return _resp("You're welcome! Let me know whenever you'd like to check air quality, compare cities, or ask a question.")
        if any(w in p for w in ("bye", "goodbye", "see you")):
            return _resp("Take care! Reach out anytime you want an urban air-quality check or general help.")
        if "how are you" in p:
            return _resp(
                "I'm doing great—thanks for asking! I'm **AeroPulse AI** (currently running in **DEMO AI MODE** without a configured Gemini key).\n\n"
                f"You currently have **{city_name}** selected. How can I help today? Ask about air quality, city comparisons, pollutants, or general questions."
            )
        return _resp(
            "Hello! I'm **AeroPulse AI**, your conversational and urban air-quality assistant (currently running in **DEMO AI MODE**).\n\n"
            f"I can check **{city_name}**'s air quality, compare cities like Pune and Mumbai, or explain pollutants. Configure `GEMINI_API_KEY` on the backend for full Google Gemini intelligence."
        )

    if intent == "clarification":
        return _resp(
            f"I want to make sure I answer what you actually need! Could you clarify your question?\n\n"
            f"For example, you can ask:\n"
            f"- *\"Why is the AQI in {city_name} at its current level?\"*\n"
            f"- *\"Compare Pune and Mumbai\"*\n"
            f"- *\"What precautions should I take for outdoor exercise today?\"*"
        )

    if intent in ("general_knowledge", "programming_help", "conversational") or (intent == "followup" and context is None):
        if _FOLLOWUP_SIMPLIFY_RE.search(prompt) and history:
            prev_assistant = next((t["content"] for t in reversed(history) if t["role"] == "assistant"), "")
            return _resp(_simplify_previous_reply(prev_assistant, None))
        return _resp(
            f"**DEMO AI MODE Notice:** Full open-domain reasoning for *\"{prompt[:80]}\"* requires an active Google Gemini backend connection.\n\n"
            f"Currently no `GEMINI_API_KEY` (or Vertex AI config) is active in the backend environment, so AeroPulse is running its offline demonstration assistant. "
            f"Configure `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env` and restart Flask for full Gemini intelligence—or ask about city AQI, pollutants, forecasts, or comparisons anytime!"
        )

    # Environmental / follow-up intent with grounded context
    assert context is not None
    active = context["active_city"]
    referenced = context.get("referenced_cities") or []
    mode_tag = "DEMO SIMULATION DATA" if active["data_mode"] == "demo" else ("LIVE DATA" if active["data_mode"] == "live" else "UNAVAILABLE DATA")

    if _FOLLOWUP_SIMPLIFY_RE.search(prompt) and history:
        prev_assistant = next((t["content"] for t in reversed(history) if t["role"] == "assistant"), "")
        target_summary = referenced[0] if referenced else active
        return _resp(_simplify_previous_reply(prev_assistant, target_summary), data_mode=active["data_mode"])

    # Follow-up about why something is harmful (e.g., "Why is it harmful?" after PM2.5 turn)
    if ("harmful" in p or "health" in p or "affect" in p) and history:
        recent_text = " ".join(t["content"].lower() for t in history[-4:])
        if "pm2.5" in recent_text or "pm25" in recent_text:
            return _resp(
                f"**Why PM2.5 Is Harmful (Follow-up on PM2.5):**\n\n"
                f"Because PM2.5 particles are smaller than **2.5 micrometers** (about 1/30th the width of a human hair), they bypass nose and throat filters, reach deep lung alveoli, and trigger airway inflammation.\n\n"
                f"- **In {active['city']}** ({mode_tag}, {active['timestamp']}): PM2.5 is **{_fmt_val(active['pollutants']['pm25']['value'], 'µg/m³')}**.\n"
                f"_Informational only — not medical advice or diagnosis._",
                data_mode=active["data_mode"],
            )

    # Follow-up explaining numeric AQI threshold (e.g., "What does 100 mean?" after "What is AQI?")
    num_match = re.search(r"\bwhat\s+does\s+(\d+)\s+mean\b", p)
    if num_match:
        val = int(num_match.group(1))
        std_upper = active["standard"].upper()
        meaning = (
            "Good (minimal risk)" if val <= 50
            else "Moderate / Satisfactory (acceptable for most; sensitive groups monitor symptoms)" if val <= 100
            else "Unhealthy for Sensitive Groups / Moderate-Poor" if val <= 150
            else "Unhealthy / Poor to Severe"
        )
        return _resp(
            f"**What AQI {val} Means ({std_upper} Scale):**\n\n"
            f"Under the **{std_upper}** standard, an AQI reading around **{val}** generally falls near the **{meaning}** threshold.\n"
            f"- For reference, **{active['city']}** currently reads **{active['aqi']} ({active['category']})** ({mode_tag}).",
            data_mode=active["data_mode"],
        )

    # Follow-up targeting another city (e.g. "What about Mumbai?")
    if intent_info["mentioned_city_ids"] and referenced and not ("compare" in p or " vs " in p or "difference" in p):
        target = referenced[0]
        return _resp(
            _format_city_snapshot_md(target) + "\n\nAsk if you'd like a side-by-side comparison or outdoor precautions for this city.",
            data_mode=target["data_mode"],
        )

    if active["data_mode"] == "unavailable":
        return _resp(_format_city_snapshot_md(active), data_mode="unavailable")

    if ("compare" in p or " vs " in p or "difference" in p) and referenced:
        other = referenced[0]
        reply = (
            f"**City Comparison ({mode_tag} • {active['standard'].upper()} Standard)**\n\n"
            f"- **{active['city']}** ({active['timestamp']}): AQI **{active['aqi']}** ({active['category']}), "
            f"dominant driver **{active['dominant_pollutant']}**, PM2.5 **{_fmt_val(active['pollutants']['pm25']['value'], 'µg/m³')}**.\n"
            f"- **{other['city']}** ({other['timestamp']}): AQI **{other['aqi']}** ({other['category']}), "
            f"dominant driver **{other['dominant_pollutant']}**, PM2.5 **{_fmt_val(other['pollutants']['pm25']['value'], 'µg/m³')}**.\n\n"
            f"Both cities are evaluated using the same **{active['standard'].upper()}** formula. "
            f"Timestamps reflect each city's local monitoring snapshot."
        )
        return _resp(reply, data_mode=active["data_mode"])

    pm25 = active["pollutants"]["pm25"]
    pm10 = active["pollutants"]["pm10"]
    no2 = active["pollutants"]["no2"]
    o3 = active["pollutants"]["o3"]

    if "pm2.5" in p or "pm25" in p or "pm 2.5" in p or "what does pm" in p:
        reply = (
            f"**What is PM2.5?**\n\n"
            f"PM2.5 refers to airborne particulate matter **2.5 micrometers or smaller** in diameter—fine enough to travel deep into the lungs.\n\n"
            f"- **In {active['city']}** ({mode_tag}, {active['timestamp']}): PM2.5 is **{_fmt_val(pm25['value'], pm25['unit'])}** "
            f"(WHO 24h reference guideline: 15 µg/m³).\n"
            f"- **Units vs Index:** `µg/m³` measures physical mass concentration, while AQI ({active['aqi']}) is a normalized health-risk scale."
        )
        return _resp(reply, data_mode=active["data_mode"])

    if any(w in p for w in ("contributing", "dominant", "why", "high", "poor", "driver", "trend", "forecast", "history", "historical")):
        fc = active.get("history_and_forecast_24h") or {}
        fc_peak = fc.get("forecast_peak_aqi")
        hist_mean = fc.get("historical_mean_aqi")
        hist_line = f"\n- **Observed Window Mean ({fc.get('historical_data_mode')}):** AQI {hist_mean}" if hist_mean is not None else ""
        fc_line = f"\n- **24h Projection Peak ({fc.get('forecast_data_mode')}):** AQI {fc_peak}" if fc_peak is not None else ""
        trend_note = ""
        if pm25.get("trendDelta") is not None:
            sign = "+" if pm25["trendDelta"] > 0 else ""
            trend_note = f" (PM2.5 changed by {sign}{pm25['trendDelta']} µg/m³ vs prior reading)"
        reply = (
            f"**Air Quality Drivers in {active['city']} ({mode_tag} • {active['timestamp']})**\n\n"
            f"- **Overall Index:** {active['aqi']} ({active['category']}, {active['standard'].upper()})\n"
            f"- **Primary Contributing Pollutant:** {active['dominant_pollutant']}{trend_note}\n"
            f"- **Key Readings:** PM2.5 {_fmt_val(pm25['value'], 'µg/m³')}, PM10 {_fmt_val(pm10['value'], 'µg/m³')}, NO2 {_fmt_val(no2['value'], 'ppb')}, O3 {_fmt_val(o3['value'], 'ppb')}\n"
            f"- **Weather Dispersion Context:** Wind {active['weather'].get('windSpeed', 'N/A')} ({active['weather'].get('windDirection', 'N/A')}), Humidity {active['weather'].get('humidity', 'N/A')}%"
            f"{hist_line}{fc_line}"
        )
        return _resp(reply, data_mode=active["data_mode"])

    if any(w in p for w in ("precaution", "outdoor", "exercise", "run", "family", "asthma", "mask", "ventilat", "window")):
        aqi = active["aqi"] if active["aqi"] is not None else 0
        advice = (
            "Outdoor activities are generally comfortable for most people."
            if aqi <= 50
            else "Healthy individuals can stay active, while sensitive groups (children, older adults, asthma) should pace prolonged outdoor exertion."
            if aqi <= 100
            else "Consider shortening strenuous outdoor exercise, keeping windows closed during peak traffic, and wearing a well-fitted N95/FFP2 mask outdoors if needed."
        )
        reply = (
            f"**General Precautionary Awareness for {active['city']} ({mode_tag} • {active['timestamp']})**\n\n"
            f"- **Current Reading:** AQI **{active['aqi']}** ({active['category']})\n"
            f"- **Practical Guidance:** {advice}\n\n"
            f"_Informational only — does not diagnose, treat, or replace clinical care._"
        )
        return _resp(reply, data_mode=active["data_mode"])

    target_summary = referenced[0] if referenced else active
    reply = (
        _format_city_snapshot_md(target_summary)
        + "\n\nAsk me to compare two cities (e.g., *Compare Pune and Mumbai*), explain a pollutant, or review outdoor precautions."
    )
    return _resp(reply, data_mode=target_summary["data_mode"])


