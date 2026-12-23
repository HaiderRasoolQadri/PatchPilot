"""Baseline → propose → check → retry → independent verification."""
import difflib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import lab, model, groq
from .cases import CASES, DESCRIPTIONS, ROOT, Case
from .edits import Edit, proposals

DEFAULT_MODEL = "qwen2.5:3b"
MODES = ("offline", "ollama", "compare", "generate", "models")


def check(source, function, checks):
    with tempfile.TemporaryDirectory(prefix="patchpilot-") as folder:
        payload = {"function": function, "checks": checks, "source": source}
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", str(ROOT / "pilot" / "worker.py")],
            input=json.dumps(payload), cwd=folder, env=groq.worker_env(),
            capture_output=True, text=True, encoding="utf-8", timeout=8, check=True,
        )
        return json.loads(result.stdout)


def failed(rows):
    return [r for r in rows if not r["ok"]]


def repair(key, mode="offline", limit=3, model_name=DEFAULT_MODEL, *, custom=None, local_name=DEFAULT_MODEL):
    """Run one search or compare both selectors against the same source snapshot."""
    if mode not in MODES or type(limit) is not int or not 1 <= limit <= 6:
        raise ValueError("Select a supported mode and 1 to 6 attempts.")
    if mode == "models" and not isinstance(model_name, groq.Groq):
        raise ValueError("Select a Groq model to compare it with local Ollama.")
    if mode == "offline" and isinstance(model_name, groq.Groq):
        raise ValueError("Offline search needs no cloud provider.")
    if key == "custom":
        if not isinstance(custom, dict) or not isinstance(custom.get("source"), str):
            raise ValueError("Provide a function and two groups of tests.")
        source = custom["source"].replace("\r\n", "\n").rstrip("\n") + "\n"
        name, tests, final = lab.exercise(source, custom.get("checks"), custom.get("holdout"))
        case = Case(name, name, tests, final)
        filename = f"{name}.py"
    else:
        case = CASES[key]
        filename = f"examples/{key}.py"
        source = (ROOT / filename).read_text(encoding="utf-8")

    lab.validate(source)
    goal = DESCRIPTIONS.get(key, "")
    if key == "custom" and mode in ("generate", "models"):
        goal = custom.get("goal", "")
        if not isinstance(goal, str) or len(goal) > 600:
            raise ValueError("Describe the expected behavior in up to 600 characters.")
        goal = goal.strip() or "Meet the visible examples and the function's stated purpose."

    def search(selector, target=model_name):
        return _search(key, case, filename, source, selector, limit, target, goal)

    if mode not in ("compare", "models"):
        return search(mode)

    # Run independently. No draft, holdout or outcome crosses from one model to another.
    cloud = isinstance(model_name, groq.Groq)
    if mode == "models":
        tasks = [("local", "generate", local_name), ("groq", "generate", model_name)]
    else:
        tasks = [("offline", "offline", local_name),
                 ("groq" if cloud else "ollama", "ollama", model_name)]
    result = {"id": key, "mode": mode, "model": groq.label(model_name), "error": None,
              "sides": [k for k, _, _ in tasks], "errors": {}, "local_model": local_name}
    for slot, selector, target in tasks:
        try:
            result[slot] = search(selector, target)
        except model.ModelError as exc:
            result[slot] = None
            result["errors"][slot] = str(exc)
            result["error"] = " ".join(result["errors"].values())
    if all(result[k] is None for k in result["sides"]):
        raise model.ModelError(result["error"])
    return result


def parts(result):
    if result["mode"] in ("compare", "models"):
        return [(slot, result[slot]) for slot in result.get("sides", ("offline", "ollama"))]
    return [(result["mode"], result)]


