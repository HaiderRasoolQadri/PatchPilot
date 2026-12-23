# PatchPilot Projects

[README](../README.md) · [See the recorded repair](reports/Project-Review.html) · [Two-minute walkthrough](DEMO.md)

## Start with a copy

1. Create a folder such as `workspace/projects/my_shop/` inside PatchPilot. Copy in the Python files and tests you want to check. Keep secrets, personal data and unrelated files out. On a fresh extraction, create the parent folders if needed.
2. Start PatchPilot with `python -B run.py` or `start-local.cmd`. Choose **Projects → Refresh**, select the folder and click **Scan & run tests**. The name in the dropdown corresponds to a direct child folder of `workspace/projects/`. The bundled `parcel_shop` name is reserved for the demo.
3. Expand a Python file for its definitions, line numbers and imports. Expand a failed test for the called functions, expected result and observed result. When a module or test is unsupported, the scan retains its inventory and reports the blocker.
4. Choose **Offline search → Find fixes**. Local Ollama ranking is optional. Check the original and proposed lines, the full diff, the visible results and the holdouts. Passing tests establish eligibility for review.
5. Review every affected file and choose a decision. Rejection closes the proposal. A change request pauses it. Update your working copy and rescan for a fresh proposal. Only a separate desktop approval can apply the complete change set.

### A minimal project

Use these three files under `workspace/projects/my_shop/`. The fee on an order of 50 should be zero. The original code excludes the boundary.

**delivery.py**

```python
FREE_AT = 50

def fee(amount):
    if amount > FREE_AT:
        return 0
    return 5
```

**checkout.py**

```python
from delivery import fee

def total(amount):
    return amount + fee(amount)
```

**test_checkout.py**

```python
from checkout import total

def test_threshold():
    assert total(50) == 50

def test_small():
    assert total(30) == 35
```

The scanner follows `checkout.total` into `delivery.fee`. It can change `>` to `>=` while keeping both tests intact. For a dedicated final check, add a separate file named `test_holdout.py` with different inputs. See the [larger project](../examples/projects/parcel_shop/shop/checkout.py) and its [unittest suite](../examples/projects/parcel_shop/tests/test_checkout.py).

## What can run

The runner parses Python syntax and links functions explicitly. It runs supported test bodies through a restricted interpreter under Python's unittest framework in a separate process. It never imports your project into the dashboard, runs setup scripts or launches a repository's pytest or unittest command. It needs neither Docker nor installed project dependencies. This interpreter does not provide an operating-system sandbox.

| Area | Scope |
| --- | --- |
| Modules | UTF-8 `.py` files, top-level functions with [supported bodies](GUIDE.md#supported-python), uppercase scalar constants, local absolute and relative imports and simple aliases. Use the selected folder as the import root. |
| Tests | Files named `test_*.py`, `*_test.py`, `test.py` or `tests.py`. Use plain zero-argument `test_*` functions with `assert`, or simple `unittest.TestCase` methods using `assertEqual`, `assertTrue`, `assertFalse` or `assertIsNone`. |
| Assertions | Up to ten per test. Simple assignments may precede them. Each test must call project code. Equality checks distinguish types even within nested results. In particular, `True` and `1` differ here. |
| Unsupported | Arbitrary module initialization, external dependencies, custom classes, circular imports, recursion, async functions, decorators, fixtures, setup methods, parametrization and mock-based tests. Move a small, self-contained slice into a separate copy if necessary. |
| Files | Up to 60 Python files of 32 KiB each, 256 KiB combined, six subdirectory levels, 1,500 visited entries and 2,500 syntax nodes per module. Use simple folder names with letters, numbers, underscores or hyphens. No links, junctions, or hard-linked files. |
| Execution | Up to 120 project functions and 80 tests. Each test shares 50,000 steps, 2,048 iterations, 1,024 project calls and 12 call levels. A worker times out after 20 seconds. |
| Ignored paths | Hidden files and folders, virtual environments named `env` or `venv`, `node_modules`, `build`, `dist`, `__pycache__`, `site-packages` and non-Python files. |

## How the repair works

- A scan captures the exact Python text, including line endings. The runner separates tests in `test_holdout*.py` from visible failures. Without an explicit group, it reserves the last passing baseline test when a visible failure exists. That fallback is a known regression check. A missing final check blocks approval even if the visible results improve.
- The search examines functions reached by the failures. It tries operator, counter, min/max and text substitutions. It tries single edits, then interacting pairs when needed. It can retain up to four edits on distinct lines. The budget covers up to 16 reached functions, 36 candidates and 96 trials. It never edits the tests. A failing holdout stops the search.
- **Local ranking** sends visible failures, function names, affected paths and candidate lines to your configured Ollama model for a first choice. Use a locally installed model such as `qwen2.5:3b`. The model cannot select a destination or authorize a change. Project mode has no Groq route. Workbench still offers Groq and full-function generation for individual functions.
- A green result only describes the supplied examples and supported behavior. Check callers and run the full native test suite in your usual trusted environment before integrating a change elsewhere.

## What approval does

Review shows the issue, impact, suggested correction, test evidence, risk, complete destination list and patch. The service loads the proposal from local storage, revalidates its evidence, checks every scanned Python file and requests a fresh desktop decision for the set. Changes to source or tests invalidate that decision. Sensitive proposals are escalated. A request to a local model never authorizes a write.

For an existing project, only affected Python source files in the local copy are replaced. The first approval of the bundled demo creates a complete six-file working copy, including its unmodified tests. The original example stays intact. Afterward, selecting Parcel Shop scans that working copy. **Reviews → Open → Review rollback** needs separate desktop approval and restores the old bytes or removes newly created demo files.

A recovery record is saved before the first write. Each file replacement is guarded individually. A multi-file operation can be interrupted between files. On a detected failure PatchPilot tries to restore only its own unchanged writes. A crash never resumes writing automatically. If a mixed or conflicting state is detected, inspect the affected paths and saved recovery data before making further changes. Close competing editors during apply and rollback. No commits, remote writes, merges or deployments occur.

Keep `.patchpilot/` private. Review records include code, tests, actor names, outcomes and snapshots. The browser report export excludes project data. CLI JSON may contain private test values, source and diffs. Public demo files only contain recorded bundled examples.

## Read-only command line

Run these from the PatchPilot folder. The scan exits with status 1 when tests fail. A repair exits successfully for a verified proposal or an already passing project. Choose an unused JSON filename. Only the dashboard can open a developer decision.

```sh
python -B run.py --project parcel_shop --scan-only
python -B run.py --project parcel_shop --json project-results.json
python -B run.py --project parcel_shop --mode ollama
python -B run.py --project my_shop
```
