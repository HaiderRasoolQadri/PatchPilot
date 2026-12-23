import unittest
from unittest.mock import patch

from pilot import lab
from pilot.cases import CASES, ROOT
from pilot.engine import repair


def sample():
    return {"source": "def qualifies(score):\n    return score > 75",
            "checks": [[[74], False], [[75], True], [[76], True]],
            "holdout": [[[3], False], [[90], True]]}


class LabTests(unittest.TestCase):
    def test_restricted_matches_bundled_baselines(self):
        for key, case in CASES.items():
            with self.subTest(key=key):
                source = (ROOT / "examples" / (key + ".py")).read_text(encoding="utf-8")
                fn = lab.validate(source)
                expected = repair(key, limit=1)["baseline"]
                self.assertEqual([repr(lab.evaluate(fn, args)) for args, _ in case.checks],
                                 [row["actual"] for row in expected])

    def test_custom_source_never_written_to_subject(self):
        with patch("pilot.engine.Path.write_text", side_effect=AssertionError):
            run = repair("custom", custom=sample())
        self.assertEqual(run["status"], "verified")
        self.assertIn(">= 75", run["steps"][0]["source"])
        self.assertIn("qualifies(75)", run["diagnosis"])
        self.assertIn("+++ b/qualifies.py", run["patch"])

    def test_comparison_and_private_checks(self):
        with patch("pilot.model.select", return_value=0) as select:
            pair = repair("custom", "compare", custom=sample())
        self.assertEqual(pair["offline"]["patch"], pair["ollama"]["patch"])
        self.assertNotIn("qualifies(90)", str(select.call_args))

    def test_unsupported_input(self):
        for source in ["import math", "def f(x): return open('x')", "def f(x): return x.real",
                       "def f(x): return x ** 9", "def f(x): return [x]*10",
                       "def f(x): return 1\nf(8)", "@test\ndef f(x): return 3",
                       "def f(x):\n for y in x: pass\n else: return x", "def f(x): return sum",
                       "def f(x): return min(*x)", "def f(x): return 1e999",
                       "def f(x=2): return x", "def f(x): return x\x00", "def f(x): return x #" + "x" * 8001]:
            with self.subTest(source=source[:45]), self.assertRaises(ValueError):
                lab.validate(source)

    def test_limit_rows_types_and_leaks(self):
        for rows in [[], None, [[[90], True]], [[[], 1]], [[["x" * 4097], 1]],
                     [[[[0] * 257], 1]], [[[1], 10**13]], [[[float("nan")], 1]], [[[i], 0] for i in range(25)]]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                repair("custom", custom={**sample(), "checks": rows})

    def test_exception_is_a_failed_check(self):
        run = repair("custom", custom={"source": "def f(x): return 10 // x",
                     "checks": [[[0], 0]], "holdout": [[[1], 10]]})
        self.assertIn("ZeroDivisionError", run["baseline"][0]["actual"])
        self.assertEqual(run["status"], "verified")

    def test_multi_edit_changes_two_lines(self):
        run = repair("inventory")
        self.assertEqual(run["status"], "verified")
        self.assertEqual(len(run["steps"]), 3)
        self.assertIn("+        return stock + units", run["patch"])
        self.assertIn("+    return stock - units", run["patch"])

    def test_no_edits_and_type_mismatch(self):
        run = repair("custom", custom={"source": "def f(x): return x", "checks": [[[1], True]],
                                      "holdout": [[[0], False]]})
        self.assertEqual(run["candidates"], 0)
        self.assertEqual(run["status"], "unresolved")
        self.assertFalse(run["patch"])

    def test_reproducible_rejection(self):
        run = repair("access")
        self.assertEqual(run["status"], "rejected")
        self.assertIn("eligible(66)", run["diagnosis"])
        self.assertFalse(run["patch"])
