"""Persistent human review. Tests grant eligibility only, never permission to write."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess

from . import approval, lab, model, groq, projects
from .cases import CASES, DESCRIPTIONS, ROOT
from .edits import proposals
from .engine import check, failed

OPEN = ("pending", "changes", "blocked", "escalated")
LABEL = {"apply": "applied", "rollback": "rolled_back"}
REASONS = {
    "tags": "Increment each normalized tag count once per nonblank input.",
    "slug": "Lowercasing the joined words keeps the URL consistent across mixed-case titles.",
    "contacts": "Normalize addresses to lowercase before checking for duplicates.",
    "restock": "Include stock exactly at the reorder threshold.",
    "queue": "Select the first open ticket, skipping closed and missing statuses.",
    "orders": "Skip records from other regions so they cannot inflate the selected region's totals.",
    "pagination": "Subtracting one before division avoids an extra page at exact multiples.",
    "shipping": "The threshold includes orders exactly at the free-shipping minimum.",
    "coupons": "The two eligibility conditions must hold together.",
    "discount": "A cap needs the smaller of the percentage amount and the maximum.",
    "inventory": "Returns add to stock and sales subtract from it. Check both paths.",
    "timesheet": "The minute component adds to the converted hours.",
    "attendance": "The minimum qualifying score is inclusive.",
    "batches": "Integer division counts whole batches instead of leftover items.",
}


def normalize(text):
    return text.replace("\r\n", "\n").rstrip("\n") + "\n"


def risk(source, custom):
    if re.search(r"payment|transfer|bank|credential|delete|production|payroll", source, re.I):
        return "Critical"
    if re.search(r"password|permission|access_token|auth|admin|security|encrypt", source, re.I):
        return "High"
    return "Medium" if custom or re.search(r"\b(if|for|while)\b|price|discount|redeem|stock", source) else "Low"


def verify(doc):
    # Revisions ALWAYS take the restricted interpreter route, including edits to examples.
    base = lab.validate_replacement(doc["source"], doc["candidate"])
    baseline = check(doc["source"], base.name, doc["checks"])
    visible = check(doc["candidate"], base.name, doc["checks"])
    regressions = [b["call"] for b, v in zip(baseline, visible, strict=True) if b["ok"] and not v["ok"]]
    hidden = [] if failed(visible) else check(doc["candidate"], base.name, doc["holdout"])
    passed = bool(failed(baseline) and visible and hidden and not failed(visible) and not failed(hidden))
    return dict(baseline=baseline, visible=visible, final=hidden, regressions=regressions, passed=passed)


def assess(doc, candidate):
    candidate = normalize(candidate)
    if candidate == doc["source"]:
        raise ValueError("The revision must change the original function.")
    doc["candidate"] = candidate
    before = doc["before"]
    if before is not None and "\r\n" in before:
        candidate = candidate.replace("\n", "\r\n")
    doc["after"] = candidate
    doc["diff"] = approval.changes(doc["source"], doc["candidate"], doc["file"])
    doc["risk"] = risk(doc["source"] + "\n" + candidate, doc["key"] == "custom")
    doc["evidence"] = evidence = verify(doc)
    doc["state"] = ("blocked" if not evidence["passed"] else
                    "escalated" if doc["risk"] in ("High", "Critical") else "pending")
    errors = failed(evidence["baseline"])
    if not errors:
        raise ValueError("The baseline no longer reproduces the issue.")
    first = errors[0]
    doc["issue"] = f"{first['call']} returned {first['actual']}. Expected {first['expected']}."
    doc["reason"] = doc.get("goal") or DESCRIPTIONS.get(doc["key"], "The supplied function fails its stated input and output examples.")
    doc["rationale"] = (REASONS.get(doc["key"]) if doc["revision"] == 1 else None) or (
        "This change matches every supplied expected result. Confirm that the tests cover the intended behavior."
        if evidence["passed"] else "This candidate still fails tests. Inspect the failures and revise the code.")
    if doc.get("generation_note"):
        doc["rationale"] = "AI explanation (check against the diff) · " + doc["generation_note"]
    if not evidence["passed"]:
        doc["rationale"] = "A test failed. The proposed change cannot be applied."


def fingerprint(doc):
    if doc.get("kind") == "project":
        return approval.digest(json.dumps({k: v for k, v in doc.items()
            if k not in ("state", "tag", "updated", "fingerprint", "feedback")}, sort_keys=True))
    fields = ("id", "revision", "file", "source", "before", "after", "candidate", "checks",
              "holdout", "evidence", "diff", "risk", "author", "method")
    if "generation_note" in doc:
        fields += ("generation_note", "goal")
    return approval.digest(json.dumps([doc[k] for k in fields], sort_keys=True))


class Reviews:
    def __init__(self, root=ROOT, model_name="qwen2.5:3b"):
        self.model_name = model_name
        self.root = Path(root).resolve()

    @contextmanager
    def transaction(self):
        folder = self.root / ".patchpilot"
        folder.mkdir(mode=0o700, exist_ok=True)
        approval.plain(folder, True)
        db = folder / "reviews.sqlite3"
        if db.is_symlink() or (db.exists() and (not db.is_file() or db.stat().st_nlink != 1)):
            raise ValueError("Review storage must be a local regular file.")
        with closing(sqlite3.connect(db, timeout=3)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY, ticket TEXT, origin TEXT, tag TEXT, payload TEXT,
                event TEXT, actor TEXT, note TEXT, at TEXT)""")
            yield conn

    @staticmethod
    def save(db, doc, event, actor="System", note=""):
        doc["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        doc["tag"] = secrets.token_hex(16)
        doc["fingerprint"] = fingerprint(doc)
        db.execute("INSERT INTO events(ticket,origin,tag,payload,event,actor,note,at) VALUES(?,?,?,?,?,?,?,?)",
                   (doc["id"], doc["origin"], doc["tag"], json.dumps(doc), event, actor, note, doc["updated"]))

    @staticmethod
    def latest(db, ticket):
        if not isinstance(ticket, str):
            raise ValueError("Missing review ID.")
        row = db.execute("SELECT payload FROM events WHERE ticket=? ORDER BY seq DESC LIMIT 1",
                         (ticket,)).fetchone()
        if not row:
            raise ValueError("Review not found.")
        return json.loads(row[0])

    @staticmethod
    def public(db, doc):
        result = {k: v for k, v in doc.items() if k not in ("checks", "holdout", "before", "after", "origin", "sources")}
        result["target"] = "workspace/" + doc["file"]
        if doc.get("kind") == "project":
            result.update(original_hash=projects.version(doc["before"]), new_hash=projects.version(doc["after"]),
                          creates=not doc["before"], candidate="\n".join(
                              "### "+p+"\n"+doc["after"][p] for p in doc["targets"]))
        else:
            result["original_hash"] = approval.digest(doc["before"])
            result["new_hash"] = approval.digest(doc["after"])
            result["creates"] = doc["before"] is None
        result["history"] = []
        seen = set()
        for event, actor, note, at, payload in db.execute(
                "SELECT event,actor,note,at,payload FROM events WHERE ticket=? ORDER BY seq DESC",
                (doc["id"],)):
            historical = json.loads(payload)
            version = historical["revision"]
            diff = historical["diff"] if version not in seen and version != doc["revision"] else ""
            seen.add(version)
            result["history"].append(dict(event=event, actor=actor, note=note, at=at,
                                          revision=version, diff=diff))
        return result

    def start(self, db, run, custom):
        existing = db.execute("SELECT ticket FROM events WHERE origin=? LIMIT 1", (run["ref"],)).fetchone()
        if existing:
            return self.latest(db, existing[0])
        if run.get("kind") == "project":
            return self.start_project(db, run)
        if run["status"] != "verified" or not run["patch"] or not run["holdout"]:
            raise ValueError("Only verified results can enter review.")
        key, source = run["id"], run["source"]
        if key == "custom":
            func, checks, holdout = lab.exercise(source, custom["checks"], custom["holdout"])
            name = approval.file_name(func)
        else:
            case = CASES[key]
            checks, holdout = case.checks, case.holdout
            name = approval.file_name(key)
        before = approval.snapshot(self.root, name)
        if before is not None and normalize(before) != source:
            raise ValueError("The workspace file differs from this input. Load its latest contents and retest.")
        doc = dict(id="PP-"+secrets.token_hex(5).upper(), origin=run["ref"], key=key,
                   title=run["title"], file=name, source=source, before=before, checks=checks,
                   holdout=holdout, revision=1, feedback="", method=run["model"] or "Offline search",
                   attempts=len(run["steps"]), author="Repair engine")
        if run["mode"] == "generate":
            doc.update(method="Full function", author=run["model"], goal=run["goal"],
                       generation_note=run["steps"][-1]["reason"])
        self.fresh(doc)
        assess(doc, run["steps"][-1]["source"])
        self.save(db, doc, "Verification complete")
        return doc

    def fresh(self, doc, rollback=False):
        current = approval.snapshot(self.root, doc["file"])
        if current != doc["after" if rollback else "before"]:
            raise approval.Conflict("Target changed. Preserve the new file and start a fresh review.")
        if not rollback and doc["key"] != "custom":
            path = ROOT / "examples" / doc["file"]
            if path.read_text(encoding="utf-8") != doc["source"]:
                raise approval.Conflict("Example changed. Rerun the example.")

    def revise(self, db, doc, actor, data, action):
        self.fresh(doc)
        ai = action in ("suggest", "rewrite")
        if ai and doc["state"] != "changes":
            raise ValueError("Request changes with specific feedback first.")
        target = groq.target(data, self.model_name) if ai else None
        if "generation_note" in doc:
            doc["generation_note"] = ""
        if action == "rewrite":
            doc.setdefault("goal", doc["reason"])
            candidate, note = model.generate(
                doc["source"], doc["evidence"]["baseline"], doc["goal"], target,
                {"previous_proposal": doc["candidate"], "developer_feedback": doc["feedback"]})
            doc["generation_note"] = note
        elif action == "suggest":
            options = [e for e in proposals(doc["source"]) if e.source != doc["candidate"]]
            if not options:
                raise ValueError("No alternative edit exists. Enter a manual revision.")
            which = model.select(doc["source"], failed(doc["evidence"]["baseline"]), options,
                                 [{"developer_feedback": doc["feedback"]}], target)
            candidate = options[which].source
        else:
            candidate = data.get("candidate")
        if not isinstance(candidate, str) or normalize(candidate) == doc["candidate"]:
            raise ValueError("Enter a different revision before retesting.")
        doc["revision"] += 1
        doc["author"] = groq.label(target) if ai else actor
        doc["method"] = {"rewrite": "Full function", "suggest": "Ranked edit", "revise": "Manual edit"}[action]
        assess(doc, candidate)
        self.save(db, doc, doc["method"] + " retested", actor)

    def start_project(self, db, record):
        """Never accept paths, bytes or evidence supplied by the browser."""
        name = record["project"]
        sources, creates = projects.snapshot(self.root, name)
        after = record["candidate"]
        if (sources != record["sources"] or creates != record["creates"] or set(sources) != set(after)
                or set(record["changed"]) != {p for p in sources if sources[p] != after[p]}):
            raise approval.Conflict("The project changed. Scan and test again.")
        changed = record["changed"]
        if not changed or any(projects.test_file(p) for p in changed):
            raise ValueError("Project tests cannot be patched.")
        evidence = projects.worker(sources=sources, candidate=after)
        if not evidence["passed"] or evidence != record["evidence"]:
            raise ValueError("Could not reproduce the passing project tests.")
        targets = list(after) if creates else changed
        old = {} if creates else sources
        diff = "".join(approval.changes(old.get(p), after[p], p) for p in targets)
        source_risk = risk("\n".join(sources[p] + "\n" + after[p] for p in targets), True)
        issue = " ".join(f"{r['call']} returned {r['actual']}, expected {r['expected']}."
                         for r in failed(evidence["baseline"])[:4])
        changes = {"- → +": "add the value instead of subtracting it", "+ → -": "subtract the value",
                   "> → >=": "include the value at the threshold", "< → <=": "include the boundary",
                   "== → !=": "match different values", "!= → ==": "match equal values"}
        corrections = " ".join(f"{e['function']} (line {e['line']}) should "
                               f"{changes.get(e['label'], 'use '+e['label'])}." for e in record["edits"])
        reason = "A failing calculation can propagate to its callers. Check the affected paths and test inputs."
        if creates and name == projects.DEMO:
            reason = ("The receipt overcharges a member by 850 cents. Adding the discount instead of "
                      "subtracting it adds 400 cents to the expected price. Charging delivery adds another 450 cents.")
            corrections = ("Subtract the 200-cent discount and include baskets of exactly 5,000 cents "
                           "in free delivery. The combined receipt now totals 4,800 cents.")
        doc = dict(kind="project", project=name, id="PP-"+secrets.token_hex(5).upper(),
                   file="projects/"+name, title="Project · "+name, origin=record["ref"],
                   revision=1, author="Project search", method=record["method"],
                   attempts=record["attempts"], targets=targets, changed=changed,
                   before=old, after=after, sources=sources, feedback="", diff=diff, issue=issue,
                   reason=reason, correction_diff="".join(approval.changes(sources[p], after[p], p)
                                                        for p in changed),
                   rationale=corrections+" All discovered checks now pass. Test files are unchanged.",
                   evidence=evidence, risk=source_risk, reserved=record["reserved"],
                   state="pending" if source_risk == "Medium" else "escalated")
        self.save(db, doc, "Project verification complete")
        return doc

    def project_fresh(self, doc, expected):
        try:
            current = projects.workspace(self.root, doc["project"])
        except (ValueError, OSError) as exc:
            raise approval.Conflict("Project is no longer accessible or safe.") from exc
        if current != expected:
            raise approval.Conflict("Project source or tests changed. Scan and test again.")

    def project_write(self, db, doc, action, actor):
        rollback = action == "rollback"
        old, new = (doc["after"], doc["before"]) if rollback else (doc["before"], doc["after"])
        if fingerprint(doc) != doc["fingerprint"]:
            raise ValueError("Stored project proposal changed.")
        self.project_fresh(doc, old)
        if not rollback:
            if (doc["risk"] != "Medium" or not doc["evidence"]["passed"] or
                    projects.worker(sources=doc["sources"], candidate=new) != doc["evidence"]):
                raise ValueError("Project verification failed. Start another scan.")
        if not approval.project_vote(self.root, doc, action, actor):
            self.save(db, doc, "Desktop confirmation cancelled", actor)
            return
        self.project_fresh(doc, old)
        doc["state"] = "restoring" if rollback else "applying"
        self.save(db, doc, "Developer confirmed project " + action, actor)
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        if self.latest(db, doc["id"])["tag"] != doc["tag"]:
            raise ValueError("Review changed while preparing the write.")
        current = dict(old)
        written = []
        try:
            for path in doc["targets"]:
                self.project_fresh(doc, current)
                approval._project_replace(self.root, doc["project"], path, old.get(path), new.get(path))
                written.append(path)
                if path in new:
                    current[path] = new[path]
                else:
                    del current[path]
            self.project_fresh(doc, new)
            if not rollback and projects.worker(sources=doc["sources"], candidate=new) != doc["evidence"]:
                raise ValueError("Project tests changed after application.")
            self.project_fresh(doc, new)
        except (OSError, ValueError, subprocess.SubprocessError):
            # A file can be restored only if it still contains our own exact write.
            for path in reversed(written):
                try:
                    approval._project_replace(self.root, doc["project"], path, new.get(path), old.get(path))
                except (ValueError, OSError):
                    pass
            try:
                self.project_fresh(doc, old)
                doc["state"] = "applied" if rollback else "failed"
            except approval.Conflict:
                doc["state"] = "conflict"
            self.save(db, doc, "Project operation failed. Inspect all targets and recovery data.", actor)
            return
        doc["state"] = LABEL[action]
        self.save(db, doc, "Project rollback verified" if rollback else "Project applied and retested", actor)

    def recover_project(self, db, doc):
        try:
            current = projects.workspace(self.root, doc["project"])
            if current == doc["before"]:
                doc["state"] = "rolled_back" if doc["state"] == "restoring" else "failed"
            elif current == doc["after"]:
                doc["state"] = "needs_rollback"
                if projects.worker(sources=doc["sources"], candidate=current) == doc["evidence"]:
                    doc["state"] = "applied"
            else:
                doc["state"] = "conflict"
        except (ValueError, OSError, subprocess.SubprocessError):
            doc["state"] = "conflict"
        self.save(db, doc, "Interrupted project operation. Check the recorded changes and workspace.")

    def _record_write(self, db, doc, action, actor):
        rollback = action == "rollback"
        if doc["state"] not in (("applied", "needs_rollback") if rollback else ("pending",)):
            raise ValueError("This action is unavailable for the current review state.")
        if doc.get("kind") == "project":
            return self.project_write(db, doc, action, actor)
        if fingerprint(doc) != doc["fingerprint"] or normalize(doc["after"]) != doc["candidate"]:
            raise ValueError("Stored proposal changed. Start a new review.")
        if not rollback:
            if (doc["risk"] not in ("Low", "Medium") or not doc["evidence"]["passed"]
                    or verify(doc) != doc["evidence"]):
                raise ValueError("Verification changed or failed. Start a new review.")
        self.fresh(doc, rollback)
        if not approval.desktop_vote(self.root, doc, action, actor):
            self.save(db, doc, "Desktop confirmation cancelled", actor)
            return
        self.fresh(doc, rollback)
        old, new = (doc["after"], doc["before"]) if rollback else (doc["before"], doc["after"])
        # Commit a recovery record with the exact preimage BEFORE touching the file.
        doc["state"] = "restoring" if rollback else "applying"
        self.save(db, doc, "Developer confirmed " + action, actor)
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        if self.latest(db, doc["id"])["tag"] != doc["tag"]:
            raise ValueError("Review changed while preparing the write.")
        wrote = False
        try:
            self.fresh(doc, rollback)
            approval._replace(self.root, doc["file"], old, new)
            wrote = True
            if approval.snapshot(self.root, doc["file"]) != new:
                raise approval.Conflict("File changed during verification.")
            if not rollback and verify(doc) != doc["evidence"]:
                raise ValueError("Validation after apply failed.")
            if approval.snapshot(self.root, doc["file"]) != new:
                raise approval.Conflict("File changed during testing.")
        except (OSError, ValueError, subprocess.SubprocessError):
            # Restore only bytes still identical to what we just authorized. Never clobber newer work.
            try:
                actual = approval.snapshot(self.root, doc["file"])
                if wrote and actual == new and not rollback:
                    approval._replace(self.root, doc["file"], new, old)
                actual = approval.snapshot(self.root, doc["file"])
                doc["state"] = ("rolled_back" if rollback else "failed") if actual == doc["before"] else (
                    "applied" if rollback and actual == doc["after"] else "conflict")
            except (OSError, ValueError):
                doc["state"] = "conflict"
            self.save(db, doc, "Write or recheck failed. Inspect the workspace and history.", actor)
            return
        doc["state"] = LABEL[action]
        self.save(db, doc, "Rollback verified" if rollback else "Applied and retested", actor)

    def recover(self, db, doc):
        # A restart never resumes an approval. Only reconcile the on-disk evidence.
        if doc["state"] not in ("applying", "restoring"):
            return
        if doc.get("kind") == "project":
            return self.recover_project(db, doc)
        current = approval.snapshot(self.root, doc["file"])
        if current == doc["before"]:
            doc["state"] = "rolled_back" if doc["state"] == "restoring" else "failed"
        elif current == doc["after"]:
            try:
                doc["state"] = "applied" if verify(doc) == doc["evidence"] else "needs_rollback"
            except (OSError, ValueError, subprocess.SubprocessError):
                doc["state"] = "needs_rollback"
        else:
            doc["state"] = "conflict"
        self.save(db, doc, "Interrupted operation. Check file contents before further use.")

    def dispatch(self, data, recent):
        action = data.get("action")
        with self.transaction() as db:
            if action == "list":
                rows = db.execute("SELECT payload FROM events WHERE seq IN "
                                  "(SELECT MAX(seq) FROM events GROUP BY ticket) ORDER BY seq DESC")
                tickets = []
                for row in rows.fetchall():
                    doc = json.loads(row[0])
                    self.recover(db, doc)
                    tickets.append({k:doc[k] for k in ("id","file","revision","risk","state","updated")})
                return {"tickets": tickets}
            if action == "start":
                ref = data.get("ref")
                if not isinstance(ref, str) or ref not in recent:
                    raise ValueError("Rerun the repair before opening a review.")
                doc = self.start(db, *recent[ref])
                self.recover(db, doc)
                return self.public(db, doc)
            doc = self.latest(db, data.get("id"))
            self.recover(db, doc)
            if action == "read":
                return self.public(db, doc)
            if data.get("tag") != doc["tag"]:
                raise ValueError("This review changed. Reopen it to see the latest revision.")
            actor = data.get("actor")
            if not isinstance(actor, str) or not re.fullmatch(r"[\w .@'-]{1,64}", actor.strip()):
                raise ValueError("Enter your reviewer name (1 to 64 characters).")
            actor = actor.strip()
            if action in ("apply", "rollback"):
                fields = {"action", "id", "tag", "actor", "fingerprint", "reviewed"}
                if (set(data) != fields or data["reviewed"] is not True
                        or data["fingerprint"] != doc["fingerprint"]):
                    raise ValueError("Review this exact version and acknowledge the change first.")
                try:
                    self._record_write(db, doc, action, actor)
                except approval.Conflict as exc:
                    doc["state"] = "conflict"
                    self.save(db, doc, "Workspace changed. Decision cancelled.", actor, str(exc))
            elif doc["state"] not in OPEN:
                raise ValueError("This review is closed. Rerun the repair for another proposal.")
            elif action in ("reject", "request"):
                note = data.get("note", "")
                if (not isinstance(note, str) or len(note) > 1000 or
                        (action == "request" and not note.strip())):
                    raise ValueError("Enter a change request of up to 1,000 characters.")
                doc["state"] = "rejected" if action == "reject" else "changes"
                doc["feedback"] = note.strip()
                self.save(db, doc, "Rejected" if action == "reject" else "Changes requested", actor, note.strip())
            elif action in ("revise", "suggest", "rewrite"):
                if doc.get("kind") == "project":
                    raise ValueError("Rescan the project to start a new review.")
                self.revise(db, doc, actor, data, action)
            else:
                raise ValueError("Unknown review action.")
            return self.public(db, doc)
