"""
AeroPulse Backend API & AQI Engine Test Suite.
Runs without requiring external network access or API secrets.
"""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app
from aqi_engine import compute_aqi_from_pollutants


class AeroPulseBackendTestCase(unittest.TestCase):
    def setUp(self):
        import routes
        import ai_copilot
        with routes._RATE_LIMIT_LOCK:
            routes._RATE_LIMIT_BUCKETS.clear()
        ai_copilot.clear_verified_model_cache()
        ai_copilot._set_gemini_runtime_state("unverified", False, None, None, False)
        self.app = create_app()
        self.client = self.app.test_client()

    def test_health_endpoint(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("capabilities", data)

    def test_cities_list(self):
        res = self.client.get("/api/cities?standard=epa")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        ids = {c["id"] for c in data["cities"]}
        self.assertIn("pune", ids)
        self.assertIn("mumbai", ids)
        self.assertIn("delhi", ids)
        self.assertIn("new-york", ids)

    def test_aqi_engine_preserves_missing_values(self):
        res = compute_aqi_from_pollutants({"pm25": None, "pm10": None, "o3": None, "no2": None}, standard="epa")
        self.assertIsNone(res["aqi"])
        self.assertEqual(res["category"], "Unavailable")

    def test_aqi_standards_differ_for_pune(self):
        epa = self.client.get("/api/aqi/current?city=pune&standard=epa").get_json()
        naqi = self.client.get("/api/aqi/current?city=pune&standard=in").get_json()
        self.assertIsNotNone(epa["aqi"])
        self.assertIsNotNone(naqi["aqi"])
        self.assertEqual(epa["standard"], "epa")
        self.assertEqual(naqi["standard"], "in")
        self.assertEqual(epa["data_mode"], "demo")

    def test_invalid_city_and_standard_handled(self):
        r1 = self.client.get("/api/aqi/current?city=atlantis")
        self.assertEqual(r1.status_code, 404)
        r2 = self.client.get("/api/aqi/current?city=pune&standard=bogus")
        self.assertEqual(r2.status_code, 400)

    def test_stations_includes_offline_node_in_pune(self):
        res = self.client.get("/api/aqi/stations?city=pune")
        self.assertEqual(res.status_code, 200)
        stations = res.get_json()["stations"]
        offline = [s for s in stations if s["status"] == "Offline"]
        self.assertTrue(len(offline) >= 1)
        self.assertIsNone(offline[0]["aqi"])
        self.assertEqual(offline[0]["data_mode"], "unavailable")

    def test_history_and_forecast_separation(self):
        res = self.client.get("/api/aqi/history?city=mumbai&range=7d&standard=in")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["historical"]["data_mode"], "demo_historical")
        self.assertEqual(body["forecast"]["data_mode"], "demo_forecast")
        self.assertEqual(len(body["forecast"]["lower"]), len(body["forecast"]["aqi"]))

    def test_compare_endpoint(self):
        res = self.client.get("/api/compare?cities=pune,mumbai&standard=in")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(len(body["cities"]), 2)

    def test_assistant_chat_validation_and_comparison(self):
        from unittest.mock import patch
        import config as app_config

        bad = self.client.post("/api/assistant/chat", json={"prompt": ""})
        self.assertEqual(bad.status_code, 400)

        bad_hist = self.client.post("/api/assistant/chat", json={"prompt": "Hi", "history": "not-a-list"})
        self.assertEqual(bad_hist.status_code, 400)

        with patch.object(app_config.Config, "GEMINI_PROVIDER", "google_ai_studio"), \
             patch.object(app_config.Config, "GEMINI_API_KEY", ""):
            good = self.client.post("/api/assistant/chat", json={"prompt": "Compare Pune and Mumbai", "city": "pune", "standard": "in"})
            self.assertEqual(good.status_code, 200)
            body = good.get_json()
            self.assertIn("Pune", body["reply"])
            self.assertIn("Mumbai", body["reply"])
            self.assertIn("DEMO", body["reply"])

    def test_copilot_demo_mode_natural_intents_and_followups(self):
        from unittest.mock import patch
        import config as app_config

        with patch.object(app_config.Config, "GEMINI_API_KEY", ""):
            # 1. Greeting should NOT dump AQI readings
            greet = self.client.post("/api/assistant/chat", json={"prompt": "Hi, how are you?", "city": "pune"})
            self.assertEqual(greet.status_code, 200)
            g_body = greet.get_json()
            self.assertEqual(g_body["mode"], "demo")
            self.assertEqual(g_body["intent"], "greeting")
            self.assertFalse(g_body["context_injected"])
            self.assertNotIn("µg/m³", g_body["reply"])
            self.assertIn("DEMO AI MODE", g_body["reply"])

            # 2. General knowledge without GEMINI_API_KEY discloses demo mode cleanly
            gen = self.client.post("/api/assistant/chat", json={"prompt": "Explain machine learning", "city": "pune"})
            self.assertEqual(gen.status_code, 200)
            gen_body = gen.get_json()
            self.assertEqual(gen_body["intent"], "general_knowledge")
            self.assertIn("GEMINI_API_KEY", gen_body["reply"])
            self.assertNotIn("µg/m³", gen_body["reply"])

            # 3. Unclear message asks clarification rather than dumping AQI
            unclear = self.client.post("/api/assistant/chat", json={"prompt": "?", "city": "pune"})
            self.assertEqual(unclear.status_code, 200)
            self.assertEqual(unclear.get_json()["intent"], "clarification")

            # 4. Environmental query & multi-turn follow-up ("What about Mumbai?" & "Explain that more simply")
            env_res = self.client.post("/api/assistant/chat", json={"prompt": "What is PM2.5?", "city": "pune", "standard": "in"})
            self.assertEqual(env_res.status_code, 200)
            env_body = env_res.get_json()
            self.assertTrue(env_body["context_injected"])
            self.assertIn("PM2.5", env_body["reply"])

            followup_city = self.client.post(
                "/api/assistant/chat",
                json={
                    "prompt": "What about Mumbai?",
                    "city": "pune",
                    "standard": "in",
                    "session_id": "sess-123",
                    "history": [
                        {"role": "user", "content": "How is the air in Pune today?"},
                        {"role": "assistant", "content": "Pune AQI is 124 (Moderate) under CPCB India."},
                    ],
                },
            )
            self.assertEqual(followup_city.status_code, 200)
            fc_body = followup_city.get_json()
            self.assertTrue(fc_body["context_injected"])
            self.assertEqual(fc_body["session_id"], "sess-123")
            self.assertIn("Mumbai", fc_body["reply"])

            simplify = self.client.post(
                "/api/assistant/chat",
                json={
                    "prompt": "Explain that more simply",
                    "city": "pune",
                    "history": [
                        {"role": "user", "content": "Why is Pune AQI high?"},
                        {"role": "assistant", "content": env_body["reply"]},
                    ],
                },
            )
            self.assertEqual(simplify.status_code, 200)
            self.assertIn("simpler", simplify.get_json()["reply"].lower())

    def test_copilot_gemini_sdk_multiturn_and_selective_context(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        import config as app_config

        captured_calls = []

        def fake_generate(**kwargs):
            captured_calls.append(kwargs)
            return SimpleNamespace(text="Mocked Gemini natural reply.")

        fake_client = MagicMock()
        fake_client.models.get.return_value = SimpleNamespace(supported_actions=["generateContent", "countTokens"])
        fake_client.models.generate_content.side_effect = fake_generate

        with patch.object(app_config.Config, "GEMINI_API_KEY", "test-secret-key-not-real"), \
             patch("google.genai.Client", return_value=fake_client):
            # Before any successful Gemini call, /health must report gemini_verified=False
            h_before = self.client.get("/health").get_json()["capabilities"]
            self.assertTrue(h_before["gemini_configured"])
            self.assertFalse(h_before["gemini_verified"])
            self.assertEqual(h_before["gemini_status"], "unverified")

            # Greeting should NOT inject AQI telemetry JSON
            r1 = self.client.post("/api/assistant/chat", json={"prompt": "Hi, how are you?", "city": "pune"})
            self.assertEqual(r1.status_code, 200)
            b1 = r1.get_json()
            self.assertEqual(b1["mode"], "gemini")
            self.assertFalse(b1["context_injected"])
            self.assertEqual(b1["reply"], "Mocked Gemini natural reply.")
            self.assertNotIn("Context JSON", captured_calls[0]["contents"][-1].parts[0].text)

            # After an actual successful call, /health reports gemini_verified=True
            h_after = self.client.get("/health").get_json()["capabilities"]
            self.assertTrue(h_after["gemini_verified"])
            self.assertEqual(h_after["gemini_status"], "live")

            # General question should NOT inject AQI telemetry JSON
            r2 = self.client.post("/api/assistant/chat", json={"prompt": "Explain machine learning", "city": "pune"})
            self.assertEqual(r2.status_code, 200)
            self.assertFalse(r2.get_json()["context_injected"])

            # Multi-turn environmental follow-up SHOULD pass history turns and inject Mumbai context
            r3 = self.client.post(
                "/api/assistant/chat",
                json={
                    "prompt": "What about Mumbai?",
                    "city": "pune",
                    "standard": "in",
                    "history": [
                        {"role": "user", "content": "Why is Pune AQI moderate today?"},
                        {"role": "assistant", "content": "Pune has elevated PM2.5."},
                    ],
                },
            )
            self.assertEqual(r3.status_code, 200)
            b3 = r3.get_json()
            self.assertTrue(b3["context_injected"])
            contents = captured_calls[2]["contents"]
            self.assertEqual(len(contents), 3)
            self.assertEqual(contents[0].role, "user")
            self.assertEqual(contents[1].role, "model")
            self.assertEqual(contents[2].role, "user")
            self.assertIn("Mumbai", contents[2].parts[0].text)

    def test_copilot_gemini_error_states_not_masked(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        import httpx
        import config as app_config

        fake_client = MagicMock()
        fake_client.models.get.return_value = SimpleNamespace(supported_actions=["generateContent"])
        fake_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED rate limit exceeded for key test-secret-xyz")

        with patch.object(app_config.Config, "GEMINI_API_KEY", "test-secret-xyz"), \
             patch("google.genai.Client", return_value=fake_client):
            res = self.client.post("/api/assistant/chat", json={"prompt": "Hi, how are you?"})
            self.assertEqual(res.status_code, 429)
            body = res.get_json()
            self.assertEqual(body["mode"], "error")
            self.assertEqual(body["error_code"], "rate_limit")
            self.assertNotIn("test-secret-xyz", body["error"])
            self.assertNotIn("AQI Summary", body["error"])

        fake_client.models.generate_content.side_effect = httpx.ReadTimeout("timed out")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "test-secret-xyz"), \
             patch("google.genai.Client", return_value=fake_client):
            res = self.client.post("/api/assistant/chat", json={"message": "What is PM2.5?"})
            self.assertEqual(res.status_code, 504)
            self.assertEqual(res.get_json()["error_code"], "timeout")

    def test_copilot_all_general_env_and_followup_scenarios(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        import config as app_config

        captured = []

        def fake_generate(**kwargs):
            captured.append(kwargs)
            return SimpleNamespace(text=f"Gemini reply #{len(captured)}")

        fake_client = MagicMock()
        fake_client.models.get.return_value = SimpleNamespace(supported_actions=["generateContent"])
        fake_client.models.generate_content.side_effect = fake_generate

        general_prompts = [
            ("Hi, how are you?", "greeting"),
            ("Good morning.", "greeting"),
            ("Explain machine learning.", "general_knowledge"),
            ("What is Python?", "programming_help"),
            ("Explain cloud computing.", "general_knowledge"),
        ]
        env_prompts = [
            "What is PM2.5?",
            "What is the AQI in Pune?",
            "Why is Pune AQI high?",
            "Compare Pune and Mumbai.",
            "Explain the pollution trend.",
        ]

        with patch.object(app_config.Config, "GEMINI_API_KEY", "mock-key"), \
             patch("google.genai.Client", return_value=fake_client):
            for text, expected_intent in general_prompts:
                res = self.client.post("/api/assistant/chat", json={"message": text, "city": "Pune"})
                self.assertEqual(res.status_code, 200)
                body = res.get_json()
                self.assertTrue(body["success"])
                self.assertEqual(body["mode"], "gemini")
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["context_injected"])
                self.assertNotIn("Context JSON", captured[-1]["contents"][-1].parts[0].text)

            for text in env_prompts:
                res = self.client.post("/api/assistant/chat", json={"message": text, "city": "Pune", "standard": "in"})
                self.assertEqual(res.status_code, 200)
                body = res.get_json()
                self.assertTrue(body["success"])
                self.assertTrue(body["context_injected"])
                self.assertIn("Pune", captured[-1]["contents"][-1].parts[0].text)

            # Follow-up memory: "Why is it harmful?" after PM2.5 + "Explain that more simply." + "What about Mumbai?"
            f1 = self.client.post(
                "/api/assistant/chat",
                json={
                    "message": "Why is it harmful?",
                    "city": "Pune",
                    "history": [
                        {"role": "user", "content": "Explain PM2.5."},
                        {"role": "assistant", "content": "PM2.5 are fine airborne particles under 2.5 microns."},
                    ],
                },
            )
            self.assertEqual(f1.status_code, 200)
            self.assertTrue(f1.get_json()["context_injected"])
            self.assertEqual(len(captured[-1]["contents"]), 3)

            # Demo follow-up verification: "Why is it harmful?" and numeric "What does 100 mean?"
        with patch.object(app_config.Config, "GEMINI_API_KEY", ""):
            d_harm = self.client.post(
                "/api/assistant/chat",
                json={
                    "message": "Why is it harmful?",
                    "city": "Pune",
                    "history": [
                        {"role": "user", "content": "Explain PM2.5."},
                        {"role": "assistant", "content": "PM2.5 refers to fine particles."},
                    ],
                },
            )
            self.assertEqual(d_harm.status_code, 200)
            self.assertIn("PM2.5", d_harm.get_json()["reply"])

            d_num = self.client.post(
                "/api/assistant/chat",
                json={
                    "message": "What does 100 mean?",
                    "city": "Pune",
                    "standard": "in",
                    "history": [
                        {"role": "user", "content": "What is AQI?"},
                        {"role": "assistant", "content": "AQI stands for Air Quality Index."},
                    ],
                },
            )
            self.assertEqual(d_num.status_code, 200)
            self.assertIn("100", d_num.get_json()["reply"])

    def test_copilot_failure_handling_and_provider_isolation(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        import httpx
        import config as app_config

        # Invalid message and malformed conversation history -> 400
        for bad_payload in [
            {"message": 123},
            {"message": "x" * 2001},
            {"message": "Hi", "history": "bad"},
            {"message": "Hi", "history": [123]},
            {"message": "Hi", "history": [{"role": "evil", "content": "hi"}]},
            {"message": "Hi", "history": [{"role": "user", "content": 99}]},
            {"message": "Hi", "session_id": "invalid session/../../"},
        ]:
            r = self.client.post("/api/assistant/chat", json=bad_payload)
            self.assertEqual(r.status_code, 400, f"Expected 400 for {bad_payload}")
            self.assertFalse(r.get_json()["success"])

        fake_client = MagicMock()
        fake_client.models.get.return_value = SimpleNamespace(supported_actions=["generateContent"])
        # Invalid API key (401)
        fake_client.models.generate_content.side_effect = RuntimeError("401 API_KEY_INVALID for key super-secret-key")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "auth_error")
            self.assertNotIn("super-secret-key", r.get_json()["error"])

        # Permission denied (403)
        from google.genai import errors as genai_errors
        fake_client.models.generate_content.side_effect = genai_errors.APIError(
            403, {"error": {"message": "Permission denied", "status": "PERMISSION_DENIED"}}
        )
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "permission_denied")

        # Internal server error (500)
        fake_client.models.generate_content.side_effect = genai_errors.APIError(
            500, {"error": {"message": "Internal error", "status": "INTERNAL"}}
        )
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "upstream_server_error")

        # Upstream deadline exceeded (504 APIError)
        fake_client.models.generate_content.side_effect = genai_errors.APIError(
            504, {"error": {"message": "Deadline exceeded", "status": "DEADLINE_EXCEEDED"}}
        )
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 504)
            self.assertEqual(r.get_json()["error_code"], "timeout")

        # Unsupported model (404 / supported_actions check)
        fake_client.models.generate_content.side_effect = RuntimeError("404 model 'bad-model-x' not found")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch.object(app_config.Config, "GEMINI_MODEL", "bad-model-x"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "model_unavailable")
            self.assertIn("bad-model-x", r.get_json()["error"])

        # Model without generateContent in supported_actions
        import ai_copilot
        ai_copilot.clear_verified_model_cache()
        embed_only_client = MagicMock()
        embed_only_client.models.get.return_value = SimpleNamespace(supported_actions=["embedContent"])
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch.object(app_config.Config, "GEMINI_MODEL", "gemini-embedding-2"), \
             patch("google.genai.Client", return_value=embed_only_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.get_json()["error_code"], "model_unavailable")
            embed_only_client.models.generate_content.assert_not_called()

        # Transient 503 retries with Retry-After then succeeds
        ai_copilot.clear_verified_model_cache()
        fake_resp_503 = MagicMock()
        fake_resp_503.headers = {"Retry-After": "1"}
        err_503 = genai_errors.APIError(
            503,
            {"error": {"message": "Service unavailable", "status": "UNAVAILABLE"}},
            response=fake_resp_503,
        )
        retry_client = MagicMock()
        retry_client.models.get.return_value = SimpleNamespace(supported_actions=["generateContent"])
        retry_client.models.generate_content.side_effect = [
            err_503,
            SimpleNamespace(text="Recovered after 503 retry."),
        ]
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=retry_client), \
             patch("ai_copilot.time.sleep") as mock_sleep:
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["reply"], "Recovered after 503 retry.")
            mock_sleep.assert_called_once_with(1.0)

        # Network unavailable
        fake_client.models.generate_content.side_effect = httpx.ConnectError("network unreachable")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "upstream_error")

        # Malformed provider response
        fake_client.models.generate_content.side_effect = None
        fake_client.models.generate_content.return_value = SimpleNamespace(text="   ", candidates=[])
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "malformed_response")

        # Vertex AI clean isolation vs conflicting credentials check
        fake_client.models.generate_content.return_value = SimpleNamespace(text="Vertex reply")
        with patch.object(app_config.Config, "GEMINI_PROVIDER", "vertex_ai"), \
             patch.object(app_config.Config, "GEMINI_API_KEY", ""), \
             patch.object(app_config.Config, "GCP_PROJECT_ID", "demo-proj"), \
             patch.object(app_config.Config, "GCP_LOCATION", "us-central1"), \
             patch("google.genai.Client", return_value=fake_client) as client_ctor:
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["provider"], "vertex_ai")
            client_ctor.assert_called_once_with(vertexai=True, project="demo-proj", location="us-central1")

        with patch.object(app_config.Config, "GEMINI_PROVIDER", "vertex_ai"), \
             patch.object(app_config.Config, "GEMINI_API_KEY", "should-not-mix"), \
             patch.object(app_config.Config, "GCP_PROJECT_ID", "demo-proj"), \
             patch.object(app_config.Config, "GCP_LOCATION", "us-central1"):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.get_json()["error_code"], "provider_config_error")

    def test_copilot_security_rate_limit_session_isolation_and_safe_markdown(self):
        import pathlib
        from unittest.mock import patch
        import config as app_config

        # Session isolation & sliding-window rate limit check
        with patch.object(app_config.Config, "GEMINI_API_KEY", ""), \
             patch.object(app_config.Config, "AI_RATE_LIMIT_PER_MIN", 2):
            r1 = self.client.post("/api/assistant/chat", json={"message": "Hi", "session_id": "sess-alpha"})
            r2 = self.client.post("/api/assistant/chat", json={"message": "Hello", "session_id": "sess-alpha"})
            r3 = self.client.post("/api/assistant/chat", json={"message": "Hey", "session_id": "sess-alpha"})
            r_other = self.client.post("/api/assistant/chat", json={"message": "Hi", "session_id": "sess-beta"})
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r3.status_code, 429)
            self.assertEqual(r3.get_json()["error_code"], "rate_limit")
            self.assertEqual(r_other.status_code, 200)
            self.assertEqual(r_other.get_json()["session_id"], "sess-beta")

        # Verify frontend always sanitizes AI text through escapeHtml before rendering Markdown
        root = pathlib.Path(BACKEND_DIR).parent
        js = (root / "frontend" / "script.js").read_text(encoding="utf-8")
        self.assertIn("this.formatSafeMarkdown(res.reply)", js)
        self.assertIn("this.escapeHtml(line)", js)
        self.assertNotIn("res.mode === 'gemini' ? this.formatSafeMarkdown(res.reply) : res.reply", js)

    def test_frontend_static_serving(self):
        for path in ["/", "/style.css", "/aqi_calc.js", "/datasets.js", "/script.js"]:
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, f"Failed serving {path}")
            res.close()

    def test_all_cities_and_standards(self):
        cities_res = self.client.get("/api/cities").get_json()["cities"]
        self.assertEqual(len(cities_res), 22)
        ids = {c["id"] for c in cities_res}
        maharashtra_expected = {
            "pune", "mumbai", "nashik", "palghar", "thane", "nagpur",
            "chhatrapati-sambhajinagar", "kolhapur", "solapur", "satara", "sangli", "ratnagiri",
        }
        self.assertTrue(maharashtra_expected.issubset(ids))
        for std in ["epa", "in", "eu", "who"]:
            res = self.client.get(f"/api/aqi/current?city=pune&standard={std}")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_json()["standard"], std)
        for mh_city in ("nashik", "palghar"):
            res = self.client.get(f"/api/aqi/current?city={mh_city}&standard=in")
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertEqual(body["id"], mh_city)
            self.assertEqual(body["state"], "Maharashtra")
            self.assertEqual(body["country"], "India")
            self.assertIsNotNone(body["aqi"])

    def test_standards_doc_endpoint(self):
        res = self.client.get("/api/aqi/standards")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.get_json()["standards"]), 4)

    def test_frontend_dom_integrity(self):
        import pathlib
        import re
        root = pathlib.Path(BACKEND_DIR).parent
        html = (root / "frontend" / "index.html").read_text(encoding="utf-8")
        js = (root / "frontend" / "script.js").read_text(encoding="utf-8")
        targets = set(re.findall(r'data-target="([^"]+)"', html))
        sections = set(re.findall(r'id="section-([^"]+)"', html))
        self.assertEqual(targets - sections, set())
        ids_html = set(re.findall(r'id="([^"]+)"', html))
        ids_js = set(re.findall(r'getElementById\([\'"]([^\'"]+)[\'"]\)', js))
        self.assertEqual(ids_js - ids_html, set())
        # Ensure no hardcoded API keys, DB connection strings, or secret assignments exist in frontend files
        for fname in ["index.html", "script.js", "datasets.js", "aqi_calc.js"]:
            content = (root / "frontend" / fname).read_text(encoding="utf-8")
            self.assertNotRegex(content, r"AIza[0-9A-Za-z_-]{20,}")
            self.assertNotRegex(content, r"GEMINI_API_KEY\s*[:=]\s*['\"][^'\"]+['\"]")
            self.assertNotRegex(content, r"postgres(?:ql)?://")
            self.assertNotRegex(content, r"DATABASE_URL\s*[:=]\s*['\"][^'\"]+['\"]")

    def test_live_mode_graceful_unavailable_on_network_error(self):
        # Even if external network is blocked or fails, backend must never crash or fake live data
        res = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn(body["data_mode"], ("live", "unavailable"))
        if body["data_mode"] == "unavailable":
            self.assertIsNone(body["aqi"])

    def test_open_meteo_live_provider_scenarios(self):
        from unittest.mock import patch
        import httpx

        aq_payload = {
            "latitude": 18.5,
            "longitude": 73.90001,
            "timezone": "Asia/Kolkata",
            "timezone_abbreviation": "IST",
            "current": {
                "time": "2026-11-28T17:30",
                "interval": 3600,
                "us_aqi": 92,
                "pm2_5": 22.9,
                "pm10": 23.5,
                "carbon_monoxide": 375.0,
                "nitrogen_dioxide": 5.1,
                "sulphur_dioxide": 5.8,
                "ozone": 130.0,
            },
        }
        wx_payload = {
            "latitude": 18.52,
            "longitude": 73.86,
            "current": {
                "temperature_2m": 28.4,
                "relative_humidity_2m": 49,
                "surface_pressure": 1012.0,
                "wind_speed_10m": 11.2,
                "wind_direction_10m": 270,
            },
        }

        def make_resp(status_code, json_body=None, reason_phrase=""):
            req = httpx.Request("GET", "https://example.test")
            if json_body is not None:
                return httpx.Response(status_code, json=json_body, request=req)
            return httpx.Response(status_code, text=reason_phrase, request=req)

        # 1. Both Air-Quality and Weather succeed; EPA uses valid us_aqi=92, India NAQI computes independently
        class BothOkClient:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, params=None):
                if "air-quality-api" in url:
                    self.last_aq_params = params
                    return make_resp(200, aq_payload)
                return make_resp(200, wx_payload)

        with patch("providers.httpx.Client", BothOkClient):
            res_epa = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
            self.assertEqual(res_epa.status_code, 200)
            b_epa = res_epa.get_json()
            self.assertEqual(b_epa["data_mode"], "live")
            self.assertEqual(b_epa["aqi"], 92)
            self.assertEqual(b_epa["provider_us_aqi"], 92)
            self.assertEqual(b_epa["weather"]["tempC"], 28.4)
            self.assertEqual(b_epa["pollutants"]["pm25"]["value"], 22.9)

            res_in = self.client.get("/api/aqi/current?city=pune&standard=in&source=live")
            self.assertEqual(res_in.status_code, 200)
            b_in = res_in.get_json()
            self.assertEqual(b_in["data_mode"], "live")
            self.assertEqual(b_in["standard"], "in")
            self.assertNotEqual(b_in["aqi"], 92)

        # 2. Air-Quality succeeds but Weather fails -> AQ stays live, weather marked Unavailable
        class AqOkWxFailClient:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, params=None):
                if "air-quality-api" in url:
                    return make_resp(200, aq_payload)
                return make_resp(503, {"error": True, "reason": "Weather upstream down"})

        with patch("providers.httpx.Client", AqOkWxFailClient), patch("providers.time.sleep"):
            res_partial = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
            self.assertEqual(res_partial.status_code, 200)
            b_partial = res_partial.get_json()
            self.assertEqual(b_partial["data_mode"], "live")
            self.assertEqual(b_partial["aqi"], 92)
            self.assertEqual(b_partial["pollutants"]["pm25"]["value"], 22.9)
            self.assertIsNone(b_partial["weather"]["tempC"])
            self.assertEqual(b_partial["weather"]["windSpeed"], "Unavailable")
            self.assertTrue(any(a["id"] == "alert-weather-unavailable" for a in b_partial["alerts"]))

        # 3. Air-Quality returns HTTP 400 -> unavailable with explicit HTTP 400 reason (never faked as live)
        class Aq400Client:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, params=None):
                return make_resp(400, {"error": True, "reason": "Invalid parameter us_aqi"})

        with patch("providers.httpx.Client", Aq400Client):
            res_400 = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
            self.assertEqual(res_400.status_code, 200)
            b_400 = res_400.get_json()
            self.assertEqual(b_400["data_mode"], "unavailable")
            self.assertIsNone(b_400["aqi"])
            self.assertIn("HTTP 400", b_400["error"])
            self.assertIn("Invalid parameter", b_400["error"])

        # 4. Air-Quality returns HTTP 429 -> unavailable with explicit HTTP 429
        class Aq429Client:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, params=None):
                return make_resp(429, {"error": True, "reason": "Rate limit exceeded"})

        with patch("providers.httpx.Client", Aq429Client), patch("providers.time.sleep"):
            res_429 = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
            self.assertEqual(res_429.status_code, 200)
            b_429 = res_429.get_json()
            self.assertEqual(b_429["data_mode"], "unavailable")
            self.assertIsNone(b_429["aqi"])
            self.assertIn("HTTP 429", b_429["error"])

        # 5. Both providers time out -> unavailable, no fabricated readings
        class BothTimeoutClient:
            def __init__(self, *args, **kwargs):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def get(self, url, params=None):
                raise httpx.ReadTimeout("Upstream timed out")

        with patch("providers.httpx.Client", BothTimeoutClient), patch("providers.time.sleep"):
            res_to = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
            self.assertEqual(res_to.status_code, 200)
            b_to = res_to.get_json()
            self.assertEqual(b_to["data_mode"], "unavailable")
            self.assertIsNone(b_to["aqi"])
            self.assertIn("timed out", b_to["error"].lower())

    def test_database_migration_sql_and_gitignore(self):
        import pathlib

        root = pathlib.Path(BACKEND_DIR).parent
        sql_path = root / "backend" / "database" / "migrations" / "001_initial_schema.sql"
        self.assertTrue(sql_path.is_file())
        sql_text = sql_path.read_text(encoding="utf-8")
        for tbl in ["cities", "monitoring_stations", "aqi_readings", "pollutant_readings", "schema_migrations"]:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {tbl}", sql_text)
        self.assertIn("REFERENCES cities(id)", sql_text)
        self.assertIn("REFERENCES monitoring_stations(id)", sql_text)
        self.assertIn("REFERENCES aqi_readings(id)", sql_text)
        self.assertIn("TIMESTAMPTZ", sql_text)

        gi_text = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env\n", gi_text)
        self.assertIn(".env.*", gi_text)
        self.assertIn("!.env.example", gi_text)

    def test_database_endpoints_unconfigured_and_city_id_routing(self):
        from unittest.mock import patch
        import config as app_config

        with patch.object(app_config.Config, "DATABASE_URL", ""):
            h = self.client.get("/health").get_json()
            self.assertFalse(h["capabilities"]["database_configured"])

            db_h = self.client.get("/api/health/database")
            self.assertEqual(db_h.status_code, 503)
            self.assertFalse(db_h.get_json()["configured"])
            self.assertFalse(db_h.get_json()["connected"])

            r_get = self.client.get("/api/aqi/readings?city_id=1")
            self.assertEqual(r_get.status_code, 503)

            r_post = self.client.post("/api/aqi/readings", json={"city": "pune"})
            self.assertEqual(r_post.status_code, 503)

            # Numeric city_id routing on /api/stations and /api/aqi/history
            st = self.client.get("/api/stations?city_id=1")
            self.assertEqual(st.status_code, 200)
            self.assertEqual(st.get_json()["city"], "new-york")

            hist = self.client.get("/api/aqi/history?city_id=2&range=24h&standard=in")
            self.assertEqual(hist.status_code, 200)
            self.assertEqual(hist.get_json()["city"], "pune")

    def test_database_health_and_readings_crud_with_mock_db(self):
        from datetime import datetime, timezone
        from unittest.mock import MagicMock, patch
        from contextlib import contextmanager
        import config as app_config

        now_utc = datetime(2026, 11, 26, 9, 0, tzinfo=timezone.utc)
        mock_cursor = MagicMock()
        mock_conn = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

        @contextmanager
        def fake_db_conn():
            yield mock_conn

        # 1. /api/health/database SELECT 1 verification (no secret leakage)
        mock_cursor.fetchone.return_value = {"ok": 1}
        mock_cursor.fetchall.return_value = [
            {"table_name": "aqi_readings"},
            {"table_name": "cities"},
            {"table_name": "monitoring_stations"},
            {"table_name": "pollutant_readings"},
        ]
        with patch.object(app_config.Config, "DATABASE_URL", "postgresql://user:secretpass@ep-demo.neon.tech/neondb"), \
             patch("database.connection.get_db_connection", side_effect=fake_db_conn):
            res = self.client.get("/api/health/database")
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertTrue(body["connected"])
            self.assertEqual(body["select_1"], 1)
            self.assertTrue(body["schema_ready"])
            self.assertNotIn("secretpass", str(body))

        # 2. POST/GET/DELETE /api/aqi/readings flow
        sample_record = {
            "id": 99,
            "city_id": 2,
            "city_slug": "pune",
            "city_name": "Pune",
            "station_id": None,
            "aqi_value": 112,
            "aqi_category": "Moderate",
            "aqi_standard": "in",
            "measurement_type": "test_verification",
            "data_source": "integration_test",
            "recorded_at": now_utc.isoformat(),
            "created_at": now_utc.isoformat(),
            "pollutants": {"pm25": 41.2, "pm10": 80.5, "no2": 29.0, "so2": 7.1, "co": 0.9, "o3": 38.0},
        }
        with patch.object(app_config.Config, "DATABASE_URL", "postgresql://user:secretpass@ep-demo.neon.tech/neondb"), \
             patch("routes.save_aqi_reading", return_value=(sample_record, True)), \
             patch("routes.get_historical_aqi_readings", return_value=[sample_record]), \
             patch("routes.delete_test_reading", return_value=True):
            post_res = self.client.post("/api/aqi/readings", json={
                "city": "pune",
                "aqi_value": 112,
                "aqi_category": "Moderate",
                "aqi_standard": "in",
                "measurement_type": "test_verification",
                "data_source": "integration_test",
                "pollutants": {"pm25": 41.2},
            })
            self.assertEqual(post_res.status_code, 201)
            self.assertTrue(post_res.get_json()["created"])

            get_res = self.client.get("/api/aqi/readings?city=pune&standard=in&measurement_type=test_verification")
            self.assertEqual(get_res.status_code, 200)
            self.assertEqual(get_res.get_json()["readings"][0]["id"], 99)

            del_res = self.client.delete("/api/aqi/readings/99")
            self.assertEqual(del_res.status_code, 200)
            self.assertEqual(del_res.get_json()["deleted_id"], 99)

    def test_met_norway_fallback_caching_and_resilience(self):
        from datetime import datetime, timedelta, timezone
        from email.utils import format_datetime
        from unittest.mock import patch
        import httpx
        import config as app_config
        import providers

        providers.clear_met_norway_cache()

        aq_payload = {
            "latitude": 18.5,
            "longitude": 73.9,
            "timezone": "Asia/Kolkata",
            "timezone_abbreviation": "IST",
            "current": {
                "time": "2026-11-28T17:30",
                "interval": 3600,
                "us_aqi": 92,
                "pm2_5": 22.9,
                "pm10": 23.5,
                "carbon_monoxide": 375.0,
                "nitrogen_dioxide": 5.1,
                "sulphur_dioxide": 5.8,
                "ozone": 130.0,
            },
        }
        met_payload = {
            "properties": {
                "timeseries": [
                    {
                        "time": "2026-11-28T12:00:00Z",
                        "data": {
                            "instant": {
                                "details": {
                                    "air_pressure_at_sea_level": 1013.4,
                                    "air_temperature": 26.3,
                                    "relative_humidity": 52.0,
                                    "wind_from_direction": 270.0,
                                    "wind_speed": 2.5,
                                }
                            },
                            "next_1_hours": {"summary": {"symbol_code": "partlycloudy_day"}},
                        },
                    }
                ]
            }
        }
        short_expires = format_datetime(datetime.now(timezone.utc) + timedelta(minutes=30), usegmt=True)
        met_calls = []

        class MetFallbackClient:
            def __init__(self, *args, **kwargs):
                self.init_headers = dict(kwargs.get("headers") or {})

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, url, params=None):
                req = httpx.Request("GET", url)
                if "air-quality-api" in url:
                    return httpx.Response(200, json=aq_payload, request=req)
                if "api.open-meteo.com" in url:
                    return httpx.Response(429, json={"error": True, "reason": "Daily API request limit exceeded"}, request=req)
                if "api.met.no" in url:
                    met_calls.append({"params": dict(params or {}), "headers": dict(self.init_headers)})
                    return httpx.Response(200, json=met_payload, headers={"Expires": short_expires}, request=req)
                return httpx.Response(404, request=req)

        try:
            with patch.object(app_config.Config, "WEATHERAPI_KEY", ""), \
                 patch.object(app_config.Config, "OPENAQ_API_KEY", ""), \
                 patch("providers.httpx.Client", MetFallbackClient), \
                 patch("providers.time.sleep"):
                r1 = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
                self.assertEqual(r1.status_code, 200)
                b1 = r1.get_json()
                self.assertEqual(b1["data_mode"], "live")
                self.assertEqual(b1["aqi"], 92)
                self.assertEqual(b1["weather_mode"], "forecast")
                self.assertIn("FORECAST", b1["weather_source"])
                self.assertEqual(b1["weather"]["sourceType"], "forecast")
                self.assertEqual(b1["weather"]["tempC"], 26.3)
                self.assertEqual(b1["weather"]["humidity"], 52)
                self.assertEqual(b1["weather"]["windSpeedKmh"], 9.0)
                self.assertEqual(b1["weather"]["windSpeed"], "9.0 km/h")
                self.assertEqual(b1["weather"]["windDirection"], "W")
                self.assertEqual(b1["weather"]["pressure"], "1013.4 hPa")
                self.assertIn("Partly Cloudy", b1["weather"]["condition"])
                self.assertIn("Forecast", b1["weather"]["condition"])
                self.assertEqual(len(met_calls), 1)
                self.assertEqual(met_calls[0]["params"], {"lat": 18.5204, "lon": 73.8567})
                self.assertEqual(met_calls[0]["headers"].get("User-Agent"), providers.MET_NORWAY_USER_AGENT)

                # Repeat call must hit 6h non-Nordic cache even with short 30m Expires header
                r2 = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(len(met_calls), 1)
                self.assertEqual(r2.get_json()["weather"]["tempC"], 26.3)

            # Verify non-Nordic >= 6h floor vs later Expires header
            now_ts = 1_800_000_000.0
            later_hdr = format_datetime(datetime.fromtimestamp(now_ts + 10 * 3600, tz=timezone.utc), usegmt=True)
            shorter_hdr = format_datetime(datetime.fromtimestamp(now_ts + 1800, tz=timezone.utc), usegmt=True)
            self.assertGreaterEqual(providers._compute_met_cache_expiry(now_ts, 18.5204, 73.8567, shorter_hdr) - now_ts, 6 * 3600)
            self.assertAlmostEqual(providers._compute_met_cache_expiry(now_ts, 18.5204, 73.8567, later_hdr) - now_ts, 10 * 3600, delta=2.0)

            # Verify 403 / timeout / malformed MET Norway responses degrade gracefully without hurting live AQI
            for mode in ("http403", "timeout", "malformed"):
                providers.clear_met_norway_cache()

                class MetErrorClient:
                    def __init__(self, *args, **kwargs):
                        pass

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        return False

                    def get(self, url, params=None):
                        req = httpx.Request("GET", url)
                        if "air-quality-api" in url:
                            return httpx.Response(200, json=aq_payload, request=req)
                        if "api.open-meteo.com" in url:
                            return httpx.Response(429, json={"error": True, "reason": "Rate limit"}, request=req)
                        if mode == "http403":
                            return httpx.Response(403, text="Forbidden", request=req)
                        if mode == "timeout":
                            raise httpx.ReadTimeout("MET Norway timed out")
                        return httpx.Response(200, json={"properties": {"timeseries": []}}, request=req)

                with patch.object(app_config.Config, "WEATHERAPI_KEY", ""), \
                     patch.object(app_config.Config, "OPENAQ_API_KEY", ""), \
                     patch("providers.httpx.Client", MetErrorClient), \
                     patch("providers.time.sleep"):
                    res = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
                    self.assertEqual(res.status_code, 200)
                    body = res.get_json()
                    self.assertEqual(body["data_mode"], "live")
                    self.assertEqual(body["aqi"], 92)
                    self.assertEqual(body["weather_mode"], "unavailable")
                    self.assertIsNone(body["weather"]["tempC"])
                    self.assertTrue(any(a["id"] == "alert-weather-unavailable" for a in body["alerts"]))

            # Optional WeatherAPI key priority (never leaks key on failure, falls back to MET Norway)
            providers.clear_met_norway_cache()

            class WeatherApiFailThenMetClient:
                def __init__(self, *args, **kwargs):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def get(self, url, params=None):
                    req = httpx.Request("GET", url)
                    if "air-quality-api" in url:
                        return httpx.Response(200, json=aq_payload, request=req)
                    if "api.open-meteo.com" in url:
                        return httpx.Response(429, json={"error": True, "reason": "Rate limit"}, request=req)
                    if "weatherapi.com" in url:
                        return httpx.Response(500, text="WeatherAPI upstream error", request=req)
                    if "api.met.no" in url:
                        return httpx.Response(200, json=met_payload, headers={"Expires": short_expires}, request=req)
                    return httpx.Response(404, request=req)

            with patch.object(app_config.Config, "WEATHERAPI_KEY", "super-secret-wapi-key"), \
                 patch.object(app_config.Config, "OPENAQ_API_KEY", ""), \
                 patch("providers.httpx.Client", WeatherApiFailThenMetClient), \
                 patch("providers.time.sleep"):
                res_wapi = self.client.get("/api/aqi/current?city=pune&standard=epa&source=live")
                self.assertEqual(res_wapi.status_code, 200)
                b_wapi = res_wapi.get_json()
                self.assertEqual(b_wapi["weather_mode"], "forecast")
                self.assertNotIn("super-secret-wapi-key", str(b_wapi))
        finally:
            providers.clear_met_norway_cache()

    def test_openaq_v3_stations_and_unconfigured_behavior(self):
        from datetime import datetime, timedelta, timezone
        from unittest.mock import patch
        import httpx
        import config as app_config

        # 1. Without OPENAQ_API_KEY: live stations query stays honest and never converts demo stations to live
        with patch.object(app_config.Config, "OPENAQ_API_KEY", ""):
            res_unconf = self.client.get("/api/aqi/stations?city=pune&source=live")
            self.assertEqual(res_unconf.status_code, 200)
            b_unconf = res_unconf.get_json()
            self.assertFalse(b_unconf["openaq_configured"])
            self.assertEqual(b_unconf["station_provider"], "not_configured")
            self.assertEqual(b_unconf["data_mode"], "unavailable")
            self.assertTrue(all(st["aqi"] is None and st["data_mode"] == "unavailable" for st in b_unconf["stations"]))

        # 2. With OPENAQ_API_KEY: verify X-API-Key header, LAT,LON order, Online/Stale classification, None missing pollutants
        now_utc = datetime.now(timezone.utc)
        fresh_ts = (now_utc - timedelta(hours=1)).isoformat()
        stale_ts = (now_utc - timedelta(hours=10)).isoformat()
        captured_calls = []

        locations_payload = {
            "results": [
                {
                    "id": 101,
                    "name": "Shivajinagar Reference Station",
                    "provider": {"name": "MPCB India"},
                    "coordinates": {"latitude": 18.5308, "longitude": 73.8475},
                    "sensors": [
                        {"id": 1001, "parameter": {"name": "pm25", "units": "µg/m³"}},
                        {"id": 1002, "parameter": {"name": "no2", "units": "µg/m³"}},
                        {"id": 1003, "parameter": {"name": "so2", "units": "µg/m³"}},
                    ],
                },
                {
                    "id": 102,
                    "name": "Bhosari Industrial Monitor",
                    "provider": {"name": "CPCB India"},
                    "coordinates": {"latitude": 18.6298, "longitude": 73.8414},
                    "sensors": [
                        {"id": 2001, "parameter": {"name": "pm25", "units": "µg/m³"}},
                    ],
                },
            ]
        }
        latest_101 = {
            "results": [
                {"sensorsId": 1001, "value": 35.0, "datetime": {"utc": fresh_ts}},
                {"sensorsId": 1002, "value": 40.0, "datetime": {"utc": fresh_ts}},
            ]
        }
        latest_102 = {
            "results": [
                {"sensorsId": 2001, "value": 55.0, "datetime": {"utc": stale_ts}},
            ]
        }

        class OpenAqMockClient:
            def __init__(self, *args, **kwargs):
                self.init_headers = dict(kwargs.get("headers") or {})

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def get(self, url, params=None):
                req = httpx.Request("GET", url)
                captured_calls.append({"url": url, "params": dict(params or {}), "headers": dict(self.init_headers)})
                if url.endswith("/v3/locations"):
                    return httpx.Response(200, json=locations_payload, request=req)
                if url.endswith("/v3/locations/101/latest"):
                    return httpx.Response(200, json=latest_101, request=req)
                if url.endswith("/v3/locations/102/latest"):
                    return httpx.Response(200, json=latest_102, request=req)
                return httpx.Response(404, request=req)

        with patch.object(app_config.Config, "OPENAQ_API_KEY", "secret-openaq-key-xyz"), \
             patch("providers.httpx.Client", OpenAqMockClient):
            res_live = self.client.get("/api/aqi/stations?city=pune&standard=epa&source=live")
            self.assertEqual(res_live.status_code, 200)
            b_live = res_live.get_json()
            self.assertTrue(b_live["openaq_configured"])
            self.assertEqual(b_live["station_provider"], "OpenAQ v3")
            self.assertEqual(b_live["data_mode"], "live")
            self.assertEqual(len(b_live["stations"]), 2)
            self.assertNotIn("secret-openaq-key-xyz", str(b_live))

            loc_call = captured_calls[0]
            self.assertEqual(loc_call["headers"].get("X-API-Key"), "secret-openaq-key-xyz")
            self.assertEqual(loc_call["params"].get("coordinates"), "18.5204,73.8567")
            self.assertLessEqual(loc_call["params"].get("radius"), 25000)
            self.assertLessEqual(loc_call["params"].get("limit"), 10)
            self.assertNotIn("secret-openaq-key-xyz", str(loc_call["params"]))

            st1, st2 = b_live["stations"]
            self.assertEqual(st1["status"], "Online")
            self.assertEqual(st1["data_mode"], "live")
            self.assertEqual(st1["provider"], "MPCB India")
            self.assertEqual(st1["pm25"], 35.0)
            self.assertIsNotNone(st1["no2"])
            self.assertIsNone(st1["so2"])
            self.assertIsNone(st1["o3"])
            self.assertIsNotNone(st1["aqi"])

            self.assertEqual(st2["status"], "Stale")
            self.assertEqual(st2["data_mode"], "stale")
            self.assertEqual(st2["provider"], "CPCB India")
            self.assertGreater(st2["freshnessHours"], 6.0)

        # 3. OpenAQ 401/429 and malformed error handling without key leakage
        for status_code, expected_tag in ((401, "auth_failed"), (429, "rate_limited")):
            class OpenAqErrClient:
                def __init__(self, *args, **kwargs):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def get(self, url, params=None):
                    return httpx.Response(status_code, text="error", request=httpx.Request("GET", url))

            with patch.object(app_config.Config, "OPENAQ_API_KEY", "secret-openaq-key-xyz"), \
                 patch("providers.httpx.Client", OpenAqErrClient):
                res_err = self.client.get("/api/aqi/stations?city=pune&source=live")
                self.assertEqual(res_err.status_code, 200)
                b_err = res_err.get_json()
                self.assertEqual(b_err["openaq_status"], expected_tag)
                self.assertEqual(b_err["data_mode"], "unavailable")
                self.assertNotIn("secret-openaq-key-xyz", str(b_err))

    def test_database_health_status_distinction(self):
        from contextlib import contextmanager
        from unittest.mock import MagicMock, patch
        import config as app_config

        # 1. not_configured
        with patch.object(app_config.Config, "DATABASE_URL", ""):
            h = self.client.get("/health").get_json()
            self.assertEqual(h["capabilities"]["database_status"], "not_configured")
            self.assertFalse(h["capabilities"]["database_connected"])
            dbh = self.client.get("/api/health/database")
            self.assertEqual(dbh.status_code, 503)
            self.assertEqual(dbh.get_json()["status"], "not_configured")

        # 2. configured_unavailable
        with patch.object(app_config.Config, "DATABASE_URL", "postgresql://user:secretpass@ep-demo.neon.tech/neondb"), \
             patch("database.connection.get_db_connection", side_effect=RuntimeError("connection refused")):
            h_down = self.client.get("/health")
            self.assertEqual(h_down.status_code, 200)
            caps_down = h_down.get_json()["capabilities"]
            self.assertTrue(caps_down["database_configured"])
            self.assertEqual(caps_down["database_status"], "configured_unavailable")
            self.assertFalse(caps_down["database_connected"])

            dbh_down = self.client.get("/api/health/database")
            self.assertEqual(dbh_down.status_code, 503)
            self.assertEqual(dbh_down.get_json()["status"], "configured_unavailable")
            self.assertNotIn("secretpass", str(dbh_down.get_json()))

        # 3. connected
        mock_cursor = MagicMock()
        mock_conn = MagicMock()
        mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
        mock_cursor.fetchone.return_value = {"ok": 1}
        mock_cursor.fetchall.return_value = [
            {"table_name": "aqi_readings"},
            {"table_name": "cities"},
            {"table_name": "monitoring_stations"},
            {"table_name": "pollutant_readings"},
        ]

        @contextmanager
        def ok_conn():
            yield mock_conn

        with patch.object(app_config.Config, "DATABASE_URL", "postgresql://user:secretpass@ep-demo.neon.tech/neondb"), \
             patch("database.connection.get_db_connection", side_effect=ok_conn):
            h_ok = self.client.get("/health").get_json()["capabilities"]
            self.assertTrue(h_ok["database_configured"])
            self.assertEqual(h_ok["database_status"], "connected")
            self.assertTrue(h_ok["database_connected"])
            self.assertTrue(h_ok["database_schema_ready"])

            dbh_ok = self.client.get("/api/health/database")
            self.assertEqual(dbh_ok.status_code, 200)
            self.assertEqual(dbh_ok.get_json()["status"], "connected")

    def test_database_pool_config_cleanup_and_timeout_diagnostics(self):
        from contextlib import contextmanager
        from unittest.mock import MagicMock, patch
        from psycopg_pool import ConnectionPool, PoolTimeout
        import config as app_config
        import database.connection as db_conn

        db_conn.close_db_pool()
        try:
            # 1. Connection string normalization (strips quotes, psql/env prefixes, unsupported query keys, adds sslmode)
            self.assertEqual(
                db_conn._normalize_conninfo('  "postgresql://neondb_owner:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb"  '),
                "postgresql://neondb_owner:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
            )
            self.assertEqual(
                db_conn._normalize_conninfo("psql 'postgresql://user:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require&uselibpqcompat=true&pgbouncer=true&schema=public'"),
                "postgresql://user:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
            )
            self.assertEqual(
                db_conn._normalize_conninfo("DATABASE_URL=postgresql://user:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require"),
                "postgresql://user:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
            )

            # Fail-fast validation on truly malformed DSN (no 15s PoolTimeout hang, no secret leak)
            with patch.object(app_config.Config, "DATABASE_URL", "not-a-valid-dsn-secret999"):
                bad_health = db_conn.check_database_health()
                self.assertEqual(bad_health["status"], "configured_unavailable")
                self.assertFalse(bad_health["connected"])
                self.assertIn("invalid DSN format", bad_health["error"])
                self.assertNotIn("secret999", str(bad_health))

            # 2. Pool configuration checks (Neon serverless pre-ping, idle recycle < 300s, >= 10s timeouts, keepalives)
            captured_pool_kwargs = {}
            real_check_connection = ConnectionPool.check_connection

            class DummyPool:
                check_connection = real_check_connection

                def __init__(self, conninfo, **kwargs):
                    captured_pool_kwargs["conninfo"] = conninfo
                    captured_pool_kwargs.update(kwargs)
                    self.active = 0
                    self.max_active = 0
                    self.closed = False

                @contextmanager
                def connection(self):
                    self.active += 1
                    self.max_active = max(self.max_active, self.active)
                    conn = MagicMock()
                    conn.transaction.return_value.__enter__ = lambda _s: None
                    conn.transaction.return_value.__exit__ = lambda _s, *a: False
                    try:
                        yield conn
                    finally:
                        self.active -= 1

                def close(self):
                    self.closed = True

            with patch.object(app_config.Config, "DATABASE_URL", "postgresql://neondb_owner:topsecret99@ep-demo-pooler.us-east-2.aws.neon.tech/neondb"), \
                 patch("psycopg_pool.ConnectionPool", DummyPool):
                pool = db_conn.init_db_pool()
                self.assertEqual(captured_pool_kwargs["min_size"], 0)
                self.assertGreaterEqual(captured_pool_kwargs["max_size"], 2)
                self.assertLessEqual(captured_pool_kwargs["max_size"], 5)
                self.assertGreaterEqual(captured_pool_kwargs["timeout"], 10.0)
                self.assertLessEqual(captured_pool_kwargs["max_idle"], 180.0)
                self.assertLessEqual(captured_pool_kwargs["max_lifetime"], 1800.0)
                self.assertIs(captured_pool_kwargs["check"], real_check_connection)
                self.assertGreaterEqual(captured_pool_kwargs["kwargs"]["connect_timeout"], 10)
                self.assertEqual(captured_pool_kwargs["kwargs"]["keepalives"], 1)

                # 3. Repeated exceptions inside get_db_connection never leak connections
                for _ in range(10):
                    with self.assertRaises(RuntimeError):
                        with db_conn.get_db_connection() as c:
                            c.execute("SELECT 1")
                            raise RuntimeError("simulated query error")
                self.assertEqual(pool.active, 0)
                self.assertEqual(pool.max_active, 1)

                # 4. Fork PID guard rebuilds pool safely after worker fork
                with patch("database.connection.os.getpid", return_value=999999):
                    new_pool = db_conn.init_db_pool()
                    self.assertIsNot(new_pool, pool)
                    self.assertTrue(pool.closed)

            # 5. PoolTimeout resets wedged pool and surfaces sanitized error without leaking credentials
            db_conn.close_db_pool()

            class TimeoutPool:
                check_connection = real_check_connection

                def __init__(self, conninfo, **kwargs):
                    self.closed = False

                @contextmanager
                def connection(self):
                    raise PoolTimeout("couldn't get a connection after 15.00 sec")
                    yield

                def close(self):
                    self.closed = True

            with patch.object(app_config.Config, "DATABASE_URL", "postgresql://neondb_owner:secretpw123@ep-demo-pooler.us-east-2.aws.neon.tech/neondb"), \
                 patch("psycopg_pool.ConnectionPool", TimeoutPool), \
                 patch("psycopg.connect", side_effect=RuntimeError("password authentication failed for user neondb_owner")):
                health = db_conn.check_database_health()
                self.assertEqual(health["status"], "configured_unavailable")
                self.assertFalse(health["connected"])
                self.assertIn("PoolTimeout", health["error"])
                self.assertIn("authentication failed", health["error"])
                self.assertNotIn("secretpw123", str(health))
                self.assertIsNone(db_conn._POOL)
        finally:
            db_conn.close_db_pool()


if __name__ == "__main__":
    unittest.main()
