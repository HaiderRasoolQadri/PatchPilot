# PatchPilot

**Find a Python bug, test a proposed fix and review every changed line before it reaches a working copy.**

How much can I trust a fix from a small local model that has only seen a few examples? I built PatchPilot to check each suggestion against separate tests and keep the final decision with the developer. I chose Qwen 2.5 3B for local experiments and developed the implementation, tests and documentation with Codex assistance.

[MIT license](LICENSE) · [Two-minute demo](docs/DEMO.md) · [Try your own project](docs/PROJECTS.md) · [User guide](docs/GUIDE.md) · [File guide](docs/CODEMAP.md) · [Approval policy](AGENTS.md) · [Changelog](CHANGELOG.md)

## Quick start

Use **Python 3.10+** from the repository root. The offline demo runs with the standard library. It needs no API key, AI model, Docker or Node.js.

```sh
python -B run.py
```

On Windows you can double-click `start-local.cmd`. On systems where Python is called `python3`, use that command instead. Keep the terminal open. If the dashboard does not appear, open the local address printed in the terminal. Press Ctrl+C there to stop the server.

**Prefer a replay?** After downloading and extracting the repository, open [Project-Review.html](docs/reports/Project-Review.html) in your browser. The file runs offline and shows a recorded proposal. On GitHub, use the screenshot below to preview it.

## One receipt, two bugs

In [Parcel Shop](examples/projects/parcel_shop/shop/checkout.py), a member buys $50 of goods. The member discount should take $2 off and delivery should be free. The receipt shows **$56.50 instead of $48**.

| Where to look | What went wrong | Effect on the receipt |
| --- | --- | ---: |
| [Discounts](examples/projects/parcel_shop/shop/discounts.py) | The function adds $2 when it should subtract $2. | +$4.00 |
| [Delivery](examples/projects/parcel_shop/shop/delivery.py) | An order of exactly $50 misses the free delivery threshold. | +$4.50 |

1. Choose **Projects → Parcel Shop → Scan & run tests**. Open **test_combined_receipt** and follow the calls from checkout into both modules.
2. Choose **Offline search → Find fixes**. Inspect the two proposed lines and the full diff. The original fails three of five visible tests. The proposal passes all five plus three held-back tests.
3. Choose **Review 2 changed files**. Check what failed, why the change matters and where each file would go. Stop with the review pending to leave the working files unchanged.

![Parcel Shop shows edits to delivery and discounts, the failing call paths and eight passing checks](docs/images/projects.png)

Reproduce the search from the terminal with `python -B run.py --project parcel_shop`. The [recorded result](docs/reports/project.json) includes the call map, test outcomes and diff. A separate [regression test](tests/test_projects.py) checks the proposal against an independent pricing rule for 20,002 member and guest baskets from $0 through $100.

## What you can try

