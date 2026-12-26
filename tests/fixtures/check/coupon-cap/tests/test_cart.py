import unittest

from app.orders.cart import preview_total


class Cart(unittest.TestCase):
    def test_preview(self):
        self.assertEqual(preview_total({"lines": [{"qty": 2, "price": 10.0}], "coupon": 5}), 15.0)
