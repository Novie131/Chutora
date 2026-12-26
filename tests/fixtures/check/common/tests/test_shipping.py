import unittest

from app.billing.shipping import shipping_fee


class Shipping(unittest.TestCase):
    def test_paid(self):
        self.assertAlmostEqual(shipping_fee({"lines": [{"qty": 1, "price": 10.0}]}), 4.90)

    def test_free(self):
        self.assertAlmostEqual(shipping_fee({"lines": [{"qty": 1, "price": 80.0}]}), 0)
