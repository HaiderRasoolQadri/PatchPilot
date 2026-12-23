"""Run a trusted exercise, build a static report or open the local dashboard."""
import argparse
from collections import OrderedDict
import subprocess
import sqlite3
import json
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from pilot.cases import CASES, ROOT, DESCRIPTIONS, PRACTICAL, CLASSIC
from pilot import model as local, groq, lab, projects
from pilot.engine import DEFAULT_MODEL, MODES, failed, repair, parts
from pilot.model import ModelError
from pilot.reviews import Reviews


def render(runs, token="", model=DEFAULT_MODEL):
    state = {"cases": {k: v.title for k, v in CASES.items()},
             "runs": runs, "token": token, "model": model, "descriptions": DESCRIPTIONS,
             "cloudModels": groq.MODELS}
    state["practical"] = list(PRACTICAL)
    if token:
        # Only public examples may become editor presets. Each group stays JSON text
        # to preserve distinctions such as 4 vs 4.0 when passed through JavaScript.
        state["presets"] = {key: {
            "source": (ROOT / "examples" / (key + ".py")).read_text(encoding="utf-8"),
            "goal": DESCRIPTIONS[key],
            "checks": json.dumps(case.checks, ensure_ascii=False),
            "holdout": json.dumps(case.holdout, ensure_ascii=False)}
            for key, case in PRACTICAL.items()}
    data = json.dumps(state, ensure_ascii=True).replace("<", r"\u003c")
    web = ROOT / "web"
    html = (web / "dashboard.html").read_text(encoding="utf-8")
    return (html.replace("/*STYLE*/", (web / "theme.css").read_text(encoding="utf-8"))
            .replace("/*APP*/", (web / "desk.js").read_text(encoding="utf-8"))
            .replace("/*REVIEW*/", (web / "review.js").read_text(encoding="utf-8"))
            .replace("/*PROJECT*/", (web / "project.js").read_text(encoding="utf-8"))
            .replace("/*STATE*/null", data, 1))


def create_server(port, model, *, review_root=ROOT):
    reviews = Reviews(review_root, model)
    token = secrets.token_urlsafe(24)
    recent = OrderedDict()
    lock = Lock()

    def remember(result, custom=None):
        for _, run in parts(result):
            if run and run["status"] == "verified":
                run["ref"] = secrets.token_urlsafe(12)
                recent[run["ref"]] = (run, custom)
                if len(recent) > 32:
                    recent.popitem(last=False)
        return result

    initial = render([remember(repair("tags"))], token, model)

    class Handler(BaseHTTPRequestHandler):
        def send_data(self, status, body, mime="application/json"):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != address:
                return self.send_error(404)
            if self.path == "/health":
                return self.send_data(200, json.dumps({"ready": local.available(model)}))
            if self.path != "/":
                return self.send_error(404)
            self.send_data(200, initial, "text/html")

        def do_POST(self):
            if (self.path not in ("/repair", "/explain", "/review", "/groq-check", "/project") or self.headers.get("Host") != address
                    or self.headers.get("X-Run-Token") != token):
                return self.send_error(403)
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= lab.MAX_REQUEST:
                    raise ValueError("Keep requests below 128 KiB.")
                data = json.loads(self.rfile.read(length), object_pairs_hook=lab.unique_object)
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object.")
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.send_data(400, json.dumps({"error": "Expected a JSON object up to 128 KiB."}))
            if not lock.acquire(blocking=False):
                return self.send_data(409, json.dumps({"error": "Another run is active. Try again shortly."}))
            try:
                if self.path == "/review":
                    result = reviews.dispatch(data, recent)
                elif self.path == "/project":
                    action = data.get("action")
                    if data == {"action": "list"}:
                        result = {"names": projects.names(reviews.root)}
                    else:
                        fields = {"action", "name"}
                        if action == "repair":
                            fields |= {"version", "mode"}
                            if data.get("mode") not in ("offline", "ollama") or not isinstance(data.get("version"), str):
                                raise ValueError("Choose a local method and scan the project first.")
                        if set(data) != fields or action not in ("scan", "repair"):
                            raise ValueError("Invalid project request.")
                        result, record = projects.inspect(
                            reviews.root, data["name"], action,
                            model if data.get("mode") == "ollama" else None, data.get("version"))
                        if record:
                            result["ref"] = record["ref"] = secrets.token_urlsafe(16)
                            recent[record["ref"]] = (record, None)
                            if len(recent) > 32:
                                recent.popitem(last=False)
                elif self.path == "/groq-check":
                    result = groq.check_access(groq.target(data, model))
                elif self.path == "/explain":
                    ref = data.get("ref")
                    if not isinstance(ref, str) or ref not in recent or recent[ref][0].get("kind") == "project":
                        raise ValueError("Please rerun the repair to get a fresh explanation.")
                    target = groq.target(data, model)
                    result = {"text": local.explain_patch(recent[ref][0], target), "by": groq.label(target)}
                else:
                    if set(data) - {"id", "mode", "limit", "custom", "provider", "cloud_model", "cloud_consent"}:
                        raise ValueError("Unexpected repair request field.")
                    key = data.get("id")
                    if not isinstance(key, str) or key not in (*CASES, "custom"):
                        raise ValueError("Choose a known example or a custom function.")
                    custom = data.get("custom") if key == "custom" else None
                    result = remember(repair(key, data.get("mode"), data.get("limit", 3),
                                             groq.target(data, model), custom=custom, local_name=model), custom)
            except (ValueError, RecursionError) as exc:
                return self.send_data(400, json.dumps({"error": str(exc)}))
            except ModelError as exc:
                return self.send_data(502, json.dumps({"error": str(exc)}))
            except sqlite3.Error:
                return self.send_data(503, json.dumps({"error": "Review history unavailable. Check the workspace before retrying."}))
            except (OSError, subprocess.SubprocessError):
                return self.send_data(500, json.dumps({"error": "Local operation failed or timed out. Check review history before retrying."}))
            finally:
                lock.release()
            self.send_data(200, json.dumps(result))

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    address = f"127.0.0.1:{server.server_port}"
    return server


