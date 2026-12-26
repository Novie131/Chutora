import unittest

from app.orders.csv_import import parse_line


class CsvImport(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(parse_line(["A1", "7", "2.5"])["qty"], 7)

    def test_zero(self):
        with self.assertRaises(ValueError):
            parse_line(["A1", "0", "2.5"])