def _search(key, case, filename, source, mode, limit, model_name, goal):
    start = time.monotonic()
    generating = mode == "generate"
    baseline = check(source, case.function, case.checks)
    options = [] if generating else proposals(source)
    history, steps = [], []
    run = {"id": key, "title": case.title, "file": filename, "mode": mode,
           "model": groq.label(model_name) if mode != "offline" else None, "source": source,
           "provider": "offline" if mode == "offline" else "groq" if isinstance(model_name, groq.Groq) else "ollama",
           "baseline": baseline, "steps": steps, "status": "unresolved",
           "limit": limit, "candidates": len(options), "holdout": [], "patch": ""}
    if generating:
        run.update(goal=goal, candidates=None)
    if not failed(baseline):
        run["status"] = "clean"
    for attempt in range(1, limit + 1):
        if run["status"] != "unresolved":
            break
        reason = None
        if generating:
            try:
                feedback = history[-1] if history else None
                # If the second draft was blocked, try once without anchoring on the failed code.
                fresh = len(source) <= model.FOCUS_LIMIT and attempt == 3 and "validation_error" in feedback
                if fresh:
                    feedback = {"from_scratch": True}
                code, reason = model.generate(source, baseline, goal, model_name, feedback)
                lab.validate_replacement(source, code)
                if any(code == s["source"] for s in steps):
                    raise ValueError("The same function failed previously. Use a different approach.")
                label = "Focused edit" if len(source) > model.FOCUS_LIMIT else (
                    "Fresh implementation" if fresh else "Full function")
                edit = Edit(label, code)
            except ValueError as exc:
                # A malformed draft is never sent to a worker or included as executable output.
                retry = {"attempt": attempt, "validation_error": str(exc)}
                if history and "failed_checks" in history[-1]:
                    retry["failed_checks"] = history[-1]["failed_checks"]
                    retry["tried"] = history[-1]["tried"]
                history.append(retry)
                steps.append({"label": "Draft blocked", "error": str(exc), "results": [],
                              "source": source, "diff": ""})
                continue
        else:
            if not options:
                break
            index = 0
            if mode == "ollama":
                index = model.select(source, failed(baseline), options, history, model_name)
            edit = options.pop(index)
        rows = check(edit.source, case.function, case.checks)
        delta = "".join(difflib.unified_diff(
            source.splitlines(True), edit.source.splitlines(True),
            fromfile="a/" + filename, tofile="b/" + filename, n=len(source.splitlines())))
        steps.append({"label": edit.label, "diff": delta, "source": edit.source,
                      "results": rows})
        if generating:
            steps[-1]["reason"] = reason
        if failed(rows):
            history.append({"tried": edit.source if generating else edit.label, "failed_checks": failed(rows)})
            continue
        # Never use the holdout as feedback. Reject and stop on any failure.
        run["holdout"] = check(edit.source, case.function, case.holdout)
        if failed(run["holdout"]):
            run["status"] = "rejected"
        else:
            run.update(status="verified", patch=delta)
        break
    run["diagnosis"] = explain(run)
    run["ms"] = round((time.monotonic() - start) * 1000)
    return run


def explain(run):
    """Summarize evidence from actual checks without asking the selector to justify itself."""
    if run["status"] == "clean":
        return "Every visible test already passes. No change was proposed."
    if run["status"] == "rejected":
        bad = failed(run["holdout"])[0]
        return (f"The edit passed visible tests but {bad['call']} returned {bad['actual']} "
                f"instead of {bad['expected']}. The patch was withheld.")
    if run["status"] == "unresolved":
        if run["mode"] == "generate":
            return "No generated function passed all checks within the attempt limit. Inspect the drafts or clarify the task."
        if len(run["steps"]) < run["candidates"]:
            return "The attempt limit was reached. Increase the limit to try more edits."
        return "No available edit passed all visible tests. The function may need a new branch or a different formula."
    index = next(i for i, row in enumerate(run["baseline"]) if not row["ok"])
    before = run["baseline"][index]
    after = run["steps"][-1]["results"][index]
    return (f"{before['call']} returned {before['actual']}. After the change it returns "
            f"{after['actual']}, the expected value. All {len(run['holdout'])} holdout checks passed.")
