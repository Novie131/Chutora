import unittest

from app.reports.export import export_rows


class Export(unittest.TestCase):
    def test_row(self):
        rows = export_rows([{"id": "X1", "cust_id": "C9", "lines": [{"qty": 2, "price": 10.0}], "coupon": 5}])
        self.assertEqual(rows[1], "X1,C9,15.00,5.00")
