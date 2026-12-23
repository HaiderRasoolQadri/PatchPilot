"""Regression tripwires for the write boundary. These complement runtime tests and code review."""
import ast
from contextlib import redirect_stderr
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pilot.cases import ROOT
from run import main


class ApprovalPolicyTests(unittest.TestCase):
    def test_only_review_service_calls_writer(self):
        users = []
        project_writers = []
        for file in [ROOT / "run.py", *(ROOT / "pilot").glob("*.py")]:
            tree = ast.parse(file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse({"_replace", "_project_replace", "_publish"} & {x.name for x in node.names})
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                name = node.func.attr
                if name == "_project_replace":
                    project_writers.append(file.name)
                if name == "_replace":
                    users.append(file.name)
                if name in {"write_text", "write_bytes", "unlink", "rename", "touch", "link", "_publish"}:
                    self.assertEqual(file.name, "approval.py", f"Review new write path in {file.name}")
        self.assertEqual(users, ["reviews.py", "reviews.py"])
        self.assertEqual(project_writers, ["reviews.py", "reviews.py"])

    def test_no_cli_apply_or_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            existing = Path(folder) / "project.html"
            existing.write_text("keep this", encoding="utf-8")
            for args in (["--apply"], ["--approve"], ["--report", str(existing)],
                         ["--json", str(existing.with_suffix(".py"))]):
                with patch.object(sys, "argv", ["run.py", *args]), redirect_stderr(io.StringIO()), \
                        self.assertRaises(SystemExit) as result:
                    main()
                self.assertEqual(result.exception.code, 2)
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep this")