| Dashboard tab | First thing to try |
| --- | --- |
| **Workbench** | Run **Page count** offline and compare both attempts. Use **Try your function** to paste a function, enter expected results and reserve a second group of tests. |
| **Projects** | Put a small copy under `workspace/projects/my_project/`. Choose **Refresh** and scan the folder. [Try this three-file example](docs/PROJECTS.md#a-minimal-project). |
| **Reviews** | Inspect a proposal, request changes, reject it or review the exact file set for approval. Reopen an applied review to consider rollback. |
| **Benchmark** | Run all 16 examples with the same attempt limit. Compare first-attempt successes with the final number verified. |
| **How it works** | Read about search, test groups and the developer's decision. |

### How repairs work

- **Offline search** tries small changes to comparisons, arithmetic, counters and text operations. In Projects, it follows failing calls across files and can combine edits.
- **Local AI** can rank candidate edits or generate a replacement function in Workbench. With Ollama running, check `ollama list` for `qwen2.5:3b`. Try **Median of a list → Generate fix**. The [recorded example](docs/reports/Generation-Review.html) shows the new branch for even-length lists.
- **Optional Groq** supports hosted repairs and model comparisons in Workbench and Benchmark. Follow the [setup and data-sharing guide](docs/GUIDE.md#groq-setup-and-privacy) before sending code. Projects stays local and supports offline search or local ranking.

### Why approval is mandatory

A holdout is a test kept out of the repair prompt. A failed holdout blocks the proposal. A passing proposal still needs a developer to check the assumptions, diff, test evidence, risks and destinations.

**Each apply and rollback requires fresh confirmation in a separate desktop window.** This step needs Python's Tk support. Canceled, stale or unverified proposals cannot change a source file. Approved changes target local copies under `workspace/`. The bundled examples stay intact. PatchPilot cannot commit, push or deploy. [Review and recovery details](docs/PROJECTS.md#what-approval-does)

### Scope and limits

Workbench handles [one supported Python function](docs/GUIDE.md#supported-python) up to 8,000 characters. Projects handles [small Python projects](docs/PROJECTS.md#what-can-run) with local imports, simple `unittest` methods and plain assertions. It interprets supported test bodies in a separate process. External packages, arbitrary setup code and framework fixtures can block verification.

The interpreter has resource limits and provides no operating-system sandbox. Use trusted, non-sensitive copies. Run the full native suite in your own trusted environment before integrating a fix. Tests can miss a business rule.

## What I measured

These are recorded development exercises. I used them to refine the methods, so the numbers describe these examples only.

| Examples | Method | Verified | Evidence |
| --- | --- | ---: | --- |
| Original ten | Offline search / local Qwen ranking | 8/10 each | [Comparison](docs/reports/benchmark.json) |
| Original ten | Local Qwen generation | 9/10 | [Attempts](docs/reports/generation.json) |
| Six practical functions | Offline search / local Qwen generation | 6/6 each | [Results](docs/reports/practical.json) |
| All sixteen | Offline search, three attempts per function | 14/16 | Run `python -B run.py --all --limit 3` |

Two offline cases explain the gap. **Median** needs a new branch. **Age eligibility** passes the visible examples after a small edit but incorrectly accepts age 66. The holdout catches it and PatchPilot withholds the change. See the [measurement notes](docs/GUIDE.md#what-i-measured) and [model comparison](docs/reports/Model-Comparison.html).

## Development

| Location | Responsibility |
| --- | --- |
| [run.py](run.py) and [web/dashboard.html](web/dashboard.html) | Local HTTP server, command line and browser dashboard |
| [pilot/engine.py](pilot/engine.py) and [pilot/projects.py](pilot/projects.py) | Function repairs, project snapshots, testing and search |
| [pilot/reviews.py](pilot/reviews.py) and [pilot/approval.py](pilot/approval.py) | Review history, exact-file checks, controlled writes and recovery |
| [Example function](examples/pagination.py) and [project tests](tests/test_projects.py) | Deliberately faulty inputs, checkout project and regression tests |
| [User guide](docs/GUIDE.md) and [packaging script](tools/package_release.py) | Guides, public recordings and export tooling |

Run these checks from the project root. The browser checks need an installed Chrome or Chromium executable. Substitute its path in the second command.

```sh
python -B -m unittest discover -s tests -v
python -B tests/browser_smoke.py "PATH_TO_CHROME"
```

The [CI workflow](.github/workflows/tests.yml) runs the Python tests and offline demos on Windows and Ubuntu. The browser checks run separately. The tests use temporary projects and simulated model responses for provider calls.

**Sharing a copy.** Run `python -B tools/package_release.py --folder` for a clean source tree in `dist/PatchPilot-GitHub/`, or omit `--folder` for the versioned ZIP. Both exports use an explicit list of public files and refuse to overwrite existing outputs. Neither uploads anything. Verify the exported copy before sharing.

Keep `.env`, `.patchpilot/` (private review history and recovery copies), `workspace/`, backups and personal exports private. Share only reviewed public examples. When changing behavior, update the [guide](docs/GUIDE.md), [demo](docs/DEMO.md), tests, changelog and public file list together.
