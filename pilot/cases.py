"""Public repair exercises. Each check is (arguments, expected result)."""
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    title: str
    function: str
    checks: list
    holdout: list


CASES = {
    "pagination": Case("Page count", "page_count", [
        ((0, 10), 0), ((1, 10), 1), ((9, 10), 1),
        ((10, 10), 1), ((11, 10), 2), ((25, 10), 3)
    ], [((3, 1), 3), ((14, 7), 2), ((13, 7), 2)]),
    "shipping": Case("Free shipping", "shipping_fee", [
        ((0,), 180), ((2999,), 180), ((3000,), 0), ((3001,), 0)
    ], [((1,), 180), ((20000,), 0)]),
    "coupons": Case("Coupon eligibility", "can_redeem", [
        ((True, False), True), ((False, False), False), ((True, True), False)
    ], [((False, True), False)]),
    "discount": Case("Discount cap", "discount", [
        ((0,), 0), ((109,), 10), ((5000,), 500), ((6000,), 500)
    ], [((4999,), 499), ((10,), 1), ((10000,), 500)]),
    "timesheet": Case("Time conversion", "total_minutes", [
        ((0, 15), 15), ((1, 0), 60), ((1, 30), 90), ((2, 5), 125)
    ], [((24, 0), 1440), ((0, 0), 0), ((1, 59), 119)]),
    "median": Case("Median of a list", "median", [
        (([1],), 1), (([1, 4, 9],), 4), (([1, 3],), 2.0)
    ], [(([0, 1, 3, 7],), 2.0)]),
    "inventory": Case("Stock movement", "remaining", [
        ((20, 4, True), 24), ((20, 4, False), 16), ((0, 2, True), 2)
    ], [((10, 10, False), 0), ((4, 0, True), 4), ((6, 3, False), 3)]),
    "attendance": Case("Attendance cutoff", "qualifies", [
        ((74,), False), ((75,), True), ((76,), True)
    ], [((0,), False), ((100,), True)]),
    "batches": Case("Full batches", "batches", [
        ((26, 10), 2), ((5, 5), 1), ((2, 8), 0)
    ], [((0, 2), 0), ((44, 7), 6)]),
    "access": Case("Age eligibility", "eligible", [
        ((17,), False), ((18,), True), ((21,), True)
    ], [((65,), True), ((66,), False)]),
}

DESCRIPTIONS = {
    "pagination": "Count pages without adding a blank page when the last page is full.",
    "shipping": "Orders of Rs 3,000 or more qualify for free shipping.",
    "coupons": "A coupon must be active and unexpired to be redeemable.",
    "discount": "Apply a 10% discount in whole rupees, capped at Rs 500.",
    "timesheet": "Convert hours and minutes into total minutes.",
    "median": "Average the middle pair when a sorted list has even length.",
    "inventory": "A return increases stock. A sale decreases it. Both paths need repair.",
    "attendance": "A score of exactly 75 should qualify.",
    "batches": "Count complete batches and ignore any remaining items.",
    "access": "Admit ages 18 through 65 inclusive. Can a one-sided check cover both limits?",
}


CLASSIC = tuple(CASES)


def _line(sku, qty, cents, discount=0, region="West", status="shipped"):
    return dict(sku=sku, qty=qty, unit_cents=cents, discount_cents=discount, region=region, status=status)


def _summary(region, accepted, ignored, rejected, units, net, products):
    return {"region": region, "lines": {"accepted": accepted, "ignored": ignored, "rejected": rejected},
            "units": units, "net_cents": net, "products": products}


PRACTICAL = {
    "tags": Case("Tag counter", "count_tags", [
        ((["Python", " sql ", "PYTHON", ""],), {"python": 2, "sql": 1}),
        (([],), {}), ((["  ", "news", "News "],), {"news": 2})
    ], [((["Été", " été ", "API"],), {"été": 2, "api": 1}), (([" ", ""],), {})]),
    "slug": Case("URL slug", "make_slug", [
        (("  Hello   World ",), "hello-world"), (("A B",), "a-b"), (("",), "")
    ], [(("Café\tMenu",), "café-menu"), (("API  V2",), "api-v2")]),
    "contacts": Case("Contact list", "contact_emails", [
        (([{"active": True, "email": "A@Example.org "}, {"active": True, "email": "a@example.org"},
           {"active": False, "email": "skip@example.org"}],), ["a@example.org"]),
        (([{"active": True}, {}],), []), (([],), [])
    ], [(([{"active": True, "email": " b@x.io"}, {"active": True, "email": "A@X.IO"},
            {"active": True, "email": "B@x.io"}],), ["b@x.io", "a@x.io"])]),
    "restock": Case("Reorder list", "restock_list", [
        (({"pens": 5, "paper": 4, "pads": 6}, 5), ["paper", "pens"]),
        (({}, 1), []), (({"blue": 0, "amber": 0}, 0), ["amber", "blue"])
    ], [(({"C": 7, "B": 1, "A": 2}, 2), ["A", "B"]), (({"C": 9}, 0), [])]),
    "queue": Case("Ticket queue", "first_open", [
        (([{"id": 1, "status": "closed"}, {"id": 8, "status": "open"}],), 8),
        (([{"id": 0, "status": "open"}],), 0), (([],), None)
    ], [(([{}, {"id": 7, "status": "pending"}],), None),
        (([{"id": 41, "status": "open"}, {"id": 4, "status": "open"}],), 41)]),
    "orders": Case("Order summary", "summarize_orders", [
        (([_line(" abc ", 2, 125, 50), _line("ABC", 1, 75), _line("X", 1, 80, region="east")], " West "),
         _summary("west", 2, 1, 0, 3, 275, [{"sku": "ABC", "units": 3, "net_cents": 275}])),
        (([_line("no", 3, 50, status="packed"), _line("", 1, 10), _line("X", 0, 5)], "west"),
         _summary("west", 0, 1, 2, 0, 0, [])),
        (([], "East"), _summary("east", 0, 0, 0, 0, 0, []))
    ], [(([_line("c", 2, 50, 100), _line("B", 1, 40), _line("A", 1, 10, 11), {}], "WEST"),
         _summary("west", 2, 1, 1, 3, 40, [{"sku": "C", "units": 2, "net_cents": 0},
                                            {"sku": "B", "units": 1, "net_cents": 40}])),
        (([_line("a", 1, 0), _line("B", 2, 70)], ""), _summary("", 0, 2, 0, 0, 0, []))]),
}
CASES.update(PRACTICAL)
DESCRIPTIONS.update({
    "tags": "Trim each tag, convert it to lowercase, skip empty tags and count each occurrence.",
    "slug": "Join words with one hyphen, removing extra whitespace and using lowercase letters.",
    "contacts": "Return each active email once, trimmed and lowercase, in order of first appearance.",
    "restock": "Sort the product codes at or below the reorder point.",
    "queue": "Return the first open ticket ID, or None when no open ticket exists.",
    "orders": "Aggregate shipped lines for the selected region only. Preserve per-product totals and line counts.",
})
