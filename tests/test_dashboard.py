"""Exercise the real localhost request cycle without a model or external service."""
import json
import threading
import tempfile
from pathlib import Path
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

from run import create_server


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.server = create_server(0, "test-local", review_root=cls.root)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        conn = HTTPConnection(*cls.server.server_address, timeout=15)
        conn.request("GET", "/")
        resp = conn.getresponse()
        cls.page = resp.read().decode()
        cls.state = json.loads(cls.page.split("const state=", 1)[1].split(";\n", 1)[0])
        conn.close()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        cls.temp.cleanup()

    def post(self, data, path="/repair", **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=15)
        try:
            conn.request("POST", path, json.dumps(data),
                         {"X-Run-Token": self.state["token"], **headers})
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw) if resp.status != 403 else None
        finally:
            conn.close()

    def test_rendered_assets(self):
        self.assertIn('id="compare"', self.page)
        for tag in ("/*APP*/", "/*STYLE*/", "/*STATE*/", "/*REVIEW*/"):
            self.assertNotIn(tag, self.page)
        self.assertEqual(self.state["model"], "test-local")

    def test_reject_bad_requests(self):
        valid = {"id": "pagination", "mode": "offline"}
        for headers in ({"X-Run-Token": ""}, {"Host": "wrong"}):
            self.assertEqual(self.post(valid, **headers)[0], 403)
        for data in [[], {"id": "../other"}, {**valid, "mode": "bad"}, {**valid, "limit": True},
                     {**valid, "limit": 7}, {**valid, "junk": "x"*33000},
                     {**valid, "id": "custom", "custom": {"source": "import math"}}]:
            self.assertEqual(self.post(data)[0], 400)

    def test_verified_explanation_hides_final_inputs(self):
        self.assertEqual(self.post({"ref": "stale"}, "/explain")[0], 400)
        with patch("pilot.model.chat", return_value="Model explanation") as chat:
            ref = self.state["runs"][0]["ref"]
            status, result = self.post({"ref": ref}, "/explain")
            self.assertEqual(status, 200)
            self.assertEqual(result["text"], "Model explanation")
            self.assertEqual(self.state["runs"][0]["id"], "tags")
            self.assertIn("count_tags", str(chat.call_args))
            self.assertNotIn("API", str(chat.call_args))

    def test_custom_function_submission(self):
        data = {"id": "custom", "mode": "offline", "limit": 1,
                "custom": {"source": "def fee(x): return x + 5",
                           "checks": [[[8], 3]], "holdout": [[[6], 1]]}}
        status, result = self.post(data)
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "verified")
        self.assertIn("ref", result)

    def test_public_order_preset_is_a_custom_reviewable_repair(self):
        self.assertEqual(list(self.state["presets"]), self.state["practical"])
        preset = self.state["presets"]["orders"]
        self.assertGreater(len(preset["source"]), 2000)
        data = {"id": "custom", "mode": "offline", "limit": 3, "custom": preset}
        status, result = self.post(data)
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "verified")
        self.assertIn("row_region != selected", result["patch"])
        self.assertEqual(len(result["holdout"]), 2)
        status, doc = self.post({"action": "start", "ref": result["ref"]}, "/review")
        self.assertEqual((status, doc["state"]), (200, "pending"))
        self.assertFalse((self.root / "workspace").exists())

    def test_expanded_json_request_budget(self):
        # A wide set of short strings can exceed the original 32 KiB request limit.
        rows = [[[str(i) + "x" * 1500], i] for i in range(24)]
        custom = {"source": "def first(s): return int(s.split('x', 1)[0])",
                  "checks": rows, "holdout": [[["33x"], 33]]}
        data = {"id": "custom", "mode": "offline", "custom": custom}
        self.assertGreater(len(json.dumps(data)), 32768)
        status, result = self.post(data)
        self.assertEqual((status, result["status"]), (200, "clean"))
        custom["source"] += " " * (128 * 1024)
        status, error = self.post(data)
        self.assertEqual(status, 400)
        self.assertIn("128 KiB", error["error"])

    def test_real_comparison_route(self):
        with patch("pilot.model.select", return_value=1):
            status, result = self.post({"id": "pagination", "mode": "compare", "limit": 1})
        self.assertEqual(status, 200)
        self.assertFalse(result["offline"]["patch"])
        self.assertNotIn("ref", result["offline"])
        self.assertEqual(result["ollama"]["model"], "test-local")
        self.assertTrue(result["ollama"]["patch"])

    def test_browser_preserves_decimal_types(self):
        request = {"id": "custom", "mode": "offline",
                   "custom": {"source": "def half(x): return x / 2",
                              "checks": "[[[4],2.0]]", "holdout": "[[[6],3.0]]"}}
        status, result = self.post(request)
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "clean")
        request["custom"]["checks"] = "[[[4],2]]"
        request["custom"]["holdout"] = "[[[6],3]]"
        status, result = self.post(request)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["steps"][0]["source"].strip(), "def half(x): return x // 2")

    def test_api_never_accepts_browser_only_approval(self):
        token = self.state["runs"][0]["ref"]
        start = {"action": "start", "ref": token}
        self.assertEqual(self.post(start, "/review", **{"X-Run-Token": ""})[0], 403)
        result, doc = self.post(start, "/review")
        self.assertEqual(result, 200)
        self.assertEqual(doc["state"], "pending")
        body = {"action": "apply", "actor": "Test developer", "id": doc["id"],
                "tag": doc["tag"], "reviewed": True, "fingerprint": doc["fingerprint"]}
        with patch("pilot.approval.desktop_vote", return_value=False) as vote:
            self.assertEqual(self.post({**body, "approved": True}, "/review")[0], 400)
            vote.assert_not_called()
            status, result = self.post(body, "/review")
            self.assertEqual(status, 200)
            vote.assert_called_once()
            self.assertEqual(result["state"], "pending")
            self.assertEqual(self.post(body, "/review")[0], 400)
        self.assertFalse((self.root / "workspace").exists())

    def test_no_release_for_failed_case(self):
        _, result = self.post({"id": "access", "mode": "offline"})
        self.assertNotIn("ref", result)
        self.assertEqual(self.post({"action":"start", "ref":None}, "/review")[0], 400)

    def test_generation_pipeline_requires_review_and_hides_holdout(self):
        payload = {"id":"custom", "mode":"generate", "limit":1, "custom":{
            "goal":"Convert hours to minutes.", "source":"def duration(h): return h",
            "checks":[[[2],120]], "holdout":[[[9],540]]}}
        response = {"source":"def duration(h): return h * 60", "reason":"Convert units."}
        with patch("pilot.model.chat", return_value=json.dumps(response)) as chat:
            code, result = self.post(payload)
        self.assertEqual(code, 200)
        self.assertEqual(result["status"], "verified")
        self.assertIn("Convert hours", str(chat.call_args))
        self.assertNotIn("540", str(chat.call_args))
        status, doc = self.post({"action":"start","ref":result["ref"]}, "/review")
        self.assertEqual(status, 200)
        self.assertEqual(doc["state"], "pending")
        self.assertIn("Convert units", doc["rationale"])
        self.assertFalse((self.root/"workspace").exists())
        with patch("pilot.model.chat", return_value="bad response"):
            status, invalid = self.post(payload)
        self.assertEqual(status, 200)
        self.assertEqual(invalid["status"], "unresolved")
        self.assertNotIn("ref", invalid)
        self.assertFalse(invalid["patch"])

    def test_invalid_task_never_contacts_ollama(self):
        custom = {"goal":"x"*601,"source":"def f(x): return x", "checks":[[[0],1]], "holdout":[[[1],2]]}
        with patch("pilot.model.chat", side_effect=AssertionError):
            status, _ = self.post({"id":"custom","mode":"generate","custom":custom})
        self.assertEqual(status, 400)
