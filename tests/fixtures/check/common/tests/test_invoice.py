import unittest

from app.billing.invoice import invoice_total


class Invoice(unittest.TestCase):
    def test_tax_rounding(self):
        self.assertEqual(invoice_total({"lines": [{"qty": 1, "price": 2.5}]}), 2.63)

    def test_coupon(self):
        self.assertEqual(invoice_total({"lines": [{"qty": 2, "price": 10.0}], "coupon": 5}), 15.75)
