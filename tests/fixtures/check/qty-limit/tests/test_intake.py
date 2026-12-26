import unittest

from app.orders.intake import normalize


def raw(q):
    return {"id": "1", "cust_id": " c1 ", "lines": [{"qty": q, "price": 1}]}


class Intake(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(normalize(raw(3))["lines"][0]["qty"], 3)

    def test_too_many(self):
        with self.assertRaises(ValueError):
            normalize(raw(11))
