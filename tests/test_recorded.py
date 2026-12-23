"""Independent edge cases for the bundled recorded proposals, with no Qwen dependency."""
import json
from itertools import product, combinations_with_replacement
from statistics import median
import unittest

from pilot import lab
from pilot.cases import CLASSIC, ROOT


INPUTS = {
    "pagination":(list(product(range(0,41),range(1,10))), lambda n,p: (n+p-1)//p),
    "shipping":([(n,) for n in [25,1024,2998,3000,3001,3699,100000]],lambda n:0 if n>=3000 else 180),
    "coupons":(list(product([True,False],repeat=2)),lambda a,e:a and not e),
    "discount":([(n,) for n in range(0,13023,31)],lambda n:min(n//10,500)),
    "timesheet":(list(product(range(0,24),[0,1,5,34,58,59])),lambda h,m:h*60+m),
    "median":([(list(seq),) for size in range(1,8) for seq in combinations_with_replacement([-8,-1,0,3,4],size)],median),
    "inventory":([(n,u,r) for n in range(1,14) for u in range(n+1) for r in [False,True]],
                 lambda n,u,r:n+u if r else n-u),
    "attendance":([(n,) for n in range(0,101)],lambda n:n>=75),
    "batches":(list(product(range(0,42),range(1,14))),lambda n,s:n//s),
    "access":([(n,) for n in range(0,101)],lambda n:18<=n<=65)
}


class RecordedProposals(unittest.TestCase):
    def test_recorded_proposals_against_independent_rules(self):
        records = json.loads((ROOT / "docs" / "reports" / "generation.json").read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in records], list(CLASSIC))
        self.assertEqual(sum(r["status"] == "verified" for r in records), 9)
        self.assertEqual([r["id"] for r in records if r["status"] != "verified"], ["discount"])
        for result in records:
            key = result["id"]
            with self.subTest(key=key):
                self.assertEqual(result["mode"], "generate")
                self.assertNotIn("ref", result)
                if result["status"] != "verified":
                    self.assertFalse(result["patch"])
                    continue
                self.assertEqual(result["patch"], result["steps"][-1]["diff"])
                source = result["steps"][-1]["source"]
                lab.validate_replacement(result["source"], source)
                fn = lab.validate(source)
                cases, expected = INPUTS[key]
                for args in cases:
                    actual, want = lab.evaluate(fn, args), expected(*args)
                    self.assertIs(type(actual), type(want))
                    self.assertEqual(actual, want, (key, args))
