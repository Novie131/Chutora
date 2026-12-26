import unittest

from app.orders.cart import upsell_message


class Cart(unittest.TestCase):
    def test_nudge(self):
        self.assertEqual(upsell_message({"lines": [{"qty": 1, "price": 45.0}]}),
                         "Spend 5.00 more to unlock free delivery")

    def test_done(self):
        self.assertEqual(upsell_message({"lines": [{"qty": 1, "price": 80.0}]}), "Your order ships free!")
