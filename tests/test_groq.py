"""Cloud tests use a private temporary directory, fake credentials and no live service."""
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from pilot import engine, groq, model
from run import create_server, main, render


DUMMY = "gsk_" + "fixture" * 6
CLOUD = {"provider": "groq", "cloud_model": groq.MODELS[0], "cloud_consent": True}
CASE = {"source": "def average(values):\n    return sum(values)",
        "goal": "Calculate the mean as a float.",
        "checks": [[[[3, 4]], 3.5], [[[2]], 2.0]], "holdout": [[[[37, 89]], 63.0]]}
MEAN = "def average(values):\n    return sum(values) / len(values)"
REVISION = "def average(values):\n    size = len(values)\n    return sum(values) / size"


def draft(source=MEAN, **fields):
    return json.dumps(dict(source=source, reason="Divide by the count.", **fields))


class GroqTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = self.root / ".env"
        self.env.write_text('GROQ_API_KEY="' + DUMMY + '"\n', encoding="utf-8-sig")
        self.patching(patch.object(groq, "ROOT", self.root))
        self.patching(patch.dict(os.environ, {"GROQ_API_KEY": ""}))
        self.https = self.patching(patch("pilot.groq.http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.getheader.return_value = None
        self.respond(draft())
        self.cloud = groq.target(CLOUD, "local")

    def patching(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def respond(self, content, finish="stop", **fields):
        choice = {"finish_reason": finish, "message": {"content": content, **fields}}
        self.response.read.return_value = json.dumps({"choices": [choice]}).encode()

    def request_body(self):
        method, url, raw, headers = self.conn.request.call_args.args
        self.assertEqual((method, url), ("POST", "/openai/v1/chat/completions"))
        self.assertEqual(self.https.call_args.args, ("api.groq.com",))
        self.assertEqual(headers["Authorization"], "Bearer " + DUMMY)
        self.assertTrue(self.https.call_args.kwargs["context"].check_hostname)
        self.assertNotIn(DUMMY, raw.decode())
        self.assertNotIn("37, 89", raw.decode())
        self.assertNotIn("63.0", raw.decode())
        return json.loads(raw)

    def repair(self, limit=1):
        return engine.repair("custom", "generate", limit, self.cloud, custom=CASE)

    def test_credential_loading_is_lazy_and_private(self):
        self.assertEqual(groq._key(), DUMMY)
        for invalid in ["", "GROQ_API_KEY=", "GROQ_API_KEY=placeholder",
                        "GROQ_API_KEY=" + DUMMY + "\nGROQ_API_KEY=" + DUMMY]:
            self.env.write_text(invalid, encoding="utf-8")
            with self.assertRaises(groq.GroqError) as error:
                groq.check_access(self.cloud)
            self.assertNotIn(DUMMY, str(error.exception))
        self.env.unlink()
        os.environ["GROQ_API_KEY"] = DUMMY
        self.assertEqual(groq._key(), DUMMY)
        self.assertNotIn("GROQ_API_KEY", groq.worker_env())
        self.https.assert_not_called()

    def test_cloud_requires_model_and_exact_consent(self):
        for altered in ({"cloud_consent": "true"}, {"cloud_consent": 1},
                        {"cloud_consent": False}, {"provider": "ollama"},
                        {"cloud_model": "https://example.org"}, {"provider": "remote"}):
            with self.assertRaises(ValueError):
                groq.target({**CLOUD, **altered}, "local")
        with self.assertRaises(ValueError):
            engine.repair("custom", "models", custom=CASE)
        with self.assertRaises(ValueError):
            engine.repair("pagination", "offline", model_name=self.cloud)
        self.https.assert_not_called()

    def test_keys_and_cloud_never_needed_locally(self):
        with patch.object(groq, "_key", side_effect=AssertionError):
            engine.repair("pagination")
            with patch("pilot.model.build_opener") as local:
                with patch("pilot.model.json.load", return_value={"message": {"content": draft()}}):
                    result = engine.repair("custom", "generate", 1, groq.MODELS[0], custom=CASE)
                self.assertEqual(result["provider"], "ollama")
                self.assertIn("127.0.0.1", local.return_value.open.call_args.args[0].full_url)
        self.https.assert_not_called()

    def test_visible_only_generation_and_report(self):
        result = self.repair()
        self.assertEqual(result["provider"], "groq")
        self.assertIn(groq.MODELS[0], result["model"])
        self.assertEqual(result["status"], "verified")
        data = self.request_body()
        self.assertTrue(data["response_format"]["json_schema"]["strict"])
        self.assertNotIn("tools", data)
        self.assertIn("mean as a float", str(data))
        self.assertNotIn(DUMMY, render([result]))
        self.assertNotIn(DUMMY, json.dumps(result))
        self.conn.close.assert_called_once()

    def test_unsafe_drafts_and_self_approval_are_blocked(self):
        for bad in [draft(approved=True), draft("def average(values): return open('file')"),
                    draft("def other(values): return 0"), "oops"]:
            self.respond(bad)
            result = self.repair()
            self.assertEqual(result["status"], "unresolved")
            self.assertFalse(result["patch"])
            self.assertIn("error", result["steps"][0])

    def test_holdout_stops_cloud_calls(self):
        self.respond(draft("def average(values): return 3.5 if len(values)==2 else 2.0"))
        result = self.repair(6)
        self.assertEqual(result["status"], "rejected")
        self.assertFalse(result["patch"])
        self.conn.request.assert_called_once()
        self.request_body()

    def test_rate_limit_auth_timeout_redirect_and_malformed_replies(self):
        self.response.read.return_value = DUMMY.encode()
        for status in (301, 307, 400, 401, 403, 404, 413, 422, 429, 500, 503, 200):
            self.response.status = status
            self.response.getheader.return_value = "12" if status == 429 else DUMMY
            with self.assertRaises(groq.GroqError) as error:
                groq.check_access(self.cloud)
            self.assertNotIn(DUMMY, str(error.exception))
            if status == 429:
                self.assertIn("12 seconds", str(error.exception))
            self.conn.request.assert_called_once()
            self.conn.request.reset_mock()
        for error in (TimeoutError(DUMMY), OSError(DUMMY)):
            self.conn.request.side_effect = error
            with self.assertRaises(groq.GroqError) as exc:
                groq.check_access(self.cloud)
            self.assertNotIn(DUMMY, str(exc.exception))

    def test_no_cloud_retry_or_silent_substitution_after_auth_error(self):
        self.response.status = 401
        with patch("pilot.model.build_opener", side_effect=AssertionError), self.assertRaises(groq.GroqError):
            self.repair(6)
        self.conn.request.assert_called_once()

    def test_model_list_check_cannot_send_user_input(self):
        self.response.read.return_value = json.dumps({"data": [{"id": self.cloud.name}]}).encode()
        self.assertTrue(groq.check_access(self.cloud)["ready"])
        self.assertEqual(self.conn.request.call_args.args, ("GET", "/openai/v1/models"))
        with self.assertRaises(groq.GroqError):
            groq.check_access(groq.Groq(groq.MODELS[1]))

    def test_refuse_key_in_prompt_and_untrusted_response(self):
        with self.assertRaises(groq.GroqError):
            model.generate(CASE["source"], [], DUMMY, self.cloud)
        self.https.assert_not_called()
        for content, finish in ((DUMMY, "stop"), (draft(), "length"), ("", "stop")):
            self.respond(content, finish)
            with self.assertRaises(groq.GroqError):
                model.generate(CASE["source"], [], CASE["goal"], self.cloud)
        self.respond(draft(), tool_calls=[{"name": "apply"}])
        with self.assertRaises(groq.GroqError):
            self.repair()

    def test_ranking_and_explanation(self):
        self.respond('{"choice":"2"}')
        r = engine.repair("pagination", "compare", 3, self.cloud)
        self.assertEqual(r["groq"]["status"], "verified")
        self.assertEqual(r["groq"]["patch"], r["offline"]["patch"])
        self.assertNotIn("page_count(14, 7)", str(self.request_body()))
        self.respond("Fix the extra page.")
        self.assertEqual(model.explain_patch(r["groq"], self.cloud), "Fix the extra page.")
        self.assertNotIn("page_count(14, 7)", str(self.request_body()))
        self.respond('{"choice":"2","approve":true}')
        with self.assertRaises(groq.ModelError):
            engine.repair("pagination", "ollama", 1, self.cloud)

    def test_comparison_preserves_each_side_on_failure(self):
        with patch("pilot.model.build_opener"), patch("pilot.model.json.load",
                return_value={"message": {"content": draft(REVISION)}}):
            self.response.status = 429
            data = engine.repair("custom", "models", 1, self.cloud, custom=CASE)
        self.assertIsNone(data["groq"])
        self.assertIn("rate limit", data["errors"]["groq"])
        self.assertEqual(data["local"]["status"], "verified")
        self.assertNotIn("size = len", str(self.request_body()))
        self.response.status = 200
        with patch("pilot.model.build_opener", side_effect=OSError):
            data = engine.repair("custom", "models", 1, self.cloud, custom=CASE)
        self.assertIsNone(data["local"])
        self.assertEqual(data["groq"]["status"], "verified")

    def test_cli_needs_both_flags(self):
        base = ["run.py", "--case", "pagination", "--mode", "generate"]
        for flags in [["--allow-cloud"], ["--groq-model", self.cloud.name]]:
            with patch.object(sys, "argv", base + flags), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main()
        self.https.assert_not_called()
        path = self.root / "input.json"
        path.write_text(json.dumps(CASE), encoding="utf-8")
        with patch.object(sys, "argv", ["run.py", "--custom", str(path), "--mode", "generate",
                                      "--groq-model", self.cloud.name, "--allow-cloud"]), redirect_stdout(io.StringIO()) as log:
            main()
        self.assertIn("verified 1/1", log.getvalue())
        self.assertNotIn(DUMMY, log.getvalue())

    def test_http_comparison_revision_and_final_gate(self):
        server = create_server(0, "local-test", review_root=self.root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 4)
        self.addCleanup(server.shutdown)

        def call(path, data=None, token=""):
            client = HTTPConnection(*server.server_address, timeout=20)
            try:
                client.request("GET" if data is None else "POST", path,
                               None if data is None else json.dumps(data), {"X-Run-Token": token})
                resp = client.getresponse()
                text = resp.read().decode()
                self.assertNotIn(DUMMY, text)
                return resp.status, text
            finally:
                client.close()

        page = call("/")[1]
        token = json.loads(page.split("const state=")[1].split(";\n", 1)[0])["token"]

        def post(path, data, status=200):
            code, text = call(path, data, token)
            self.assertEqual(code, status, text[:200])
            return json.loads(text)

        payload = dict(CLOUD, id="custom", mode="models", limit=1, custom=CASE)
        self.assertEqual(call("/groq-check", CLOUD)[0], 403)
        post("/groq-check", {"provider":"groq"}, 400)
        post("/repair", {**payload, "cloud_consent":False}, 400)
        self.https.assert_not_called()
        with patch("pilot.model.build_opener"), patch("pilot.model.json.load",
                return_value={"message":{"content":draft(REVISION)}}):
            data = post("/repair", payload)
        self.assertNotIn("size = len", str(self.request_body()))
        self.assertNotEqual(data["local"]["ref"], data["groq"]["ref"])
        doc = post("/review", {"action":"start", "ref":data["groq"]["ref"]})
        self.assertEqual(doc["state"], "pending")
        self.assertIn("Groq", doc["author"])
        self.assertNotIn("size = len", doc["candidate"])

        def action(doc, name, status=200, **fields):
            return post("/review", dict(id=doc["id"], tag=doc["tag"], action=name,
                                        actor="Test reviewer", **fields), status)
        with patch("pilot.approval.desktop_vote", return_value=False) as vote:
            action(doc, "rewrite", 400, **CLOUD)
            changed = action(doc, "request", note="Use an explicit size variable.")
            action(changed, "rewrite", 400, **{**CLOUD, "cloud_consent":False})
            self.respond(draft(REVISION))
            new = action(changed, "rewrite", **CLOUD)
            self.assertIn("explicit size", str(self.request_body()))
            self.assertEqual(new["revision"], 2)
            self.assertEqual(new["state"], "pending")
            self.assertNotEqual(doc["fingerprint"], new["fingerprint"])
            action(doc, "apply", 400, reviewed=True, fingerprint=doc["fingerprint"])
            action(new, "apply", 400, reviewed=True, fingerprint=new["fingerprint"], **CLOUD)
            vote.assert_not_called()
            cancelled = action(new, "apply", reviewed=True, fingerprint=new["fingerprint"])
            self.assertEqual(cancelled["state"], "pending")
            vote.assert_called_once()
        self.assertFalse((self.root/"workspace").exists())
