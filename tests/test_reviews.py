"""All writes are exercised only in a fresh disposable review root."""
from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pilot import approval, reviews
from pilot.engine import repair


def sample():
    return {"source": "def qualifies(x):\n    return x > 75\n",
            "checks": [[[74], False], [[75], True], [[76], True]],
            "holdout": [[[0], False], [[98], True]]}


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = repair("custom", custom=sample())
        cls.run_data["ref"] = "session-one"

    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.target = self.root / "workspace" / "qualifies.py"
        self.store = reviews.Reviews(self.root)
        self.recent = {"session-one": (deepcopy(self.run_data), sample())}
        self.vote = patch("pilot.approval.desktop_vote", return_value=False).start()
        self.addCleanup(patch.stopall)

    def start(self):
        return self.store.dispatch(dict(action="start", ref="session-one"), self.recent)

    def act(self, doc, action, **extra):
        data = dict(id=doc["id"], tag=doc["tag"], actor="Reviewer", action=action)
        if action in ("apply", "rollback"):
            data.update(fingerprint=doc["fingerprint"], reviewed=True)
        return self.store.dispatch({**data, **extra}, self.recent)

    def test_open_and_cancel_never_write(self):
        doc = self.start()
        self.assertEqual(doc["state"], "pending")
        self.assertEqual(doc["evidence"]["regressions"], [])
        self.assertEqual(doc["id"], self.start()["id"])
        self.assertFalse(self.target.exists())
        same = self.act(doc, "apply")
        self.vote.assert_called_once()
        self.assertEqual(same["state"], "pending")
        self.assertNotEqual(same["tag"], doc["tag"])
        self.assertFalse(self.target.exists())

    def test_forged_approval_fields_and_replay(self):
        doc = self.start()
        self.vote.return_value = True
        for args in [dict(actor=" "), dict(reviewed=False), dict(reviewed=1), dict(approved=True),
                     dict(tag="stale"), dict(fingerprint="wrong"), dict(candidate="replacement"),
                     dict(file="../../x.py"), dict(skip_confirmation=True)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.act(doc, "apply", **args)
        self.vote.assert_not_called()
        self.assertFalse(self.target.exists())
        result = self.act(doc, "apply")
        self.assertEqual(result["state"], "applied")
        self.assertEqual(self.target.read_text(), doc["candidate"])
        with self.assertRaises(ValueError):
            self.act(doc, "apply")
        with self.assertRaises(ValueError):
            self.act(result, "apply")
        self.vote.assert_called_once()

    def test_rejected_is_terminal(self):
        doc = self.act(self.start(), "reject", note="Wrong rule")
        self.assertEqual(doc["history"][0]["note"], "Wrong rule")
        for action in ("apply", "revise", "rollback"):
            with self.assertRaises(ValueError):
                self.act(doc, action)
        self.assertEqual(self.start()["state"], "rejected")
        self.vote.assert_not_called()

    def test_request_edit_and_fresh_approval(self):
        original = self.start()
        with self.assertRaises(ValueError):
            self.act(original, "request", note=" ")
        changes = self.act(original, "request", note="Clarify the minimum.")
        with self.assertRaises(ValueError):
            self.act(changes, "apply")
        revised = self.act(changes, "revise", candidate="def qualifies(x):\n    return 75 <= x")
        self.assertEqual(revised["state"], "pending")
        self.assertEqual(revised["revision"], 2)
        self.assertNotEqual(original["fingerprint"], revised["fingerprint"])
        with self.assertRaises(ValueError):
            self.act(original, "apply")
        self.vote.return_value = True
        self.act(revised, "apply")
        self.assertEqual(self.target.read_text(), revised["candidate"])

    def test_failed_revisions_never_write(self):
        doc = self.start()
        for bad in ("import sys", "def other(x): return x", "def qualifies(x): return open('x')"):
            with self.assertRaises(ValueError):
                self.act(doc, "revise", candidate=bad)
        bad = self.act(doc, "revise", candidate="def qualifies(x): return x < 75")
        self.assertEqual(bad["state"], "blocked")
        self.assertTrue(bad["evidence"]["regressions"])
        self.assertFalse(bad["evidence"]["final"])
        veto = self.act(bad, "revise", candidate="def qualifies(x): return 75 <= x < 90")
        self.assertFalse(veto["evidence"]["passed"])
        self.assertEqual(veto["state"], "blocked")
        with self.assertRaises(ValueError):
            self.act(veto, "apply")
        self.vote.assert_not_called()

    def test_sensitive_change_escalates(self):
        doc = self.act(self.start(), "revise", candidate="def qualifies(x): return x >= 75  # payment")
        self.assertEqual(doc["state"], "escalated")
        self.assertEqual(doc["risk"], "Critical")
        with self.assertRaises(ValueError):
            self.act(doc, "apply")
        self.vote.assert_not_called()

    def test_changed_before_or_during_vote(self):
        doc = self.start()
        self.target.parent.mkdir()
        self.target.write_text("developer work")
        result = self.act(doc, "apply")
        self.assertEqual(result["state"], "conflict")
        self.vote.assert_not_called()
        self.target.unlink()
        self.recent["session-one"][0]["ref"] = "new-origin"
        doc = self.start()
        def edit(*args):
            self.target.write_text("concurrent edit")
            return True
        self.vote.side_effect = edit
        result = self.act(doc, "apply")
        self.assertEqual(result["state"], "conflict")
        self.assertEqual(self.target.read_text(), "concurrent edit")

    def test_existing_file_backup_rollback_restart(self):
        old = sample()["source"].replace("\n", "\r\n").encode()
        self.target.parent.mkdir()
        self.target.write_bytes(old)
        self.vote.return_value = True
        applied = self.act(self.start(), "apply")
        self.assertIn(b">= 75\r\n", self.target.read_bytes())
        self.store = reviews.Reviews(self.root)
        self.assertEqual(self.store.dispatch({"action": "list"}, {})["tickets"][0]["state"], "applied")
        self.vote.return_value = False
        cancelled = self.act(applied, "rollback")
        self.assertEqual(cancelled["state"], "applied")
        self.vote.return_value = True
        reverted = self.act(cancelled, "rollback")
        self.assertEqual(reverted["state"], "rolled_back")
        self.assertEqual(self.target.read_bytes(), old)
        self.assertEqual(self.vote.call_count, 3)
        self.assertEqual(reverted["history"][0]["actor"], "Reviewer")

    def test_rollback_created_file_preserves_unrelated_changes(self):
        self.vote.return_value = True
        applied = self.act(self.start(), "apply")
        other = self.target.parent / "other.py"
        other.write_text("preserve")
        self.target.write_text("local edits")
        blocked = self.act(applied, "rollback")
        self.assertEqual(blocked["state"], "conflict")
        self.assertEqual(self.target.read_text(), "local edits")
        self.assertEqual(other.read_text(), "preserve")

    def test_rollback_created_file_after_confirmation(self):
        self.vote.return_value = True
        applied = self.act(self.start(), "apply")
        other = self.target.parent / "other.py"
        other.write_text("preserve")
        self.act(applied, "rollback")
        self.assertFalse(self.target.exists())
        self.assertEqual(other.read_text(), "preserve")

    def test_post_apply_failure_restores_original(self):
        self.target.parent.mkdir()
        old = sample()["source"].encode()
        self.target.write_bytes(old)
        doc = self.start()
        self.vote.return_value = True
        with patch("pilot.reviews.verify", side_effect=[doc["evidence"], ValueError("failed")]):
            result = self.act(doc, "apply")
        self.assertEqual(result["state"], "failed")
        self.assertEqual(self.target.read_bytes(), old)

    def test_unverified_and_stale_refs(self):
        self.recent["session-one"][0]["status"] = "rejected"
        with self.assertRaises(ValueError):
            self.start()
        with self.assertRaises(ValueError):
            self.store.dispatch({"action": "start", "ref": "unknown"}, self.recent)

    def test_model_feedback_cannot_grant_approval(self):
        doc = self.act(self.start(), "request", note="Check both bounds")
        with patch("pilot.model.select", return_value=0) as choose:
            result = self.act(doc, "suggest")
        self.assertIn("Check both bounds", str(choose.call_args))
        self.assertNotIn("qualifies(98)", str(choose.call_args))
        self.assertEqual(result["state"], "blocked")
        self.vote.assert_not_called()

    def test_interrupted_write_never_replays(self):
        doc = self.start()
        self.vote.return_value = True
        with patch("pilot.approval._replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.act(doc, "apply")
        restarted = reviews.Reviews(self.root)
        result = restarted.dispatch({"action": "read", "id": doc["id"]}, {})
        self.assertEqual(result["state"], "failed")
        self.assertFalse(self.target.exists())
        self.vote.assert_called_once()

    def test_racing_creator_is_not_deleted(self):
        doc = self.start()
        self.vote.return_value = True
        def external_write(root, name, old, new):
            self.target.parent.mkdir()
            self.target.write_bytes(new.encode())
            raise FileExistsError()
        with patch("pilot.approval._replace", side_effect=external_write) as write:
            result = self.act(doc, "apply")
            write.assert_called_once()
        self.assertEqual(result["state"], "conflict")
        self.assertTrue(self.target.exists())

    def test_history_retains_original_diff(self):
        doc = self.start()
        next_doc = self.act(doc, "revise", candidate="def qualifies(x): return x > 74")
        self.assertEqual(next_doc["history"][-1]["diff"], doc["diff"])

    def test_file_boundary(self):
        for name in ("../other", "x.py", "C:thing", "nul", "__init__"):
            with self.assertRaises(ValueError):
                approval.file_name(name)
        self.target.parent.mkdir()
        self.target.write_text("unrelated")
        with self.assertRaises(ValueError):
            self.start()
        self.assertEqual(self.target.read_text(), "unrelated")
        import os
        os.link(self.target, self.root / "also.py")
        with self.assertRaises(approval.Conflict):
            approval.snapshot(self.root, self.target.name)


class VoteTests(unittest.TestCase):
    def test_headless_and_timeout_fail_closed(self):
        doc = dict(id="demo", revision=1, risk="Low", file="x.py", before=None, after="x")
        for error in [OSError(), subprocess.TimeoutExpired("dialog", 1)]:
            with patch("subprocess.run", side_effect=error), self.assertRaises(ValueError):
                approval.desktop_vote(Path.cwd(), doc, "apply", "Developer")
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="yes\n")):
            self.assertFalse(approval.desktop_vote(Path.cwd(), doc, "apply", "Developer"))
