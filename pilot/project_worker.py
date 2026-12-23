"""Isolated project diagnostics, bounded search and full-suite replay."""
from itertools import combinations
import ast
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot.edits import proposals
from pilot.project_tests import ProjectSuite, check, test_file, prepare

MAX_OPTIONS = 36
MAX_TRIALS = 96


def groups(suite):
    visible = [k for k in suite.tests if k not in suite.holdout]
    final = [k for k in suite.tests if k in suite.holdout]
    baseline = suite.run(visible)
    if not final and len(visible) > 1 and any(not r["ok"] for r in baseline):
        passing = [r for r in baseline if r["ok"]]
        if passing:
            kept = passing[-1]
            final = [kept["call"]]
            visible.remove(kept["call"])
            baseline.remove(kept)
    return visible, final, baseline


def evidence(suite, candidate):
    visible, final, baseline = groups(suite)
    check(list(suite.tests) == list(candidate.tests), "Test discovery changed.")
    before_final = suite.run(final)
    rows = candidate.run(visible)
    holdouts = candidate.run(final) if all(r["ok"] for r in rows) else []
    regressions = [b["call"] for b, a in zip(baseline+before_final, rows+holdouts)
                   if b["ok"] and not a["ok"]]
    passed = bool(baseline and any(not r["ok"] for r in baseline) and
                  holdouts and all(r["ok"] for r in rows+holdouts) and not regressions)
    return dict(baseline=baseline, visible=rows, original_final=before_final, final=holdouts,
                regressions=regressions, passed=passed)


def edits(suite, baseline):
    traces = [r["trace"] for r in baseline if not r["ok"]]
    keys = list(dict.fromkeys(fn for trace in traces for fn in reversed(trace)))
    groups = []
    for key in keys[:16]:
        path, fn = suite.nodes[key]
        lines = suite.sources[path].splitlines(keepends=True)
        first, end = fn.lineno - 1, fn.end_lineno
        original = "".join(lines[first:end]).replace("\r\n", "\n")
        if len(original) > 8000:
            continue

        def validate(source, candidate):
            node = ast.parse(candidate).body[0]
            check(ast.dump(node.args) == ast.dump(fn.args) and node.name == fn.name,
                  "The function signature changed.")
            prepare(node, suite.scopes[path], suite.nodes, suite.constants)

        options = []
        for edit in proposals(original, validator=validate):
            if " · " in edit.label:
                continue
            new = edit.source.splitlines()
            changed = [i for i, line in enumerate(original.splitlines()) if new[i] != line]
            if len(changed) != 1:
                continue
            i = changed[0]
            n = first+i
            old = lines[n]
            line = new[i] + old[len(old.rstrip("\r\n")):]
            options.append(dict(path=path, function=key, line=n+1, before=old, after=line,
                                label=edit.label.split("  ", 1)[-1]))
        if options:
            groups.append(options)
    # Round robin prevents one long caller from using all the slots ahead of its callees.
    return [opts[i] for i in range(12) for opts in groups if i < len(opts)][:MAX_OPTIONS]


def overlay(sources, options):
    updated = sources.copy()
    for edit in options:
        path = edit["path"]
        lines = updated[path].splitlines(keepends=True)
        n = edit["line"]-1
        check(lines[n] == edit["before"], "Ambiguous project edit.")
        lines[n] = edit["after"]
        updated[path] = "".join(lines)
    return updated


