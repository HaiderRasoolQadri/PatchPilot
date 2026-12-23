"""Only write boundary for approved Python files. The browser cannot return a desktop vote."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile

from .groq import worker_env


class Conflict(ValueError):
    """A reviewed snapshot no longer matches the target."""


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if text is not None else "absent"


def file_name(name):
    if (not re.fullmatch(r"[a-zA-Z_]\w{0,95}", name, re.ASCII)
            or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9]|__.*__)", name)):
        raise ValueError("Use a simple, non-reserved function name for local review.")
    return name + ".py"


def plain(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024
            or (not directory and (info.st_nlink != 1 or info.st_size > 32768))):
        raise Conflict("Only small regular files in a plain workspace folder can be reviewed.")


def snapshot(root, name):
    """Read exact UTF-8 bytes, including the original line endings. Never follow links."""
    if name != file_name(name.removesuffix(".py")):
        raise Conflict("Invalid file name.")
    folder = root / "workspace"
    path = folder / name
    try:
        plain(folder, True)
        plain(path)
    except FileNotFoundError:
        return None
    if path.resolve() != path or folder.resolve() != folder:
        raise Conflict("Workspace links are not allowed.")
    return path.read_bytes().decode("utf-8")


def changes(before, after, target):
    def lines(text):
        return (text or "").replace("\r\n", "\n").splitlines(keepends=True)
    delta = difflib.unified_diff(lines(before), lines(after), "a/"+target, "b/"+target, n=max(len(lines(before)), len(lines(after))))
    return "".join(line if line.endswith("\n") else line+"\n\\ No newline at end of file\n" for line in delta)


def project_name(name):
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}", name)
            or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", name)):
        raise Conflict("Use a project folder name with letters, digits, underscores or hyphens.")
    return name


def project_relative(name):
    if not isinstance(name, str) or not name.endswith(".py") or len(name.split("/")) > 7:
        raise Conflict("Invalid Python project path.")
    for part in name[:-3].split("/"):
        project_name(part)
    return name


def project_path(root, name, relative, create=False):
    parts = ["workspace", "projects", project_name(name), *project_relative(relative).split("/")]
    path = root
    for part in parts[:-1]:
        path = path / part
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
        plain(path, True)
        if path.resolve() != path:
            raise Conflict("Project directory links are forbidden.")
    return path / parts[-1]


def project_read(root, name, relative):
    try:
        path = project_path(root, name, relative)
        plain(path)
        if path.resolve() != path:
            raise Conflict("Project file links are forbidden.")
        return path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None


def _project_replace(root, name, relative, expected, new):
    """Only the review service calls this after a recorded decision for the whole set."""
    path = project_path(root, name, relative, create=expected is None)
    _publish(path, expected, new, lambda: project_read(root, name, relative))


def project_vote(root, doc, action, reviewer):
    reverse = action == "rollback"
    old, new = (doc["after"], doc["before"]) if reverse else (doc["before"], doc["after"])
    paths = doc["targets"]
    relative = "workspace/projects/" + project_name(doc["project"])
    lines = [doc["issue"], doc["reason"], doc["rationale"],
             "Tests passed for the proposed version. Rollback restores the original behavior.",
             "Snapshot SHA-256 covers the complete Python project, including tests.\n"]
    for file in paths:
        project_relative(file)
        a, b = old.get(file), new.get(file)
        lines += [relative + "/" + file, "Original SHA-256  " + digest(a), "Proposed SHA-256  " + digest(b),
                  changes(a, b, file)]
    return _ask(root, {"action": action, "reviewer": reviewer, "id": doc["id"],
                "revision": doc["revision"], "target": str(root / relative),
                "effect": f"{len(paths)} files in one project decision", "diff": "\n".join(lines),
                "risk": doc["risk"], "before": digest(json.dumps(old, sort_keys=True)),
                "after": digest(json.dumps(new, sort_keys=True))})


def desktop_vote(root, record, action, reviewer):
    """Fail closed on timeout, dismissal, unavailable display or malformed response."""
    rollback = action == "rollback"
    old, new = (record["after"], record["before"]) if rollback else (record["before"], record["after"])
    target = "workspace/" + record["file"]
    question = {
        "action": action, "reviewer": reviewer, "id": record["id"],
        "revision": record["revision"], "target": str(root / target),
        "effect": "Remove newly created file" if new is None else "Create file" if old is None else "Replace file",
        "diff": changes(old, new, target), "risk": record["risk"],
        "before": digest(old), "after": digest(new),
    }
    return _ask(root, question)


def _ask(root, question):
    nonce = secrets.token_hex(24)
    question["nonce"] = nonce
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", str(Path(__file__).with_name("confirm.py"))],
            input=json.dumps(question), capture_output=True, text=True, encoding="utf-8",
            timeout=200, cwd=root, env=worker_env())
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError("Desktop confirmation unavailable or timed out. No approval granted.") from exc
    if result.returncode:
        raise ValueError("Desktop confirmation unavailable. Check Python Tk support. No approval granted.")
    return secrets.compare_digest(result.stdout.strip(), nonce)


def _replace(root, name, expected, new):
    """Caller holds the review store's writer transaction. Recheck directly before replacement."""
    path = root / "workspace" / name
    _publish(path, expected, new, lambda: snapshot(root, name))


def _publish(path, expected, new, read):
    if read() != expected:
        raise Conflict("File changed. No overwrite allowed.")
    if new is None:
        path.unlink()
        return
    path.parent.mkdir(mode=0o700, exist_ok=True)
    plain(path.parent, True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".stage-", delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(new.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if expected is not None:
            tmp.chmod(stat.S_IMODE(path.stat().st_mode))
        if read() != expected:
            raise Conflict("File changed while staging. Review again.")
        if expected is None:
            # Exclusive creation also protects a new file created by another editor.
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
