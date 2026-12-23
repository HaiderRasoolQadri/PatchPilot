# PatchPilot file guide

**Trace one repair.** Start with the receipt in [checkout.py](../examples/projects/parcel_shop/shop/checkout.py). The project scanner reads the files, the test adapter links local calls and the worker searches for a change. Follow the proposal through the review service to the desktop decision. A passing test alone cannot authorize a write.

**Read the history.** Click a file below and choose **History** on GitHub to see why it changed. The first commits group the local project by responsibility. The [changelog](../CHANGELOG.md) records the original development milestones.

## Run the dashboard

| File | What it does |
| --- | --- |
| [`start-local.cmd`](../start-local.cmd) | Launch on Windows with the local model name and project-local temporary storage. |
| [`run.py`](../run.py) | Start the loopback server, route dashboard requests, run CLI tasks and render read-only reports. |
| [`web/dashboard.html`](../web/dashboard.html) | Define the tabs, editors, result tables and review dialogs. |
| [`web/theme.css`](../web/theme.css) | Style the dashboard, highlighted code changes and narrow-screen layouts. |
| [`web/desk.js`](../web/desk.js) | Handle Workbench actions, comparisons, benchmark runs and report exports. |
| [`web/project.js`](../web/project.js) | Show the project inventory, failing calls, test evidence and multi-file diff. |
| [`web/review.js`](../web/review.js) | Show proposal revisions, review actions and rollback options. |

## Follow a single function

| File | What it does |
| --- | --- |
| [`pilot/__init__.py`](../pilot/__init__.py) | Mark the repair modules as a Python package. |
| [`pilot/cases.py`](../pilot/cases.py) | Pair each exercise with its purpose, visible tests and holdouts. |
| [`pilot/engine.py`](../pilot/engine.py) | Test the original, try proposals, record failures and verify candidates on holdouts. |
| [`pilot/edits.py`](../pilot/edits.py) | Find small substitutions and paired edits while preserving surrounding source text. |
| [`pilot/lab.py`](../pilot/lab.py) | Validate Python syntax, function signatures, data limits and expected result types. |
| [`pilot/runtime.py`](../pilot/runtime.py) | Evaluate permitted operations with limits on loops and work per input. |
| [`pilot/worker.py`](../pilot/worker.py) | Run validated function checks in a separate process. |
| [`pilot/model.py`](../pilot/model.py) | Construct model requests for ranking, generation and explanations, and talk to local Ollama. |
| [`pilot/groq.py`](../pilot/groq.py) | Check cloud consent, read private configuration on demand and handle Groq responses. |
| [`.env.example`](../.env.example) | Show the one empty configuration field for optional Groq use. |

## Trace a project and review a proposal

| File | What it does |
| --- | --- |
| [`pilot/projects.py`](../pilot/projects.py) | Capture a project snapshot, start the worker and prepare proposal evidence. |
| [`pilot/project_tests.py`](../pilot/project_tests.py) | Link local calls and interpret supported unittest methods and plain assertions. |
| [`pilot/project_worker.py`](../pilot/project_worker.py) | Follow failing calls, try interacting edits and rerun the tests. |
| [`pilot/reviews.py`](../pilot/reviews.py) | Store review versions, validate the latest evidence and coordinate approved operations. |
| [`pilot/confirm.py`](../pilot/confirm.py) | Ask for a separate desktop decision on the exact apply or rollback. |
| [`pilot/approval.py`](../pilot/approval.py) | Check paths and file contents, guard replacements and recover interrupted changes. |

## Inspect the Parcel Shop exercise

