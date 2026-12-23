# PatchPilot changelog

## Unreleased

- Linked every public file to a one-line explanation in the [file guide](docs/CODEMAP.md).
- Added the MIT license to the repository and both public export formats.
- Reorganized the README around a two-minute checkout demonstration, with links to recorded results, scope and approval rules.
- Added a local source folder export with the same public files as the release ZIP. Added checks for private files, Git exclusions and preservation of existing exports.
- Fixed Windows checkout line endings so the demo matches its recorded source snapshot. Added the offline multi-file demonstration to CI.

## 5.0 · Multi-file Python projects

- Added the Projects dashboard and `--project` command. Scan local Python files, inspect imports and functions, and trace failing tests across modules.
- Added a restricted adapter for simple unittest methods and plain assertions. Unsupported code blocks verification. Local project mode supports offline search and optional Qwen ranking.
- Added bounded search for interacting edits across source files. Tests remain unchanged. A holdout failure vetoes the whole proposal.
- Extended review to an exact project snapshot with all destinations, hashes, before and after results, a fresh desktop decision, recovery records and guarded rollback.
- Added [Parcel Shop](docs/reports/Project-Review.html), a read-only demo showing the two-file fix. Added native unittest comparison for this public fixture, regression checks for partial writes and Chrome checks for the project workflow.

## 4.0 · Practical Python repairs

- Added strings, lists, string-keyed dictionaries, nested results, basic type hints, comprehensions, bounded loops and larger functions. All examples, AI proposals and revisions now use the same restricted interpreter.
- Added six editable examples and separate practical, original and combined benchmarks. Long diffs can jump straight to the change.
- Extended offline edits to text and counter operations. On long functions, Qwen and Groq now propose a unique fragment replacement for local reconstruction and full validation.
- Added limits on loops, steps, collection growth and request size. The runner distinguishes types at every level of nested results and blocks input mutation.
- Preserved the holdout veto and mandatory human approval for each write and rollback. Added tests for long revisions, stopped approvals and both provider paths.
- Recorded six offline and six local Qwen repairs in [the new comparison](docs/reports/Practical-Review.html). Checked them on 817 more inputs per method. Groq checks for this phase used simulated responses.

## 3.0 · Optional Groq and model comparison

- Added Groq GPT-OSS 20B and 120B alongside local Qwen. Added a model-list check and explicit cloud confirmation on the dashboard and CLI.
- Added separate generation histories, timings and review references for each model. Ranking, explanations and requested revisions use the selected provider.
- Retained the local interpreter, holdout veto, exact-revision approval, separate desktop decision and rollback rules. Provider failures do not trigger a silent fallback.
- Recorded a public average-function comparison. Added regression checks for consent, credential isolation, provider failures and developer approval.

## 2.0 · Local function generation

- Added complete Python function generation with Qwen 2.5 3B through Ollama, including custom goals and simple numerical local variables.
- Added feedback on failed drafts, a fresh attempt after a blocked second draft, and revisions based on developer feedback. Holdout failures stop the search.
- Recorded nine verified proposals across ten examples. The discount cap remains unresolved in full generation. The older offline search solves it.
- Organized dashboard files, sample inputs, tests and public documentation. Added a public release file list and a blank configuration template for the planned Groq integration. The app still runs locally.

## 1.5 · Mandatory human review

- Added an issue summary, exact diff, impact, risk assessment and test evidence.
- Added request changes, edit and retest, rejection, separate desktop confirmation and a local decision history. Every revision requires new approval.
- Limited writes to working copies and added change detection, recovery snapshots, post-write checks and separately approved rollback.

## 1.0 · Repair workbench

- Built ten small Python bug exercises, a dashboard, command-line runs and custom inputs.
- Compared offline search with local Qwen edit ranking. Both methods solved eight exercises within three attempts.
- Added visible and held-back tests, attempt histories, JSON results and standalone HTML reports.

## Initial setup

- Checked the Windows development environment and chose a local project directory.
- Kept development local and used Python and Ollama for the first experiments.
