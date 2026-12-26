import unittest

from app.orders.quote import quote_cents


class Quote(unittest.TestCase):
    def test_quote(self):
        self.assertEqual(quote_cents(2000), 2100)
