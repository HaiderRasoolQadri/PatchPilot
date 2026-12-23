import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot import engine, lab, model
from pilot.reviews import Reviews


MEDIAN = """def median(values):
    n = len(values)
    mid = n // 2
    if n % 2 == 0:
        return (values[mid - 1] + values[mid]) / 2
    return values[mid]
"""
CUSTOM = {"source": "def average(values):\n    return sum(values)",
          "goal": "Return the arithmetic mean as a float for a nonempty list.",
          "checks": [[[[2, 3]], 2.5], [[[4]], 4.0]],
          "holdout": [[[[7, 21, 56]], 28.0]]}
MEAN = "def average(values):\n    return sum(values) / len(values)\n"


def draft(source):
    return json.dumps({"source": source, "reason": "Check the denominator."})


class GenerationTests(unittest.TestCase):
    def test_adds_branch_without_edit_list_or_native_execution(self):
        with patch("pilot.engine.proposals", side_effect=AssertionError), \
                patch("pilot.model.chat", return_value=draft(MEDIAN)) as chat, \
                patch("pilot.engine.Path.write_text", side_effect=AssertionError):
            run = engine.repair("median", "generate")
        self.assertEqual(run["status"], "verified")
        self.assertEqual(run["model"], "qwen2.5:3b")
        self.assertIn("+    mid = n // 2", run["patch"])
        self.assertEqual(run["steps"][0]["source"], MEDIAN)
        self.assertTrue(run["holdout"])
        self.assertNotIn("median([0, 1, 3, 7])", str(chat.call_args))

    def test_shipped_demo_accepts_float_means(self):
        from pilot.cases import ROOT
        sample = json.loads((ROOT / "examples" / "inputs" / "mean-demo.json").read_text(encoding="utf-8"))
        # JSON preserves 4.0 as a float. A bare 4 fails the exact-type check.
        with patch("pilot.model.chat", return_value=draft(MEAN)):
            run = engine.repair("custom", "generate", custom=sample)
        self.assertEqual(run["status"], "verified")
        self.assertTrue(run["holdout"])

    def test_generate_new_expression_when_there_are_no_token_candidates(self):
        self.assertEqual(engine.repair("custom", custom=CUSTOM)["candidates"], 0)
        with patch("pilot.model.chat", return_value=draft(MEAN)) as chat:
            run = engine.repair("custom", "generate", custom=CUSTOM)
        self.assertEqual(run["status"], "verified")
        self.assertIn(CUSTOM["goal"], str(chat.call_args))
        self.assertNotIn("7, 21, 56", str(chat.call_args))
        self.assertNotIn("28.0", str(chat.call_args))

    def test_correct_input_skips_inference(self):
        with patch("pilot.model.chat", side_effect=AssertionError):
            run = engine.repair("custom", "generate", custom={**CUSTOM, "source": MEAN})
        self.assertEqual(run["status"], "clean")
        self.assertFalse(run["steps"])

    def test_invalid_json_and_failed_visible_retry_with_private_holdout(self):
        wrong = "def average(values): return sum(values) // len(values)"
        with patch("pilot.model.chat", side_effect=["invalid", draft(wrong), draft(MEAN)]) as chat:
            run = engine.repair("custom", "generate", custom=CUSTOM)
        self.assertEqual(len(run["steps"]), 3)
        self.assertIn("error", run["steps"][0])
        self.assertTrue(engine.failed(run["steps"][1]["results"]))
        self.assertEqual(run["status"], "verified")
        self.assertIn("validation_error", str(chat.call_args_list[1]))
        self.assertIn("failed_checks", str(chat.call_args_list[2]))
        self.assertNotIn("7, 21, 56", str(chat.call_args_list))

    def test_blocked_second_draft_gets_one_fresh_implementation(self):
        wrong = "def average(values): return min(values)"
        with patch("pilot.model.chat", side_effect=[draft(wrong), draft(wrong), draft(MEAN)]) as chat:
            run = engine.repair("custom", "generate", custom=CUSTOM)
        self.assertEqual(run["status"], "verified")
        self.assertIn("same function", run["steps"][1]["error"])
        self.assertEqual(run["steps"][2]["label"], "Fresh implementation")
        payload = chat.call_args.args[0]
        task = json.loads(payload["messages"][1]["content"])
        self.assertIn("def average(values):", task["function"])
        self.assertEqual(task["requirement"], CUSTOM["goal"])
        self.assertIn("average([2, 3]) should return 2.5", task["examples"])
        for private in ["return sum(values)", "min(values)", "7, 21, 56", "28.0"]:
            self.assertNotIn(private, str(payload))

    def test_fresh_implementation_cannot_override_holdout(self):
        same = draft(CUSTOM["source"])
        incomplete = draft("def average(values): return 2.5 if len(values)==2 else 4.0")
        with patch("pilot.model.chat", side_effect=[same, same, incomplete]) as chat:
            run = engine.repair("custom", "generate", 6, custom=CUSTOM)
        self.assertEqual(chat.call_count, 3)
        self.assertEqual(run["steps"][2]["label"], "Fresh implementation")
        self.assertEqual(run["status"], "rejected")
        self.assertFalse(run["patch"])

    def test_unsupported_or_tampered_output_never_reaches_worker(self):
        blocked = ["def different(values): return 1", "def average(x): return 1",
                   "def average(values): return sum(values)", "def average(values): return open('test')",
                   "def average(values):\n    import os\n    return 1", "def average(values): return values.sort()",
                   "def average(values): return values[0]\nprint('extra')",
                   "# coding: ascii\ndef average(values): return values[0]",
                   "def average(values): return 0 # \u202e"]
        for source in blocked:
            with self.subTest(source=source), patch("pilot.engine.check", wraps=engine.check) as check, \
                    patch("pilot.model.chat", return_value=draft(source)):
                run = engine.repair("custom", "generate", 1, custom=CUSTOM)
                self.assertEqual(check.call_count, 1)  # Original only
                self.assertIn("error", run["steps"][0])
                self.assertEqual(run["status"], "unresolved")
                self.assertFalse(run["patch"])

    def test_no_approval_via_model_output(self):
        bad = json.dumps({"source": MEAN, "reason": "OK", "approved": True})
        with patch("pilot.model.chat", return_value=bad):
            run = engine.repair("custom", "generate", 1, custom=CUSTOM)
        self.assertFalse(run["patch"])
        self.assertIn("error", run["steps"][0])

    def test_holdout_veto_stops_the_model(self):
        overfit = "def average(values): return 2.5 if len(values)==2 else 4.0"
        with patch("pilot.model.chat", return_value=draft(overfit)) as chat:
            run = engine.repair("custom", "generate", custom=CUSTOM)
        self.assertEqual(run["status"], "rejected")
        chat.assert_called_once()
        self.assertFalse(run["patch"])

    def test_unavailable_model_does_not_silently_fall_back(self):
        with patch("pilot.model.chat", side_effect=model.ModelError("offline")), self.assertRaises(model.ModelError):
            engine.repair("pagination", "generate")

    def test_restricted_locals(self):
        fn = lab.validate(MEDIAN)
        for xs, expected in [([1, 2], 1.5), ([1], 1), ([-3, 0, 2, 8], 1.0)]:
            self.assertEqual(lab.evaluate(fn, (xs,)), expected)
        for expr in ["x[0] = 1", "a,b = x", "a = b = x", "len = 4", "x.a = 7", "n += 1"]:
            with self.assertRaises(ValueError):
                lab.validate("def f(x):\n    " + expr + "\n    return 1")

    def test_only_fresh_desktop_vote_per_revision(self):
        with tempfile.TemporaryDirectory() as tmp, patch("pilot.approval.desktop_vote", return_value=False) as vote:
            service = Reviews(tmp)
            with patch("pilot.model.chat", return_value=draft(MEAN)):
                run = engine.repair("custom", "generate", custom=CUSTOM)
            run["ref"] = "test"
            doc = service.dispatch({"action":"start","ref":"test"}, {"test":(run,CUSTOM)})
            self.assertEqual(doc["state"], "pending")
            self.assertIn("denominator", doc["rationale"])
            def action(current, kind, **kw):
                return service.dispatch(dict(action=kind, actor="Dev", id=doc["id"], tag=current["tag"], **kw), {})
            with self.assertRaises(ValueError):
                action(doc, "rewrite")
            requested = action(doc, "request", note="Use a named local variable")
            new_source = "def average(values):\n    n = len(values)\n    return sum(values) / n"
            with patch("pilot.model.chat", return_value=draft(new_source)) as chat:
                revision = action(requested, "rewrite")
            self.assertIn("Use a named local variable", str(chat.call_args))
            self.assertNotIn("7, 21, 56", str(chat.call_args))
            self.assertEqual(revision["revision"], 2)
            self.assertEqual(revision["state"], "pending")
            with self.assertRaises(ValueError):
                action(doc, "apply", reviewed=True, fingerprint=doc["fingerprint"])
            vote.assert_not_called()
            pending = action(revision, "apply", reviewed=True, fingerprint=revision["fingerprint"])
            self.assertEqual(pending["state"], "pending")
            self.assertFalse((Path(tmp)/"workspace").exists())
            vote.return_value = True
            applied = action(pending, "apply", reviewed=True, fingerprint=pending["fingerprint"])
            self.assertEqual(applied["state"], "applied")
            self.assertEqual((Path(tmp)/"workspace"/"average.py").read_text(), new_source+"\n")
            self.assertEqual(vote.call_count, 2)
