"""Regression tests for running the two selectors on the same exercise."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from pilot.engine import repair
from pilot.model import ModelError
from run import main, render


class ComparisonTests(unittest.TestCase):
    def test_independent_searches_and_equal_budget(self):
        with patch("pilot.model.select", return_value=1) as select:
            pair = repair("pagination", "compare", 1, "example:3b")
        offline, ai = pair["offline"], pair["ollama"]
        self.assertIsNone(pair["error"])
        self.assertEqual(offline["status"], "unresolved")
        self.assertEqual(offline["patch"], "")
        self.assertEqual(ai["status"], "verified")
        self.assertTrue(ai["patch"])
        self.assertEqual(ai["model"], "example:3b")
        for field in ("source", "baseline", "limit", "candidates"):
            self.assertEqual(offline[field], ai[field])
        self.assertEqual(ai["limit"], 1)
        select.assert_called_once()
        self.assertEqual(select.call_args.args[3], [])
        self.assertNotIn("page_count(14, 7)", str(select.call_args))
        self.assertNotEqual(offline["steps"][0]["diff"], ai["steps"][0]["diff"])

    def test_comparison_keeps_both_traces_in_report(self):
        with patch("pilot.model.select", return_value=1):
            pair = repair("pagination", "compare")
        self.assertEqual(len(pair["offline"]["steps"]), 2)
        self.assertEqual(len(pair["ollama"]["steps"]), 1)
        self.assertEqual(pair["offline"]["patch"], pair["ollama"]["patch"])
        html = render([pair])
        data = html.split("const state=", 1)[1].split(";\n", 1)[0]
        self.assertEqual(json.loads(data)["runs"], [pair])

    def test_model_error_never_substitutes_offline_for_ai(self):
        with patch("pilot.model.select", side_effect=ModelError("unavailable </script>")):
            pair = repair("pagination", "compare")
            self.assertEqual(pair["offline"]["status"], "verified")
            self.assertIsNone(pair["ollama"])
            self.assertIn("unavailable", pair["error"])
            self.assertNotIn("unavailable </script>", render([pair]))
            with self.assertRaises(ModelError):
                repair("pagination", "ollama")

    def test_cli_saves_partial_result_and_signals_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "result.json"
            args = ["run.py", "--case", "pagination", "--mode", "compare", "--json", str(path)]
            with patch("sys.argv", args), patch("pilot.model.select", side_effect=ModelError("down")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
                    self.assertRaisesRegex(SystemExit, "missing an Ollama result"):
                main()
            pair, = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(pair["error"], "down")
            self.assertEqual(pair["offline"]["mode"], "offline")
            self.assertIsNone(pair["ollama"])
