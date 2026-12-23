"""Export the reviewed public files locally as a ZIP or a clean source folder."""
import argparse
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]
VERSION = "5.0"
# Explicit lists keep new user files private even inside a public folder.
PUBLIC_FILES = (
    "README.md", "LICENSE", "CHANGELOG.md", "AGENTS.md", ".env.example", ".gitattributes", ".gitignore",
    ".github/workflows/tests.yml", "run.py", "start-local.cmd",
    "tools/package_release.py",
    "pilot/projects.py", "pilot/project_tests.py", "pilot/project_worker.py", "web/project.js",
    "tests/test_projects.py", "docs/PROJECTS.md",
    "docs/images/projects.png", "docs/reports/Project-Review.html", "docs/reports/project.json",
    "examples/projects/parcel_shop/shop/__init__.py", "examples/projects/parcel_shop/shop/checkout.py",
    "examples/projects/parcel_shop/shop/delivery.py", "examples/projects/parcel_shop/shop/discounts.py",
    "examples/projects/parcel_shop/tests/test_checkout.py", "examples/projects/parcel_shop/tests/test_holdout.py",
    "web/dashboard.html", "web/desk.js", "web/review.js", "web/theme.css",
    "docs/GUIDE.md", "docs/DEMO.md", "docs/CODEMAP.md",
    "docs/images/model-comparison.png", "docs/reports/Model-Comparison.html",
    "docs/images/practical.png", "docs/reports/practical.json", "docs/reports/Practical-Review.html",
    "docs/images/workbench.png", "docs/images/benchmark.png",
    "docs/images/developer-review.png", "docs/images/generated-median.png",
    "docs/reports/Generation-Review.html", "docs/reports/PatchPilot-Review.html",
    "docs/reports/benchmark.json", "docs/reports/generation.json",
    "examples/inputs/demo-input.json", "examples/inputs/mean-demo.json",
    "examples/access.py", "examples/attendance.py", "examples/batches.py",
    "examples/coupons.py", "examples/discount.py", "examples/inventory.py",
    "examples/median.py", "examples/pagination.py", "examples/shipping.py",
    "examples/timesheet.py",
    "examples/tags.py", "examples/slug.py", "examples/contacts.py", "examples/queue.py",
    "examples/restock.py", "examples/orders.py", "pilot/runtime.py",
    "tests/test_practical.py", "tests/test_practical_benchmark.py",
    "pilot/__init__.py", "pilot/approval.py", "pilot/cases.py", "pilot/confirm.py",
    "pilot/edits.py", "pilot/engine.py", "pilot/groq.py", "pilot/lab.py", "pilot/model.py",
    "pilot/reviews.py", "pilot/worker.py",
    "tests/browser_smoke.py", "tests/test_compare.py", "tests/test_dashboard.py",
    "tests/test_generation.py", "tests/test_groq.py", "tests/test_lab.py", "tests/test_pilot.py",
    "tests/test_policy.py", "tests/test_recorded.py", "tests/test_reviews.py",
    "tests/test_packaging.py",
)


def public_content(root):
    """Collect only listed files. Fail before writing if the template contains a value."""
    content = {}
    for name in PUBLIC_FILES:
        path = root / name
        if (not path.is_relative_to(root) or ".." in path.parts or path.resolve() != path
                or not path.is_file() or path.stat().st_nlink != 1):
            raise ValueError(f"Expected a regular project file at {name}")
        data = path.read_bytes()
        if name == ".env.example" and data.strip() != b"GROQ_API_KEY=":
            raise ValueError("Keep the API key template blank.")
        if re.search(rb"gsk_[a-zA-Z0-9_-]{20,}", data):
            raise ValueError(f"Check {name} for a possible Groq key before packaging.")
        content[name] = data
    return content


def build(root=ROOT, *, folder=False):
    root = root.resolve()
    content = public_content(root)
    output = root / "dist"
    if output.resolve() != output:
        raise ValueError("The release directory must be inside the project.")
    output.mkdir(exist_ok=True)
    if folder:
        target = output / "PatchPilot-GitHub"
        target.mkdir()  # Do not merge with an older export or an existing repository.
        for name, data in content.items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(data)
        return target
    target = output / f"PatchPilot-{VERSION}.zip"
    with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=8) as archive:
        for name, data in content.items():
            archive.writestr("PatchPilot/" + name, data)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", action="store_true",
                        help="Create dist/PatchPilot-GitHub with public files only. No Git or network operations.")
    options = parser.parse_args()
    try:
        print(build(folder=options.folder))
    except FileExistsError:
        raise SystemExit("Output already exists. Preserve the previous export before building again.")
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
