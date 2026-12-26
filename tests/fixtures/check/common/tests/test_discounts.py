import unittest

from app.billing.discounts import order_subtotal


class Discounts(unittest.TestCase):
    def test_floor(self):
        self.assertEqual(order_subtotal({"lines": [{"qty": 1, "price": 3.0}], "coupon": 5}), 0)
