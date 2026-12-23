"""Checks for public, self-contained demo material and repeatable release packaging."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from tools.package_release import build, public_content, PUBLIC_FILES, ROOT


def copy_public_files(folder):
    for name, data in public_content(ROOT).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


class ReleaseTests(unittest.TestCase):
    def test_documentation_links_are_in_release(self):
        self.assertEqual(len(PUBLIC_FILES), len(set(PUBLIC_FILES)))
        for filename in PUBLIC_FILES:
            if not filename.endswith(".md"):
                continue
            doc = ROOT / filename
            for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                if link.startswith(("https://", "#")):
                    continue
                target = (doc.parent / link.split("#")[0]).resolve()
                self.assertIn(target.relative_to(ROOT).as_posix(), PUBLIC_FILES, filename)
                self.assertTrue(target.is_file(), target)

    def test_showcase_contains_only_the_public_measurements(self):
        folder = ROOT / "docs" / "reports"
        for page, results in [("Generation-Review.html", "generation.json"),
                              ("PatchPilot-Review.html", "benchmark.json")]:
            html = (folder / page).read_text(encoding="utf-8")
            state = json.loads(html.split("const state=", 1)[1].split(";\n", 1)[0])
            self.assertEqual(state["token"], "")
            self.assertNotIn('"ref":', json.dumps(state))
            self.assertNotIn("custom", state["cases"])
            expected = json.loads((folder / results).read_text(encoding="utf-8"))
            self.assertEqual(len(state["runs"]), 10)
            self.assertCountEqual(state["runs"], expected)
            self.assertEqual({r["id"] for r in expected}, set(state["cases"]))

    def test_hosted_demo_is_a_read_only_synthetic_example(self):
        html = (ROOT / "docs/reports/Model-Comparison.html").read_text(encoding="utf-8")
        state = json.loads(html.split("const state=", 1)[1].split(";\n", 1)[0])
        self.assertFalse(state["token"])
        self.assertNotIn('"ref":', json.dumps(state))
        pair, = state["runs"]
        sample = json.loads((ROOT / "examples/inputs/mean-demo.json").read_text(encoding="utf-8"))
        self.assertEqual(pair["mode"], "models")
        self.assertEqual(pair["sides"], ["local", "groq"])
        self.assertEqual(pair["local"]["patch"], pair["groq"]["patch"])
        for side in pair["sides"]:
            run = pair[side]
            self.assertEqual(run["source"].strip(), sample["source"].strip())
            self.assertEqual(run["goal"], sample["goal"])
            self.assertEqual(run["status"], "verified")
            self.assertEqual([r["call"] for r in run["holdout"]], ["average([7, 21, 56])"])
            self.assertEqual([r["call"] for r in run["baseline"]], ["average([2, 3])", "average([4])"])

    def test_project_recording_matches_demo_and_has_no_decision_capability(self):
        from pilot import projects
        with tempfile.TemporaryDirectory() as tmp:
            actual, _ = projects.inspect(Path(tmp), "parcel_shop", "repair")
        folder = ROOT / "docs" / "reports"
        page = (folder / "Project-Review.html").read_text(encoding="utf-8")
        state = json.loads(page.split("const state=",1)[1].split(";\n",1)[0])
        self.assertFalse(state["token"])
        self.assertNotIn('"ref":', json.dumps(state))
        self.assertNotIn("presets", state)
        self.assertEqual(actual, json.loads((folder/"project.json").read_text(encoding="utf-8")))
        self.assertEqual(actual, state["projectDemo"])
        self.assertEqual(actual["status"], "verified")

    @unittest.skipUnless(shutil.which("git"), "Git is optional for local use")
    def test_git_sees_public_files_only_and_preserves_demo_endings(self):
        # Use an empty, disposable repo. Never touch the developer's index or credentials.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            copy_public_files(folder)
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=folder, env=env, text=True)

            git("init", "--quiet", "--template=")
            for name in (".env", ".env.local", "dist/private.zip", ".patchpilot/reviews.sqlite3",
                         "workspace/projects/example/secret.py", "PatchPilot-Handbook.pdf",
                         "docs/PatchPilot-Handbook.docx", ".local-temp/cache.txt",
                         ".local-backups/old.txt", "review.html", "results.json"):
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x") as out:
                    out.write("private fixture")
            self.assertCountEqual(git("ls-files", "--others", "--exclude-standard").splitlines(),
                                  PUBLIC_FILES)
            demo = "examples/projects/parcel_shop/shop/checkout.py"
            self.assertEqual(git("check-attr", "eol", "--", demo, "start-local.cmd").splitlines(),
                             [f"{demo}: eol: lf", "start-local.cmd: eol: crlf"])

    def test_release_omits_local_files_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            copy_public_files(root)
            for name in (".env", ".env.local", ".patchpilot/reviews.sqlite3", "tests/private.py",
                         "workspace/my_code.py", ".local-temp/debug.log", "docs/reports/custom.html",
                         ".local-backups/environment_report.md", "examples/my_input.py",
                         "dist/PatchPilot-Handbook.pdf", "dist/PatchPilot-Handbook.docx"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("personal-test-fixture", encoding="utf-8")
            target = build(root)
            with ZipFile(target) as archive:
                self.assertIsNone(archive.testzip())
                self.assertCountEqual(archive.namelist(), ["PatchPilot/" + f for f in PUBLIC_FILES])
                for name in PUBLIC_FILES:
                    self.assertEqual(archive.read("PatchPilot/" + name), (ROOT / name).read_bytes())
            with self.assertRaises(FileExistsError):
                build(root)
            folder = build(root, folder=True)
            self.assertEqual(folder, root / "dist" / "PatchPilot-GitHub")
            exported = {p.relative_to(folder).as_posix(): p.read_bytes()
                        for p in folder.rglob("*") if p.is_file()}
            self.assertEqual(exported, public_content(ROOT))
            (folder / "README.md").write_bytes(b"local changes")
            with self.assertRaises(FileExistsError):
                build(root, folder=True)
            self.assertEqual((folder / "README.md").read_bytes(), b"local changes")
            (root / ".env.example").write_text("GROQ_API_KEY=test-value", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "template"):
                public_content(root)
            (root / ".env.example").write_bytes(b"GROQ_API_KEY=\n")
            (root / "README.md").write_bytes(b"gsk_" + b"a" * 24)
            with self.assertRaisesRegex(ValueError, "possible Groq key"):
                build(root, folder=True)
