import unittest

from shop.checkout import receipt
from shop.delivery import delivery_fee
from shop.discounts import member_price


class CheckoutTests(unittest.TestCase):
    def test_member_saves_two_dollars(self):
        self.assertEqual(member_price(3200, True), 3000)

    def test_free_delivery_boundary(self):
        self.assertEqual(delivery_fee(5000), 0)

    def test_combined_receipt(self):
        order = receipt(5000, True)
        self.assertEqual(order, {"items": 4800, "delivery": 0, "total": 4800})

    def test_small_basket(self):
        self.assertEqual(receipt(1000, True)["total"], 1450)

    def test_guest(self):
        self.assertEqual(receipt(6200, False)["total"], 6200)
