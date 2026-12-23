"""Project regressions use disposable copies. Never drive a real desktop decision."""
import json
from http.client import HTTPConnection
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from pilot import approval, projects
from pilot.reviews import Reviews
from run import create_server


def write(folder, files):
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode("utf-8"))


def simple():
    return {"rules.py": "def sale(n):\r\n    return n + 5\r\n",
            "display.py": "import rules as active\n\ndef price(n):\n    return active.sale(n)\n",
            "test_price.py": "from display import price as total\n\ndef test_new():\n    assert total(10) == 5\n",
            "test_holdout.py": "from display import price\n\ndef test_again():\n    assert price(6) == 1\n"}


class ProjectCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "workspace" / "projects" / "sample"

    def run_local(self, files, action="repair"):
        write(self.folder, files)
        return projects.inspect(self.root, "sample", action)


class ProjectTests(ProjectCase):
    def test_demo_scan_and_full_repair(self):
        scan, record = projects.inspect(self.root, projects.DEMO)
        self.assertIsNone(record)
        self.assertEqual((scan["status"], len(scan["files"]), scan["tests"]), ("failing", 6, 8))
        self.assertEqual(scan["dependencies"]["shop.checkout.receipt"],
                         ["shop.discounts.member_price", "shop.delivery.delivery_fee"])
        self.assertEqual(sum(not r["ok"] for r in scan["visible"]), 3)
        self.assertEqual(scan["final"], [])
        info, doc = projects.inspect(self.root, projects.DEMO, "repair", expected=scan["version"])
        self.assertEqual(info["status"], "verified")
        self.assertEqual(doc["changed"], ["shop/delivery.py", "shop/discounts.py"])
        self.assertTrue(doc["evidence"]["passed"])
        self.assertEqual(len(info["final"]), 3)
        # Compare all member/guest baskets from 0 through 100 dollars to an independent rule.
        from pilot.project_tests import Frame, ProjectSuite
        programs = ProjectSuite(doc["candidate"]).programs
        for cents in range(10001):
            for member in (True, False):
                session = dict(steps=50000, loops=2048, stack=[], calls=0, functions=programs, trace=[])
                items = cents - 200 * int(member and cents >= 2500)
                delivery = 450 * int(cents < 5000)
                expected = dict(items=items, delivery=delivery, total=items+delivery)
                actual = Frame(programs["shop.checkout.receipt"], (cents, member), session).run()
                self.assertEqual(actual, expected, (cents, member))
        self.assertFalse((self.root/"workspace").exists())

    def test_module_alias_and_plain_assert_with_crlf(self):
        info, doc = self.run_local(simple())
        self.assertEqual(info["status"], "verified", info)
        self.assertIn("n - 5\r\n", doc["candidate"]["rules.py"])
        self.assertEqual(doc["changed"], ["rules.py"])
        self.assertEqual(info["visible"][0]["trace"], ["display.price", "rules.sale"])
        self.assertEqual(projects.workspace(self.root, "sample"), simple())

    def test_interacting_changes_with_no_single_improvement(self):
        files = {"a.py":"def inc(x): return x - 1\n", "b.py":"def up(y): return y - 2\n",
                 "app.py":"from a import inc\nfrom b import up\ndef pair(x): return [inc(x), up(x)]\n",
                 "test_pair.py":"from app import pair\ndef test_two(): assert pair(4) == [5,6]\n",
                 "test_holdout_extra.py":"from app import pair\ndef test_more(): assert pair(0) == [1,2]\n"}
        info, doc = self.run_local(files)
        self.assertEqual(info["status"], "verified", info)
        self.assertEqual(doc["changed"], ["a.py", "b.py"])

    def test_adapt_assertions_and_reserve_passing_regression(self):
        info, record = self.run_local({"checks.py":"def ok(x): return x > 0\n",
            "test_logic.py":"from checks import ok\nfrom unittest import TestCase\n"
            "class TestRule(TestCase):\n    def test_zero(self): self.assertTrue(ok(0))\n"
            "    def test_negative(self): self.assertFalse(ok(-5))\n"})
        self.assertEqual(info["status"], "verified", info)
        self.assertEqual(record["reserved"], "passing")
        self.assertIn("test_negative", record["evidence"]["final"][0]["call"])

    def test_veto_has_no_review_record(self):
        files = simple()
        files["test_holdout.py"] = files["test_holdout.py"].replace("== 1", "== 11")
        info, doc = self.run_local(files)
        self.assertEqual(info["status"], "rejected")
        self.assertFalse(info["final"][0]["ok"])
        self.assertIsNone(doc)

    def test_no_holdout_blocks_approval(self):
        files = simple()
        del files["test_holdout.py"]
        info, doc = self.run_local(files)
        self.assertEqual(info["status"], "blocked")
        self.assertIn("test_holdout", info["message"])
        self.assertIsNone(doc)

    def test_no_tests_or_unsupported_tests_never_give_green_results(self):
        files = {"tool.py":"def f(x): return x\n"}
        self.assertEqual(self.run_local(files)[0]["status"], "blocked")
        for body in ("def test_n(x): assert f(x) == 2", "def test_n(): pass",
                     "@skip\ndef test_n(): assert f(1)", "def test_n(): assert True",
                     "import os\ndef test_n(): assert f(1)", "def test_n(): assert f(2) =="):
            with self.subTest(body=body):
                files["test_n.py"] = "from tool import f\n" + body + "\n"
                info, doc = self.run_local(files)
                self.assertEqual(info["status"], "blocked")
                self.assertIsNone(doc)

    def test_unknown_import_top_level_and_module_code_blocked(self):
        marker = self.root / "must-never-exist"
        for payload in ["import os\n", f"open({str(marker)!r}, 'w')\n",
                        "from secret import data\n", "raise Exception()\n",
                        "def extra(x): return x.__class__\n"]:
            files = simple()
            files["display.py"] += payload
            info, record = self.run_local(files)
            self.assertEqual(info["status"], "blocked")
            self.assertIsNone(record)
            self.assertFalse(marker.exists())

    def test_recursion_and_wrong_return_type_are_not_success(self):
        for source in ["def sale(n): return sale(n)", "def sale(n): return True"]:
            files = {"rules.py":source, "test_entry.py":"from rules import sale\ndef test_value(): assert sale(2) == 1"}
            info, _ = self.run_local(files, "scan")
            self.assertEqual(info["status"], "failing")

    def test_local_model_never_receives_holdouts(self):
        files = simple()
        files["test_holdout.py"] = files["test_holdout.py"].replace("test_again", "test_private_mark").replace("6) == 1", "77413) == 77408")
        write(self.folder, files)
        with patch("pilot.model.chat", return_value='{"first":"0"}') as rank:
            info, doc = projects.inspect(self.root, "sample", "repair", "test-local")
        self.assertEqual(info["status"], "verified")
        self.assertIsNotNone(doc)
        for secret in ("private_mark", "77413", "77408"):
            self.assertNotIn(secret, str(rank.call_args))
        with patch("pilot.model.chat", return_value='{"first":"999"}'), self.assertRaises(projects.model.ModelError):
            projects.inspect(self.root, "sample", "repair", "test-local")

    def test_traversal_limits_and_ignored_data(self):
        for name in ("..", "", "/x", "C:", r"test\bad", "x/../x", "NUL", "name.py", None, 42):
            with self.assertRaises(ValueError):
                projects.snapshot(self.root, name)
        for name in ("../main.py", "/main.py", "x/.env", "x.py/other.py", r"a\b.py", "COM1.py"):
            with self.assertRaises(ValueError):
                approval.project_relative(name)
        write(self.folder, {**simple(), ".env":"private", ".venv/f.py":"not python", ".git/tool.py":"hidden",
                            "notes.txt":"private", "__pycache__/bad.py":"ignored"})
        self.assertEqual(projects.workspace(self.root, "sample"), simple())
        write(self.folder, {"wide.py":"x"*32769})
        with self.assertRaises(ValueError):
            projects.snapshot(self.root, "sample")

    def test_linked_files_rejected(self):
        write(self.folder, simple())
        (self.folder/"other.py").hardlink_to(self.folder/"rules.py")
        with self.assertRaises(ValueError):
            projects.snapshot(self.root, "sample")

    def test_shared_settings_are_read_only(self):
        files = simple()
        files["settings.py"] = "DISCOUNT = 5\n"
        files["rules.py"] = "from settings import DISCOUNT as amount\n\ndef sale(n): return n + amount\n"
        info, doc = self.run_local(files)
        self.assertEqual(info["status"], "verified", info)
        self.assertEqual(doc["candidate"]["settings.py"], "DISCOUNT = 5\n")
        files["rules.py"] = "import settings\n\ndef sale(n): return n + settings.DISCOUNT\n"
        self.assertEqual(self.run_local(files)[0]["status"], "verified")

    def test_cycle_is_blocked_and_inventory_is_retained(self):
        files = simple()
        files["rules.py"] = "from display import price\n"+files["rules.py"]
        report, doc = self.run_local(files)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("cycle", report["message"])
        self.assertIsNone(doc)
        self.assertEqual(len(report["files"]), 4)
        self.assertTrue(all(item["symbols"] for item in report["files"]))

    def test_scan_reports_all_syntax_errors(self):
        files = {**simple(), "bad.py":"def oops(a", "broken.py":"class Service("}
        report, doc = self.run_local(files)
        self.assertEqual(report["status"], "blocked")
        self.assertIsNone(doc)
        self.assertEqual(len(report["findings"]), 2)
        self.assertEqual(len(report["files"]), 6)

    def test_oversized_project_is_blocked(self):
        write(self.folder, {f"mod{i}.py":"" for i in range(61)})
        with self.assertRaisesRegex(ValueError, "60 Python"):
            projects.snapshot(self.root, "sample")

    def test_scan_invalidated_on_new_file(self):
        scan, _ = self.run_local(simple(), "scan")
        write(self.folder, {"extra.py":""})
        with self.assertRaisesRegex(ValueError, "changed"):
            projects.inspect(self.root, "sample", "repair", expected=scan["version"])


