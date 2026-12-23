"""Independent reference calculations for the six public, recorded Phase 4 repairs."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import tempfile
import unittest

from pilot import lab
from pilot.cases import PRACTICAL, ROOT
from pilot.reviews import Reviews


def scenarios(key):
    if key == "tags":
        for raw in product(["", " Cat ", "CAT", " NiÑo"], repeat=3):
            yield (list(raw),), dict(Counter(t.strip().lower() for t in raw if t.strip()))
    elif key == "slug":
        for first, second, gap in product(["Word", "blue", "", "ÉTÉ"], ["Task", "APP", "1", ""], [" ", "\t", " \n "]):
            yield (f" {first}{gap}{second} ",), "-".join(filter(None, (first.lower(), second.lower())))
    elif key == "contacts":
        for raw in product([{}, {"active":True,"email":" A@X.IO "}, {"active":True,"email":"a@x.io"},
                            {"active":False,"email":"b@x.io"}, {"active":True,"email":"C@X.IO"}], repeat=3):
            addresses = [d["email"].strip().lower() for d in raw if d.get("active")]
            yield (list(raw),), list(dict.fromkeys(addresses))
    elif key == "queue":
        for states in product(["open", "closed", "pending", None], repeat=3):
            rows = [dict(id=i, status=s) if s else {} for i,s in enumerate(states)]
            yield (rows,), states.index("open") if "open" in states else None
    elif key == "restock":
        for a, b, c, limit in product(range(4), range(4), range(4), range(3)):
            yield ({"Y":b, "X":a, "Z":c}, limit), [k for k,n in zip("XYZ", (a,b,c)) if n <= limit]
    elif key == "orders":
        for region, status, qty, discount, code, price in product(
                ["North", "east", " NORTH "], ["shipped", "SHiPPED", "packed"],
                [0, 1, 2], [-1, 0, 15], [" abc ", ""], [10, 30]):
            row = dict(region=region, status=status, qty=qty, discount_cents=discount, sku=code, unit_cents=price)
            ignored = region == "east" or status == "packed"
            accepted = not ignored and qty > 0 and bool(code) and 0 <= discount <= qty * price
            rejected = not ignored and not accepted
            units = qty if accepted else 0
            amount = qty * price - discount if accepted else 0
            yield ([row], "north"), {
                "region":"north", "units":units, "net_cents":amount,
                "lines":{"accepted":int(accepted),"rejected":int(rejected),"ignored":int(ignored)},
                "products":[{"sku":"ABC","units":units,"net_cents":amount}] if accepted else []
            }


class PracticalBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "docs" / "reports" / "practical.json"
        cls.pairs = json.loads(path.read_text(encoding="utf-8"))

    def test_historical_sources_and_extra_inputs(self):
        self.assertEqual([pair["id"] for pair in self.pairs], list(PRACTICAL))
        tested = 0
        for pair in self.pairs:
            key = pair["id"]
            for method in ["offline","generate"]:
                run = pair[method]
                self.assertNotIn("ref", run)
                self.assertEqual(run["status"], "verified")
                self.assertEqual(run["source"], (ROOT / run["file"]).read_text(encoding="utf-8"))
                self.assertEqual(run["patch"], run["steps"][-1]["diff"])
                fn = lab.validate(run["steps"][-1]["source"])
                for args, expected in scenarios(key):
                    self.assertTrue(lab.same_value(lab.evaluate(fn, args), expected), (key, method, args))
                    tested += 1
        self.assertEqual(tested, 2 * (64 + 48 + 125 + 64 + 192 + 324))

    def test_all_recorded_candidates_stop_at_human_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Reviews(tmp)
            for pair in self.pairs:
                for method in ["offline","generate"]:
                    ref = method + "-" + pair["id"]
                    run = {**pair[method], "ref":ref}
                    doc = service.dispatch({"action":"start", "ref":ref}, {ref:(run,None)})
                    self.assertEqual(doc["state"], "pending")
                    self.assertTrue(doc["evidence"]["passed"])
                    self.assertFalse((Path(tmp)/"workspace").exists())

    def test_public_report_has_no_decision_capability(self):
        page = (ROOT / "docs" / "reports" / "Practical-Review.html").read_text(encoding="utf-8")
        state = json.loads(page.split("const state=",1)[1].split(";\n",1)[0])
        self.assertFalse(state["token"])
        self.assertNotIn("presets", state)
        self.assertNotIn('"ref":', json.dumps(state))
        self.assertEqual(state["runs"], self.pairs)
