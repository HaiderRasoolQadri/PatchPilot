"""Behavior and containment checks for strings, collections and practical functions."""
import ast
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pilot import engine, groq, lab, model
from pilot.cases import ROOT
from pilot.reviews import Reviews
from run import render


def run_code(source, *args):
    return lab.evaluate(lab.validate(source), args)


def custom_case():
    return {
        "source": "def totals(rows):\n    return {}",
        "goal": "Normalize names and group amounts by name.",
        "checks": [[[[{"name": " Kai ", "amount": 2}, {"name": "kai", "amount": 7}]], {"kai": 9}],
                   [[[]], {}]],
        "holdout": [[[[{"name": "PRIVATE_TEST", "amount": 431}]], {"private_test": 431}]],
    }


TOTALS = """def totals(rows):
    out = {}
    for row in rows:
        key = row["name"].strip().lower()
        out[key] = out.get(key, 0) + row["amount"]
    return out
"""


class PythonValues(unittest.TestCase):
    def test_text_unicode_and_slicing(self):
        source = """def title_text(text: str) -> str:
    prefix = text.strip().removeprefix("title=").replace("_", " ").casefold()
    return "-".join(prefix.split())[:20]
"""
        self.assertEqual(run_code(source, " title=Straße__ MENU  "), "strasse-menu")
        self.assertEqual(run_code("def reverse(s): return s[::-1]", "𝜋café"), "éfac𝜋")

    def test_dictionary_views_membership_and_f_strings(self):
        source = """def format_rows(rows):
    labels = []
    for key, value in rows.items():
        if key.startswith("_") or value is None:
            continue
        labels.append(f"{key.upper()}={value}")
    return sorted(labels)
"""
        self.assertEqual(run_code(source, {"x": 2, "a": False, "_temp": 9, "b": None}),
                         ["A=False", "X=2"])

    def test_input_order_and_alias_access(self):
        source = """def find_item(items):
    for i, item in enumerate(items, 1):
        if item.get("ok") and "name" in item:
            return {"position": i, "value": item["name"]}
    return None
"""
        self.assertEqual(run_code(source, [{}, {"ok": True, "name": "N"}]), {"position": 2, "value": "N"})
        self.assertIsNone(run_code(source, []))

    def test_nested_loops_and_early_exit(self):
        source = """def first_positive(rows):
    result = []
    for row in rows:
        i = 0
        while i < len(row):
            if row[i] > 0:
                result.append(row[i])
                break
            i += 1
    return result
"""
        self.assertEqual(run_code(source, [[0, 2, 1], [], [-1, -3], [1]]), [2, 1])

    def test_range_zip_and_local_updates(self):
        source = """def pairs(names, counts):
    output = {}
    for name, count in zip(names, counts):
        output[name] = 0
        for i in range(count):
            output[name] += i
    return output
"""
        self.assertEqual(run_code(source, ["a", "b"], [3, 5]), {"a": 3, "b": 10})
        self.assertEqual(run_code("def replace(x):\n y = x.copy()\n y[0] = 'new'\n return y", [1]), ["new"])

    def test_comprehensions_do_not_leak_variables(self):
        source = """def clean(names):
    name = "outside"
    words = [name.strip().lower() for name in names if name.strip()]
    return [name, {word: len(word) for word in words}]
"""
        self.assertEqual(run_code(source, ["  Alice ", " ", "BOB"]), ["outside", {"alice": 5, "bob": 3}])

    def test_recursive_type_check_and_null(self):
        self.assertFalse(lab.same_value({"x":[True]}, {"x":[1]}))
        self.assertFalse(lab.same_value([{"n":1.0}], [{"n":1}]))
        self.assertTrue(lab.same_value({"a":None,"b":[]}, {"b":[],"a":None}))
        r = engine.check("def example(x): return x\n", "example", [
            (({"ok": [True]},), {"ok":[1]}), ((None,), None), (("1",), 1)])
        self.assertEqual([v["ok"] for v in r], [False, True, False])

    def test_json_inputs_are_distinct(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            lab.exercise("def f(x): return x", [[[{"a":1,"b":2}], 0]], [[[{"b":2,"a":1}], 2]])
        with self.assertRaisesRegex(ValueError, "unique"):
            lab.exercise("def f(x): return x", '[[[{"a":1,"a":2}],0]]', [[[1],0]])

    def test_conditional_none_is_a_return(self):
        self.assertIsNone(run_code("def f(x):\n if not x: return None\n return 'ok'", False))

    def test_annotations_must_be_preserved(self):
        original = "def f(x: list[str]) -> str | None: return None"
        lab.validate_replacement(original, original.replace("return None", "return x[0]"))
        for change in ["def f(x): return x[0]", "def f(x: list[str]) -> str: return x[0]"]:
            with self.assertRaises(ValueError):
                lab.validate_replacement(original, change)


class Boundaries(unittest.TestCase):
    def test_unsupported_capabilities_fail_before_running(self):
        for source in [
            "import os\ndef f(x): return x", "def f(x): return x.__class__",
            "def f(x): return x.lower", "def f(x): return x.format(1)",
            "def f(x): return getattr(x, 'lower')()", "def f(x): return open('test')",
            "def f(x): return f(x)", "def f(x): return eval(x)", "def f(x): return (lambda: 1)()",
            "def f(x): return x.__getitem__(0)", "def f(x): return x.read()",
            "def f(x: open('bad')): return x", "def f(x): return f'{x:100000000}'",
            "def f(x):\n global y\n return x", "def f(x):\n break\n return x",
            "def f(x): return [i for i in x for j in x]", "def f(x): return x.sort()",
            "def f(x):\n x['broken'] = 1\n return x", "def f(x):\n x.append(1)\n return x",
            "def f(x):\n while x:\n  import pathlib\n return x",
        ]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                lab.validate(source)

    def test_inputs_are_read_only_through_aliases(self):
        data = {"records": ["one"]}
        for stmt in ("a.append(7)", "a[0] = 7"):
            with self.assertRaisesRegex(ValueError, "read-only"):
                run_code("def f(x):\n a = x['records']\n " + stmt + "\n return x", data)
        self.assertEqual(data, {"records": ["one"]})

    def test_infinite_and_nested_loops_are_bounded(self):
        for source in ["def f(x):\n while True: pass\n return x",
                       "def f(x):\n for i in range(100):\n  for j in range(100): pass\n return x",
                       "def f(x):\n for i in range(1000000000): pass\n return 1"]:
            with self.assertRaisesRegex(ValueError, "limit|exceeds"):
                run_code(source, 1)
        row, = engine.check("def f(x):\n while x: pass\n return 0", "f", [((1,),0)])
        self.assertFalse(row["ok"])
        self.assertIn("Loop limit", row["actual"])

    def test_step_budget_is_separate(self):
        body = "def f(x):\n for i in range(1900):\n" + "  x += 1\n" * 15 + " return x"
        with self.assertRaisesRegex(ValueError, "step limit"):
            run_code(body, 0)

    def test_output_growth_and_cycles(self):
        for expr in ("'x' * 1000000000", "'%999999999s' % 1", "x.replace('', x)", "x.join(x)",
                     "list(range(300))", "[i for i in range(300)]", "[x, x] * 20"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                run_code("def f(x): return " + expr, "a"*100)
        with self.assertRaises(ValueError):
            run_code("def f(x):\n z = []\n z.append(z)\n return z", 1)

    def test_worker_never_executes_source_as_a_module(self):
        original = subprocess.run
        def inspect(cmd, **kwargs):
            self.assertIn("-I", cmd)
            self.assertNotIn("GROQ_API_KEY", kwargs["env"])
            self.assertEqual(kwargs["timeout"], 8)
            self.assertFalse((Path(kwargs["cwd"])/"subject.py").exists())
            self.assertIn("source", json.loads(kwargs["input"]))
            return original(cmd, **kwargs)
        with patch("pilot.engine.subprocess.run", side_effect=inspect):
            self.assertEqual(engine.repair("tags")["status"], "verified")

    def test_limit_boundaries(self):
        prefix = "def f(x): return x  #"
        lab.validate(prefix.ljust(8000, "a"))
        with self.assertRaises(ValueError):
            lab.validate(prefix.ljust(8001, "a"))
        for value in [[0]*257, "1"*4097, {"z": 10**13}, [[[[[[[[[1]]]]]]]]], [list(range(255))]*10]:
            with self.assertRaises(ValueError):
                lab.bounded(value)
        with self.assertRaises(ValueError):
            lab.validate("def f(x):\n" + " x += 1\n"*160 + " return x")


class PracticalRepairs(unittest.TestCase):
    def test_more_than_two_thousand_characters_and_full_review(self):
        result = engine.repair("orders")
        self.assertEqual(result["status"], "verified")
        self.assertGreater(len(result["source"]), 2000)
        self.assertGreater(len(list(ast.walk(lab.validate(result["source"])))), 140)
        self.assertIn("row_region != selected", result["patch"])
        result["ref"] = "local-fixture"
        with tempfile.TemporaryDirectory() as tmp, patch("pilot.approval.desktop_vote", return_value=False) as vote:
            store = Reviews(tmp)
            doc = store.dispatch({"action":"start","ref":result["ref"]}, {result["ref"]:(result,None)})
            self.assertEqual(doc["state"], "pending")
            self.assertIn("products", doc["diff"])
            self.assertTrue(all(row["ok"] for row in doc["evidence"]["final"]))
            request = dict(action="apply", id=doc["id"], actor="Reviewer", tag=doc["tag"],
                           reviewed=True, fingerprint=doc["fingerprint"])
            cancelled = store.dispatch(request, {})
            self.assertEqual(cancelled["state"], "pending")
            self.assertFalse((Path(tmp)/"workspace").exists())
            vote.return_value = True
            applied = store.dispatch({**request,"tag":cancelled["tag"]}, {})
            file = Path(tmp)/"workspace"/"orders.py"
            self.assertEqual(file.read_text(encoding="utf-8"), doc["candidate"])
            vote.return_value = False
            store.dispatch({**request,"action":"rollback","tag":applied["tag"]}, {})
            self.assertTrue(file.exists())
            self.assertEqual(vote.call_count, 3)

    def test_nested_visible_and_private_data_for_both_providers(self):
        with patch("pilot.model.chat", return_value=json.dumps({"source":TOTALS,"reason":"Group rows."})) as calls:
            pair = engine.repair("custom","models",1,groq.Groq(groq.MODELS[0]),custom=custom_case())
        self.assertEqual(calls.call_count, 2)
        for side in ("groq", "local"):
            self.assertEqual(pair[side]["status"], "verified")
        self.assertNotIn("PRIVATE_TEST", str(calls.call_args_list))
        self.assertNotIn("431", str(calls.call_args_list))

    def test_wrong_nested_type_blocks_review(self):
        custom = {"source":"def ok(x): return {}", "checks":[[[1], {"valid":[True]}]],
                  "holdout":[[[2], {"valid":[True]}]]}
        reply = 'def ok(x): return {"valid":[True if x == 1 else 1]}'
        with patch("pilot.model.chat", return_value=json.dumps({"source":reply,"reason":"test"})) as chat:
            r = engine.repair("custom","generate",3,custom=custom)
        self.assertEqual(r["status"], "rejected")
        self.assertFalse(r["patch"])
        chat.assert_called_once()

    def test_text_is_escaped_when_rendered(self):
        r = engine.repair("custom",custom={"source":"def echo(x): return x",
            "checks":[[["</script><b>text</b>"],"wrong"]], "holdout":[[["x"],"x"]]})
        self.assertNotIn("</script><b>text</b>", render([r]))

    def test_focused_change_builds_and_tests_the_complete_function(self):
        change = {"before": "row_region == selected", "after": "row_region != selected",
                  "reason": "Ignore nonmatching regions."}
        with patch("pilot.model.chat", return_value=json.dumps(change)) as chat:
            run = engine.repair("orders", "generate", 1)
        self.assertEqual(run["status"], "verified")
        self.assertEqual(run["steps"][0]["label"], "Focused edit")
        self.assertEqual(run["steps"][0]["source"], run["source"].replace(change["before"], change["after"]))
        self.assertTrue(run["holdout"])
        self.assertNotIn("PRIVATE", str(chat.call_args))
        self.assertIn("before", chat.call_args.args[0]["format"]["properties"])

    def test_focused_change_rejects_ambiguous_missing_and_unsafe_edits(self):
        for old, new in [("selected", "other"), ("absent substring", "x"),
                         ("row_region == selected", "open('oops')"),
                         ("summarize_orders", "changed_signature")]:
            with self.subTest(old=old), patch("pilot.model.chat", return_value=json.dumps(
                    {"before":old, "after":new, "reason":"sample"})):
                run = engine.repair("orders", "generate", 1)
                self.assertEqual(run["status"], "unresolved")
                self.assertIn("error", run["steps"][0])
                self.assertFalse(run["patch"])

    def test_focused_review_targets_latest_proposal_and_rechecks(self):
        source = (ROOT / "examples/orders.py").read_text(encoding="utf-8")
        previous = source.replace("row_region == selected", "row_region != selected")
        response = {"before":"if not selected or row_region != selected",
                    "after":"if selected == '' or row_region != selected", "reason":"Use explicit empty text."}
        with patch("pilot.model.chat", return_value=json.dumps(response)) as chat:
            code, reason = model.generate(source, [], "test", "qwen2.5:3b",
                {"previous_proposal":previous,"developer_feedback":"Show the empty string."})
        self.assertIn("Show the empty string", str(chat.call_args))
        self.assertIn("selected == ''", code)
        self.assertNotIn("row_region == selected", code)
        lab.validate_replacement(source, code)
