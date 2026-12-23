"""Run with python -m unittest discover -s tests, or with pytest."""
import io
import json
import unittest
from unittest.mock import patch

from pilot import model
from pilot.cases import CASES, ROOT, Case
from pilot.edits import proposals
from pilot.engine import repair, failed
from run import render


class RepairTests(unittest.TestCase):
    def test_examples_and_source_integrity(self):
        for key, case in CASES.items():
            with self.subTest(case=key):
                path = ROOT / "examples" / (key + ".py")
                original = path.read_bytes()
                run = repair(key)
                self.assertEqual(path.read_bytes(), original)
                self.assertTrue(failed(run["baseline"]))
                if key == "access":
                    self.assertEqual(run["status"], "rejected")
                    self.assertTrue(failed(run["holdout"]))
                    self.assertFalse(run["patch"])
                elif key == "median":
                    self.assertEqual(run["status"], "unresolved")
                    self.assertFalse(run["patch"])
                else:
                    self.assertEqual(run["status"], "verified")
                    self.assertFalse(failed(run["steps"][-1]["results"]))
                    self.assertEqual(len(run["holdout"]), len(case.holdout))
                    self.assertFalse(failed(run["holdout"]))
                    self.assertIn("+++ b/examples/" + key + ".py", run["patch"])

    def test_stop_at_limit(self):
        run = repair("pagination", limit=1)
        self.assertEqual(len(run["steps"]), 1)
        self.assertFalse(run["patch"])
        self.assertFalse(run["holdout"])

    def test_holdout_can_veto(self):
        case = Case("Deliberate conflict", "shipping_fee", [((3000,), 0)], [((3001,), 180)])
        with patch.dict(CASES, shipping=case):
            run = repair("shipping")
        self.assertEqual(run["status"], "rejected")
        self.assertFalse(run["patch"])
        self.assertEqual(len(run["steps"]), 1)

    def test_no_change_if_already_clean(self):
        case = Case("Passing", "shipping_fee", [((1000,), 180)], [])
        with patch.dict(CASES, shipping=case):
            run = repair("shipping")
        self.assertEqual(run["status"], "clean")
        self.assertFalse(run["steps"])

    def test_unchanged_docstring_and_comment(self):
        options = proposals('def f(x):\n    """a + b"""\n    return x + 2  # +\n')
        self.assertEqual(len(options), 1)
        self.assertEqual(options[0].source, 'def f(x):\n    """a + b"""\n    return x - 2  # +\n')

    def test_feedback_and_no_holdout_leakage(self):
        prompts = []
        def observe(source, failures, options, history, name):
            prompts.append((len(options), list(history)))
            return 0
        with patch("pilot.model.select", side_effect=observe):
            run = repair("pagination", "ollama")
        self.assertEqual(run["status"], "verified")
        self.assertEqual(prompts[0], (3, []))
        self.assertEqual(prompts[1][0], 2)
        self.assertEqual(len(prompts[1][1][0]["failed_checks"]), 6)
        self.assertNotIn("page_count(14, 7)", str(prompts))

    def test_model_id_validation_and_prompt(self):
        for response in ["2", "99", "invalid", None]:
            with self.subTest(reply=response), patch("pilot.model.build_opener") as client:
                message = {"message": {"content": json.dumps({"choice": response})}}
                client.return_value.open.return_value = io.BytesIO(json.dumps(message).encode())
                if response == "2":
                    run = repair("pagination", "ollama")
                    self.assertEqual(run["status"], "verified")
                    self.assertEqual(len(run["steps"]), 1)
                    request = client.return_value.open.call_args.args[0]
                    self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
                    self.assertNotIn("page_count(14, 7)", request.data.decode())
                else:
                    with self.assertRaises(model.ModelError):
                        repair("pagination", "ollama")

    def test_render_escape(self):
        html = render([{"text": "</script>"}])
        self.assertIn(r"\u003c/script>", html)
        self.assertNotIn("/*STATE*/null", html)

    def test_invalid_inputs(self):
        for bad in [0, 7, True, 1.5]:
            with self.assertRaises(ValueError):
                repair("pagination", limit=bad)
        with self.assertRaises(KeyError):
            repair("../other")


if __name__ == "__main__":
    unittest.main()