def search(suite, visible, baseline, options):
    """Choose non-regressing improvements. Try interacting pairs if neither helps alone."""
    selected, attempts, tried = [], 0, set()
    score = sum(r["ok"] for r in baseline)
    passing = {r["call"] for r in baseline if r["ok"]}
    while attempts < MAX_TRIALS and len(selected) < 4:
        occupied = {(e["path"], e["line"]) for e in selected}
        free = [e for e in options if (e["path"], e["line"]) not in occupied]
        best = None
        for size in (1, 2):
            if len(selected) + size > 4:
                break
            for choice in combinations(free, size):
                if attempts >= MAX_TRIALS:
                    break
                if len({(e["path"], e["line"]) for e in choice}) != size:
                    continue
                trial = selected + list(choice)
                token = tuple(sorted(options.index(e) for e in trial))
                if token in tried:
                    continue
                tried.add(token)
                attempts += 1
                current = ProjectSuite(overlay(suite.sources, trial))
                rows = current.run(visible)
                successes = {r["call"] for r in rows if r["ok"]}
                if successes == set(visible):
                    return trial, attempts
                if passing.issubset(successes) and len(successes) > score:
                    best, score = (trial, successes), len(successes)
            if best:
                break
        if not best:
            break
        selected, passing = best
    return [], attempts


def inventory(sources):
    """Still show the project structure when tests or dependencies are outside the subset."""
    files, findings = [], []
    for path, source in sources.items():
        item = dict(path=path, role="Tests" if test_file(path) else "Source", imports=[], functions=0,
                    symbols=[])
        files.append(item)
        try:
            tree = ast.parse(source)
        except (SyntaxError, RecursionError, ValueError) as exc:
            findings.append(f"{path} · line {getattr(exc, 'lineno', '?')} · {getattr(exc, 'msg', 'Invalid Python')}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if not isinstance(node, ast.ClassDef):
                    item["functions"] += 1
                if len(item["symbols"]) < 24:
                    item["symbols"].append(f"{node.name} · L{node.lineno}")
            elif isinstance(node, (ast.Import, ast.ImportFrom)) and len(item["imports"]) < 24:
                item["imports"].append(ast.unparse(node)[:160])
    return dict(files=files, findings=findings)


def work(request):
    sources = request["sources"]
    if request.get("action") == "inventory":
        return inventory(sources)
    if "candidate" in request:
        return evidence(ProjectSuite(sources), ProjectSuite(request["candidate"]))
    suite = ProjectSuite(sources)
    visible, final, baseline = groups(suite)
    info = dict(files=suite.files, dependencies=suite.dependencies, tests=len(suite.tests),
                holdouts=len(final), visible=baseline, final=[], attempts=0, edits=[],
                reserved="explicit" if suite.holdout else "passing" if final else "none")
    if not visible:
        return dict(info, status="blocked", message="No visible tests found. Add a test_*.py file with a test that reproduces the bug.")
    if not any(not r["ok"] for r in baseline):
        info["final"] = suite.run(final)
        if any(not r["ok"] for r in info["final"]):
            return dict(info, status="rejected", message="A holdout fails. Add a different visible reproduction before searching.")
        return dict(info, status="clean", message="All discovered tests passed on the original project.")
    options = edits(suite, baseline)
    if request["action"] == "scan":
        return dict(info, status="failing", message="Existing tests reproduced a failure. Inspect the calls or search for a correction.",
                    choices=options)
    ids = request.get("priority", [])
    options = [options[i] for i in ids] + [e for i, e in enumerate(options) if i not in ids]
    selection, info["attempts"] = search(suite, visible, baseline, options)
    if not selection:
        return dict(info, status="unresolved", message="No passing combination found within the search limit. The source is unchanged.")
    proposed = overlay(sources, selection)
    results = evidence(suite, ProjectSuite(proposed))
    info.update(edits=selection, results=results["visible"], final=results["final"])
    if not final:
        return dict(info, status="blocked", message="Visible tests now pass. Add a separate test_holdout.py with new cases before approval.")
    if not results["passed"]:
        return dict(info, status="rejected", message="The change failed a holdout. Search stopped and approval is blocked.")
    return dict(info, status="verified", message="The full test suite passed. Review every change before applying.",
                candidate=proposed, evidence=results)


if __name__ == "__main__":
    try:
        print(json.dumps(work(json.load(sys.stdin))))
    except (ValueError, TypeError, KeyError, SyntaxError, RecursionError, OverflowError, IndexError) as exc:
        print(json.dumps({"error": str(exc)[:500] or "Unsupported project structure."}))