| File | What it does |
| --- | --- |
| [`examples/projects/parcel_shop/shop/__init__.py`](../examples/projects/parcel_shop/shop/__init__.py) | Mark the example shop as an importable package. |
| [`examples/projects/parcel_shop/shop/checkout.py`](../examples/projects/parcel_shop/shop/checkout.py) | Combine a member price and delivery fee into a receipt. |
| [`examples/projects/parcel_shop/shop/discounts.py`](../examples/projects/parcel_shop/shop/discounts.py) | Expose the sign error in the member discount. |
| [`examples/projects/parcel_shop/shop/delivery.py`](../examples/projects/parcel_shop/shop/delivery.py) | Expose the missing equality at the free-delivery threshold. |
| [`examples/projects/parcel_shop/tests/test_checkout.py`](../examples/projects/parcel_shop/tests/test_checkout.py) | Check the receipt, individual rules and two cases the original already handles. |
| [`examples/projects/parcel_shop/tests/test_holdout.py`](../examples/projects/parcel_shop/tests/test_holdout.py) | Check three more baskets after a proposed repair passes the visible tests. |

## Try an intentionally broken function

| File | What it does |
| --- | --- |
| [`examples/pagination.py`](../examples/pagination.py) | Count pages when the final page is full or partial. |
| [`examples/shipping.py`](../examples/shipping.py) | Apply free delivery at the exact order threshold. |
| [`examples/coupons.py`](../examples/coupons.py) | Combine coupon activity and expiration conditions. |
| [`examples/discount.py`](../examples/discount.py) | Cap a percentage discount at Rs 500. |
| [`examples/timesheet.py`](../examples/timesheet.py) | Combine hours and extra minutes. |
| [`examples/median.py`](../examples/median.py) | Average the middle values of an even-length sorted list. |
| [`examples/inventory.py`](../examples/inventory.py) | Distinguish returned stock from units sold. |
| [`examples/attendance.py`](../examples/attendance.py) | Include the cutoff score of 75. |
| [`examples/batches.py`](../examples/batches.py) | Count complete groups while ignoring the remainder. |
| [`examples/access.py`](../examples/access.py) | Enforce both the lower and upper age limits. |
| [`examples/tags.py`](../examples/tags.py) | Normalize tag text and count repeat occurrences. |
| [`examples/slug.py`](../examples/slug.py) | Turn irregular whitespace into a lowercase URL slug. |
| [`examples/contacts.py`](../examples/contacts.py) | Filter active contacts and keep the first occurrence of each address. |
| [`examples/restock.py`](../examples/restock.py) | Find and sort products at or below the reorder point. |
| [`examples/queue.py`](../examples/queue.py) | Select the first open ticket, including a ticket whose ID is zero. |
| [`examples/orders.py`](../examples/orders.py) | Filter by region and shipment state before accumulating order totals. |
| [`examples/inputs/demo-input.json`](../examples/inputs/demo-input.json) | Load the voting-age boundary as a custom function with two groups of tests. |
| [`examples/inputs/mean-demo.json`](../examples/inputs/mean-demo.json) | Compare models on a synthetic average calculation. |

## Find the relevant regression test

| File | What it does |
| --- | --- |
| [`tests/test_pilot.py`](../tests/test_pilot.py) | Check the core search, feedback, input handling and holdout veto. |
| [`tests/test_lab.py`](../tests/test_lab.py) | Check which functions, input types and operations the validator accepts. |
| [`tests/test_compare.py`](../tests/test_compare.py) | Check that offline search and model ranking keep separate results. |
| [`tests/test_generation.py`](../tests/test_generation.py) | Exercise full-function drafts, feedback and retesting. |
| [`tests/test_groq.py`](../tests/test_groq.py) | Check provider selection, consent and credential handling with simulated responses. |
| [`tests/test_practical.py`](../tests/test_practical.py) | Exercise loops, strings, containers and larger functions under the interpreter limits. |
| [`tests/test_practical_benchmark.py`](../tests/test_practical_benchmark.py) | Compare recorded practical solutions against independent calculations. |
| [`tests/test_recorded.py`](../tests/test_recorded.py) | Recheck recorded solutions to the original exercises on extra inputs. |
| [`tests/test_projects.py`](../tests/test_projects.py) | Check the project scanner, pricing rule, multi-file changes and failure recovery. |
| [`tests/test_reviews.py`](../tests/test_reviews.py) | Exercise developer decisions, revisions, stale targets and rollback in temporary copies. |
| [`tests/test_policy.py`](../tests/test_policy.py) | Detect new write paths and forbidden command-line approval shortcuts. |
| [`tests/test_dashboard.py`](../tests/test_dashboard.py) | Exercise actual requests to a temporary local server. |
| [`tests/browser_smoke.py`](../tests/browser_smoke.py) | Drive Chrome through isolated dashboard examples and check responsive layouts. |
| [`tests/test_packaging.py`](../tests/test_packaging.py) | Check public exports, Git exclusions, links and read-only demo content. |

