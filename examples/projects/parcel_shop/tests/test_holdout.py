import unittest

from shop.checkout import receipt


class CheckoutBoundaries(unittest.TestCase):
    def test_just_below_free_delivery(self):
        self.assertEqual(receipt(4999, True)["total"], 5249)

    def test_first_member_discount(self):
        self.assertEqual(receipt(2500, True)["total"], 2750)

    def test_guest_at_threshold(self):
        self.assertEqual(receipt(5000, False)["total"], 5000)
