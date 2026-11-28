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
        with routes._RATE_LIMIT_LOCK:
            routes._RATE_LIMIT_BUCKETS.clear()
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

        def fake_create(**kwargs):
            captured_calls.append(kwargs)
            return SimpleNamespace(output_text="Mocked Gemini natural reply.")

        fake_client = MagicMock()
        fake_client.interactions.create.side_effect = fake_create

        with patch.object(app_config.Config, "GEMINI_API_KEY", "test-secret-key-not-real"), \
             patch("google.genai.Client", return_value=fake_client):
            # Greeting should NOT inject AQI telemetry JSON
            r1 = self.client.post("/api/assistant/chat", json={"prompt": "Hi, how are you?", "city": "pune"})
            self.assertEqual(r1.status_code, 200)
            b1 = r1.get_json()
            self.assertEqual(b1["mode"], "gemini")
            self.assertFalse(b1["context_injected"])
            self.assertEqual(b1["reply"], "Mocked Gemini natural reply.")
            self.assertNotIn("Context JSON", captured_calls[0]["input"][-1]["content"][0]["text"])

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
            steps = captured_calls[2]["input"]
            self.assertEqual(len(steps), 3)
            self.assertEqual(steps[0]["type"], "user_input")
            self.assertEqual(steps[1]["type"], "model_output")
            self.assertEqual(steps[2]["type"], "user_input")
            self.assertIn("Mumbai", steps[2]["content"][0]["text"])

    def test_copilot_gemini_error_states_not_masked(self):
        from unittest.mock import MagicMock, patch
        import httpx
        import config as app_config

        fake_client = MagicMock()
        fake_client.interactions.create.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED rate limit exceeded for key test-secret-xyz")

        with patch.object(app_config.Config, "GEMINI_API_KEY", "test-secret-xyz"), \
             patch("google.genai.Client", return_value=fake_client):
            res = self.client.post("/api/assistant/chat", json={"prompt": "Hi, how are you?"})
            self.assertEqual(res.status_code, 429)
            body = res.get_json()
            self.assertEqual(body["mode"], "error")
            self.assertEqual(body["error_code"], "rate_limit")
            self.assertNotIn("test-secret-xyz", body["error"])
            self.assertNotIn("AQI Summary", body["error"])

        fake_client.interactions.create.side_effect = httpx.ReadTimeout("timed out")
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

        def fake_create(**kwargs):
            captured.append(kwargs)
            return SimpleNamespace(output_text=f"Gemini reply #{len(captured)}")

        fake_client = MagicMock()
        fake_client.interactions.create.side_effect = fake_create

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
                self.assertNotIn("Context JSON", captured[-1]["input"][-1]["content"][0]["text"])

            for text in env_prompts:
                res = self.client.post("/api/assistant/chat", json={"message": text, "city": "Pune", "standard": "in"})
                self.assertEqual(res.status_code, 200)
                body = res.get_json()
                self.assertTrue(body["success"])
                self.assertTrue(body["context_injected"])
                self.assertIn("Pune", captured[-1]["input"][-1]["content"][0]["text"])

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
            self.assertEqual(len(captured[-1]["input"]), 3)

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
        # Invalid API key
        fake_client.interactions.create.side_effect = RuntimeError("401 API_KEY_INVALID for key super-secret-key")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "auth_error")
            self.assertNotIn("super-secret-key", r.get_json()["error"])

        # Unsupported model (never silently substituted)
        fake_client.interactions.create.side_effect = RuntimeError("404 model 'bad-model-x' not found")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch.object(app_config.Config, "GEMINI_MODEL", "bad-model-x"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "model_unavailable")
            self.assertIn("bad-model-x", r.get_json()["error"])

        # Network unavailable
        fake_client.interactions.create.side_effect = httpx.ConnectError("network unreachable")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "upstream_error")

        # Malformed provider response
        fake_client.interactions.create.side_effect = None
        fake_client.interactions.create.return_value = SimpleNamespace(output_text="   ")
        with patch.object(app_config.Config, "GEMINI_API_KEY", "super-secret-key"), \
             patch("google.genai.Client", return_value=fake_client):
            r = self.client.post("/api/assistant/chat", json={"message": "Hi"})
            self.assertEqual(r.status_code, 502)
            self.assertEqual(r.get_json()["error_code"], "malformed_response")

        # Vertex AI clean isolation vs conflicting credentials check
        fake_client.interactions.create.return_value = SimpleNamespace(output_text="Vertex reply")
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


if __name__ == "__main__":
    unittest.main()
