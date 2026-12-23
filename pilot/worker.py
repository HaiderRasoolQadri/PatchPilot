"""Check one validated function per isolated worker. Never import submitted source."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot.lab import evaluate, validate, same_value

payload = json.load(sys.stdin)
fn = validate(payload["source"])
name = payload["function"]
if fn.name != name:
    raise ValueError("Function name changed.")

results = []
for args, expected in payload["checks"]:
    try:
        actual = evaluate(fn, args)
        passed = same_value(actual, expected)
        result = repr(actual)
    except Exception as exc:
        result = f"{type(exc).__name__}: {exc}"
        passed = False
    results.append({"call": f"{name}({', '.join(map(repr, args))})",
                    "expected": repr(expected), "actual": result, "ok": passed})
print(json.dumps(results))
