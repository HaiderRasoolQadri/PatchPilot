# PatchPilot change policy

## Mandatory human approval for every phase

Preserve the following invariants for all current and future providers, models, agents, CLI routes, APIs, background jobs and repair engines. They apply to PatchPilot's runtime behavior.

1. Agents may analyze, propose and test in isolation. Tests establish eligibility only. An agent, model, uploaded report, checked box, request field or CI job cannot grant write permission.
2. Only the review service may invoke the workspace writer. Resolve the latest server-side revision, target, original bytes, proposed bytes, tests, risk and fingerprints. Reject stale, failed, unverified, withdrawn or escalated proposals. Revisions invalidate previous decisions.
3. A developer must see the issue, rationale, impact, risks, exact diff and visible and holdout outcomes. Collect a fresh human desktop decision bound to that exact operation. Never add an unattended approval, test backdoor, automatic acceptance or force switch. Never automate real approval controls. Test with isolated fixtures.
4. Record the approval and recovery snapshot before changing files. Recheck the target immediately before use. Retest afterward. Only restore your own failed write if those bytes still match. A later rollback requires fresh developer approval.
5. Do not add production writes, external repository writes, commits, merges or deployments under local approval. Each new scope requires a separate explicit human authorization mechanism and tests before enabling it. Escalate ambiguity to the developer.
6. Keep working files, local history, private tests and secrets out of release packages and version control. Never include live credentials or decision capabilities in saved reports.
7. Run the full unittest suite and browser checks before releasing. Include negative tests for every new path that could change source. Protect these invariants when refactoring.

## Multi-file project boundary

- Read Python project copies only under `workspace/projects/<name>/` and the bundled public demo. Keep scans and repairs read-only. Project tests run in the restricted interpreter. Never import a submitted project or run project-provided commands on the host. Unsupported tests must block verification.
- Keep the suite and all original Python files bound to the decision. The developer approves the complete set of destinations and exact bytes once per operation. Never modify tests to make a candidate pass. Creating a demo working copy includes its original unmodified tests.
- On partial writes, recover only files still matching this operation. Never resume an interrupted write automatically. A mixed project requires manual inspection. A new source version or changed tests require a new scan and decision.
- Project mode stays local. Keep project files out of cloud calls and shared reports. Use only the bundled demo for public evidence.

## Project maintenance

- For each change, check the README, CHANGELOG, affected guide, demo, examples and tests. Update them in the same change when behavior, setup, scope or paths change. Describe the next milestone separately from delivered features.
- Keep Python logic in `pilot/`, dashboard assets in `web/`, public inputs in `examples/inputs/`, tests in `tests/`, and documentation in `docs/`. Keep local runs, logs and backup copies out of tracked folders.
- Keep recorded results labeled with the method, model and test set. Preserve prior measurements unless a new recorded run explicitly replaces them. Update related assertions and screenshots when the showcased behavior changes.
- Maintain the explicit public file list in `tools/package_release.py`. Use that script for a shareable ZIP. Check the extracted release. Never package the working directory recursively. Remove generated scratch files after verification and keep unique user work and recovery data.
- Keep Ollama available locally. Remote inference must be explicitly selected with disclosure of what leaves the computer. Keep credentials server-side and out of prompts, tests, logs, browser state, reports and releases. Never read a real key for maintenance or automated tests. Use dummy configuration in isolated tests.