## Explore the project documentation

| File | What it does |
| --- | --- |
| [`README.md`](../README.md) | Start here for the checkout demo, setup and supported scope. |
| [`docs/DEMO.md`](../docs/DEMO.md) | Walk through short demonstrations using bundled data. |
| [`docs/GUIDE.md`](../docs/GUIDE.md) | Use custom inputs, compare models and interpret benchmark results. |
| [`docs/PROJECTS.md`](../docs/PROJECTS.md) | Prepare a small Python project and understand the test adapter. |
| [`docs/CODEMAP.md`](../docs/CODEMAP.md) | Locate a file by its role in a repair. |
| [`CHANGELOG.md`](../CHANGELOG.md) | Trace the milestones from the original exercises to multi-file repair. |
| [`AGENTS.md`](../AGENTS.md) | Read the mandatory approval and repository maintenance rules. |
| [`LICENSE`](../LICENSE) | Read the MIT license terms. |

## Replay public results

| File | What it does |
| --- | --- |
| [`docs/reports/PatchPilot-Review.html`](../docs/reports/PatchPilot-Review.html) | Explore the original offline and Qwen ranking comparison. |
| [`docs/reports/benchmark.json`](../docs/reports/benchmark.json) | Inspect the underlying original search and ranking results. |
| [`docs/reports/Generation-Review.html`](../docs/reports/Generation-Review.html) | Inspect Qwen drafts for the original ten exercises. |
| [`docs/reports/generation.json`](../docs/reports/generation.json) | Read the recorded full-function attempts as structured data. |
| [`docs/reports/Practical-Review.html`](../docs/reports/Practical-Review.html) | Compare the two methods on the six data-processing exercises. |
| [`docs/reports/practical.json`](../docs/reports/practical.json) | Read the underlying practical comparison results. |
| [`docs/reports/Model-Comparison.html`](../docs/reports/Model-Comparison.html) | Compare Qwen and Groq on a single synthetic average. |
| [`docs/reports/Project-Review.html`](../docs/reports/Project-Review.html) | Explore the Parcel Shop call paths and two proposed changes. |
| [`docs/reports/project.json`](../docs/reports/project.json) | Inspect the saved project snapshot evidence and proposed diff. |

## Preview the interface

| File | What it does |
| --- | --- |
| [`docs/images/projects.png`](../docs/images/projects.png) | See the Parcel Shop test counts and the proposed lines. |
| [`docs/images/workbench.png`](../docs/images/workbench.png) | Compare two approaches to page counting. |
| [`docs/images/benchmark.png`](../docs/images/benchmark.png) | Compare first attempts and final outcomes on ten exercises. |
| [`docs/images/developer-review.png`](../docs/images/developer-review.png) | Preview a pending single-function review. |
| [`docs/images/generated-median.png`](../docs/images/generated-median.png) | See the new median branch proposed by Qwen. |
| [`docs/images/model-comparison.png`](../docs/images/model-comparison.png) | See the two model responses on the average task. |
| [`docs/images/practical.png`](../docs/images/practical.png) | Inspect the tag counter comparison. |

## Maintain and package the repository

| File | What it does |
| --- | --- |
| [`.gitignore`](../.gitignore) | Keep working copies, review history, local configuration and personal exports out of Git. |
| [`.gitattributes`](../.gitattributes) | Preserve source line endings across platforms and classify generated reports. |
| [`.github/workflows/tests.yml`](../.github/workflows/tests.yml) | Run the Python tests and offline demonstrations on Windows and Ubuntu. |
| [`tools/package_release.py`](../tools/package_release.py) | Build an export from the explicit list of public files. |