class ProjectApproval(ProjectCase):
    @classmethod
    def setUpClass(cls):
        # Tests always use the packaged version, even after a developer has approved a demo.
        with tempfile.TemporaryDirectory() as tmp:
            _, cls.fixture = projects.inspect(Path(tmp), projects.DEMO, "repair")

    def start(self, demo=False):
        self.service = Reviews(self.root)
        self.record = dict(self.fixture, ref="test-reference")
        if not demo:
            self.record.update(project="sample", creates=False)
            write(self.folder, self.record["sources"])
        self.recent = {"test-reference": (self.record, None)}
        doc = self.service.dispatch(dict(action="start", ref="test-reference"), self.recent)
        self.assertEqual(doc["state"], "pending")
        self.assertNotIn("sources", doc)
        self.assertNotIn("before", doc)
        self.assertNotIn("after", doc)
        self.assertIn("shop/delivery.py", doc["diff"])
        return doc

    @staticmethod
    def decide(doc, action="apply"):
        return dict(action=action, id=doc["id"], tag=doc["tag"], actor="Developer",
                    reviewed=True, fingerprint=doc["fingerprint"])

    def test_cancel_and_stale_browser_votes(self):
        doc = self.start()
        with patch("pilot.approval.project_vote", return_value=False) as vote:
            for extra in (dict(approved=True), dict(reviewed=False), dict(fingerprint="wrong")):
                with self.assertRaises(ValueError):
                    self.service.dispatch({**self.decide(doc), **extra}, {})
            vote.assert_not_called()
            update = self.service.dispatch(self.decide(doc), {})
            self.assertEqual(update["state"], "pending")
            vote.assert_called_once()
            with self.assertRaises(ValueError):
                self.service.dispatch(self.decide(doc), {})
        self.assertEqual(projects.workspace(self.root,"sample"), self.record["sources"])

    def test_existing_project_apply_rollback_and_native_demo_parity(self):
        doc = self.start()
        def native(ok):
            # Native execution is limited to this repository's reviewed public fixture.
            script = ("import sys,unittest;sys.path.insert(0,'.');"
                      "suite=unittest.defaultTestLoader.discover('tests');"
                      "r=unittest.TextTestRunner().run(suite);print(r.testsRun,len(r.failures),len(r.errors))")
            result = subprocess.run([sys.executable,"-I","-B","-S","-c",script],cwd=self.folder,
                                    capture_output=True,text=True,timeout=10,check=True)
            self.assertEqual(result.stdout.strip(), "8 0 0" if ok else "8 6 0")
        native(False)
        with patch("pilot.approval.project_vote", side_effect=[True, False, True]) as vote:
            applied = self.service.dispatch(self.decide(doc), {})
            self.assertEqual(applied["state"], "applied")
            native(True)
            self.assertEqual(projects.workspace(self.root, "sample"), self.record["candidate"])
            paused = self.service.dispatch(self.decide(applied, "rollback"), {})
            self.assertEqual(paused["state"], "applied")
            rolled = self.service.dispatch(self.decide(paused, "rollback"), {})
            self.assertEqual(rolled["state"], "rolled_back")
            self.assertEqual(vote.call_count, 3)
        self.assertEqual(projects.workspace(self.root,"sample"), self.record["sources"])

    def test_demo_creates_only_with_approval_then_removes_exact_copies(self):
        doc = self.start(True)
        self.assertFalse((self.root / "workspace").exists())
        self.assertEqual(len(doc["targets"]), 6)
        with patch("pilot.approval.project_vote", return_value=True):
            applied = self.service.dispatch(self.decide(doc), {})
            self.assertEqual(applied["state"], "applied")
            self.assertEqual(projects.inspect(self.root, projects.DEMO)[0]["status"], "clean")
            rolled = self.service.dispatch(self.decide(applied, "rollback"), {})
        self.assertEqual(rolled["state"], "rolled_back")
        self.assertFalse(projects.workspace(self.root, projects.DEMO))

    def test_test_file_drift_blocks_apply(self):
        doc = self.start()
        write(self.folder, {"tests/test_checkout.py":"# testing changed"})
        with patch("pilot.approval.project_vote") as vote:
            result = self.service.dispatch(self.decide(doc), {})
            self.assertEqual(result["state"], "conflict")
            vote.assert_not_called()

    def test_changed_while_deciding(self):
        doc = self.start()
        def modified(*args):
            write(self.folder, {"shop/checkout.py":"# changed"})
            return True
        with patch("pilot.approval.project_vote", side_effect=modified):
            result = self.service.dispatch(self.decide(doc), {})
            self.assertEqual(result["state"], "conflict")
        self.assertEqual((self.folder/"shop/delivery.py").read_text(), self.record["sources"]["shop/delivery.py"])

    def test_failure_restores_only_own_writes(self):
        doc = self.start()
        original = approval._project_replace
        def write_one(root, name, path, before, after):
            if path.endswith("discounts.py"):
                raise OSError("simulated second write failure")
            original(root, name, path, before, after)
        with patch("pilot.approval.project_vote", return_value=True), patch(
                "pilot.approval._project_replace", side_effect=write_one):
            result = self.service.dispatch(self.decide(doc), {})
        self.assertEqual(result["state"], "failed")
        self.assertEqual(projects.workspace(self.root,"sample"), self.record["sources"])

    def test_concurrent_changes_survive_partial_failure(self):
        doc = self.start()
        original = approval._project_replace
        def interrupted(root, name, path, before, after):
            if path.endswith("discounts.py"):
                write(self.folder, {"shop/delivery.py":"# another editor"})
                raise OSError("second file busy")
            original(root, name, path, before, after)
        with patch("pilot.approval.project_vote", return_value=True), patch(
                "pilot.approval._project_replace", side_effect=interrupted):
            result = self.service.dispatch(self.decide(doc), {})
        self.assertEqual(result["state"], "conflict")
        self.assertEqual((self.folder/"shop/delivery.py").read_text(), "# another editor")

    def test_failed_post_write_check_restores_both(self):
        doc = self.start()
        with patch("pilot.approval.project_vote", return_value=True), patch(
                "pilot.projects.worker", side_effect=[doc["evidence"], ValueError("retest")]):
            result = self.service.dispatch(self.decide(doc), {})
        self.assertEqual(result["state"], "failed")
        self.assertEqual(projects.workspace(self.root,"sample"), self.record["sources"])

    def test_request_and_reject_cannot_grant_project_approval(self):
        doc = self.start()
        for action in ("request","reject"):
            doc = self.service.dispatch(dict(id=doc["id"],tag=doc["tag"],action=action,
                actor="Reviewer",note="Recheck threshold"), {})
            with patch("pilot.approval.project_vote") as vote, self.assertRaises(ValueError):
                self.service.dispatch(self.decide(doc), {})
            vote.assert_not_called()
        self.assertEqual(projects.workspace(self.root,"sample"), self.record["sources"])

    def test_changed_after_application_blocks_rollback(self):
        doc = self.start()
        with patch("pilot.approval.project_vote",return_value=True) as vote:
            applied = self.service.dispatch(self.decide(doc), {})
            write(self.folder, {"shop/checkout.py":"# developer update"})
            result = self.service.dispatch(self.decide(applied,"rollback"), {})
        self.assertEqual(result["state"], "conflict")
        self.assertEqual(vote.call_count, 1)
        self.assertEqual((self.folder/"shop/checkout.py").read_text(), "# developer update")

    def test_crash_during_set_never_resumes_writing(self):
        doc = self.start()
        with self.service.transaction() as db:
            pending = self.service.latest(db,doc["id"])
            pending["state"] = "applying"
            self.service.save(db,pending,"Simulated interruption")
        write(self.folder, {"shop/delivery.py":self.record["candidate"]["shop/delivery.py"]})
        with patch("pilot.approval.project_vote") as vote:
            found = Reviews(self.root).dispatch(dict(action="read",id=doc["id"]),{})
            self.assertEqual(found["state"], "conflict")
            vote.assert_not_called()
        self.assertEqual((self.folder/"shop/discounts.py").read_text(), self.record["sources"]["shop/discounts.py"])

    def test_vote_payload_lists_every_changed_target_and_fingerprint(self):
        doc = self.start()
        with patch("pilot.approval._ask", return_value=False) as ask:
            self.service.dispatch(self.decide(doc), {})
        payload = ask.call_args.args[1]
        for path in doc["changed"]:
            self.assertIn(path, payload["diff"])
            self.assertIn(approval.digest(self.record["candidate"][path]), payload["diff"])
        self.assertEqual(payload["before"], doc["original_hash"])
        self.assertEqual(payload["after"], doc["new_hash"])