def serve(port, model, launch):
    with create_server(port, model) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Open {url}  |  Ctrl+C to stop", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--project", help="Name of a project in workspace/projects or parcel_shop")
    parser.add_argument("--scan-only", action="store_true", help="Run existing tests without searching for edits")
    group.add_argument("--case", choices=CASES)
    group.add_argument("--all", action="store_true", help="Benchmark all bundled examples")
    group.add_argument("--practical", action="store_true", help="Run the six practical examples")
    group.add_argument("--classic", action="store_true", help="Run the original ten examples")
    group.add_argument("--custom", type=Path, help="JSON file with source, checks, holdout and optional goal")
    parser.add_argument("--mode", choices=MODES, default="offline")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--groq-model", choices=groq.MODELS, help="Select a Groq model for AI tasks")
    parser.add_argument("--allow-cloud", action="store_true",
                        help="Send source, goal, visible examples, drafts and retry feedback to Groq")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--report", type=Path, help="Create an offline HTML report")
    parser.add_argument("--json", type=Path, help="Write machine-readable results")
    parser.add_argument("--limit", type=int, default=3, choices=range(1, 7))
    args = parser.parse_args()
    if bool(args.groq_model) != args.allow_cloud or (args.groq_model and args.mode == "offline"):
        parser.error("Groq needs an AI mode, --groq-model and --allow-cloud. This sends source, goal, "
                     "visible examples, drafts and feedback to Groq. Keep sensitive data local.")
    if args.mode == "models" and not args.groq_model:
        parser.error("Compare models requires --groq-model and --allow-cloud.")
    target = groq.Groq(args.groq_model) if args.groq_model else args.model
    for path, suffix in ((args.report, ".html"), (args.json, ".json")):
        if path and (path.suffix.lower() != suffix or path.is_symlink() or path.exists()):
            parser.error(f"Choose a new {suffix} file. Existing outputs are never overwritten.")
    if args.scan_only and not args.project:
        parser.error("--scan-only needs --project.")
    if args.project is not None:
        if (args.groq_model or args.mode not in ("ollama", "offline") or args.report or args.limit != 3
                or (args.scan_only and args.mode != "offline")):
            parser.error("Projects support offline or local ollama ranking and optional --json only.")
        summary, _ = projects.inspect(ROOT, args.project, "scan" if args.scan_only else "repair",
                                      args.model if args.mode == "ollama" else None)
        print(f"{args.project} · {len(summary['files'])} files · {summary['tests']} tests · {summary['status']}")
        for row in summary["visible"]:
            print("PASS" if row["ok"] else "FAIL", row["call"], "→", ", ".join(row["trace"]))
        print(summary["message"])
        if summary.get("diff"):
            print(summary["diff"])
        if args.json:
            with args.json.open("x", encoding="utf-8") as output:
                json.dump(summary, output, indent=2)
        if summary["status"] not in ("clean", "verified"):
            sys.exit(1)
        return
    if not (args.case or args.custom or args.all or args.practical or args.classic or args.report or args.json):
        if args.mode != "offline" or args.limit != 3:
            parser.error("Choose --case or --all for CLI options. Select the mode in the dashboard.")
        return serve(args.port, args.model, not args.no_browser)
    custom = None
    if args.custom:
        if args.custom.stat().st_size > lab.MAX_REQUEST:
            parser.error("Custom file must be under 128 KiB.")
        custom = json.loads(args.custom.read_text(encoding="utf-8-sig"), object_pairs_hook=lab.unique_object)
    runs = []
    verified = {}
    errors = 0
    suite = PRACTICAL if args.practical else CLASSIC if args.classic else CASES
    for key in (["custom"] if args.custom else [args.case] if args.case else suite):
        result = repair(key, args.mode, args.limit, target, custom=custom, local_name=args.model)
        runs.append(result)
        for mode, run in parts(result):
            verified.setdefault(mode, 0)
            if run is None:
                errors += 1
                print(f"{key:12} {mode:8} {result['errors'][mode]}", file=sys.stderr)
                continue
            verified[mode] += run["status"] == "verified"
            print(f"{key:12} {mode:8} {run['status']:11} {len(failed(run['baseline']))} initially failing | "
                  f"{len(run['steps'])} attempts | {run['ms']} ms {run['model'] or ''}")
            if args.case or args.custom:
                for step in run["steps"]:
                    if "error" in step:
                        print("  Draft blocked - " + step["error"])
                    else:
                        print(f"  {step['label']}  {len(failed(step['results']))} failing")
                        if step.get("reason"):
                            print("  Model note - " + step["reason"])
                print(run["patch"] or "No verified patch.")
        if args.groq_model and result.get("error"):
            break  # Stop before another network request after a provider error.
    for mode, count in verified.items():
        print(f"{mode} verified {count}/{len(runs)}")
    if args.report:
        with args.report.open("x", encoding="utf-8") as output:
            output.write(render(runs, model=args.model))
    if args.json:
        with args.json.open("x", encoding="utf-8") as output:
            json.dump(runs, output, indent=2)
    if errors:
        sys.exit(f"{errors} comparison(s) missing a provider result." if args.groq_model else
                 f"{errors} comparison(s) missing an Ollama result.")


if __name__ == "__main__":
    try:
        main()
    except (ModelError, OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