class ProjectAPI(ProjectCase):
    def test_token_endpoint_scan_review_and_no_secrets(self):
        write(self.folder, simple())
        server = create_server(0, "test-local", review_root=self.root)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def call(payload=None, url="/project", token=None):
            conn = HTTPConnection(*server.server_address, timeout=15)
            if payload is None:
                conn.request("GET", "/")
            else:
                conn.request("POST",url,json.dumps(payload), {"X-Run-Token":token or self.token})
            response = conn.getresponse()
            raw = response.read().decode()
            conn.close()
            return response.status, raw if not payload or response.status==403 else json.loads(raw)
        page = call()[1]
        self.token = json.loads(page.split("const state=",1)[1].split(";\n",1)[0])["token"]
        self.assertNotIn("def sale(n)", page)
        self.assertEqual(call({"action":"list"},token="bad")[0],403)
        self.assertEqual(call({"action":"list"})[1]["names"], ["parcel_shop","sample"])
        scan = {"action":"scan","name":"sample"}
        detail = call(scan)[1]
        self.assertEqual(detail["status"],"failing")
        data = {"action":"repair","name":"sample","version":detail["version"],"mode":"offline"}
        for extra in ({"approved":True}, {"mode":"groq"}, {"name":".."}, {"version":"bad"}):
            self.assertEqual(call({**data,**extra})[0],400)
        status, result = call(data)
        self.assertEqual(status,200)
        self.assertNotIn("candidate", result)
        self.assertEqual(call({"ref":result["ref"]}, "/explain")[0],400)
        _,doc = call({"ref":result["ref"],"action":"start"}, "/review")
        self.assertEqual(doc["state"],"pending")
        self.assertEqual(projects.workspace(self.root,"sample"), simple())
