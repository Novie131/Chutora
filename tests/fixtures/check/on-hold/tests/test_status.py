import unittest

from app.billing.dispatch import can_ship
from app.orders.reminders import needs_payment_reminder
from app.orders.status import label


class Status(unittest.TestCase):
    def test_label(self):
        self.assertEqual(label("paid"), "Paid")

    def test_ship(self):
        self.assertTrue(can_ship({"status": "paid"}))
        self.assertFalse(can_ship({"status": "pending"}))

    def test_reminder(self):
        self.assertTrue(needs_payment_reminder({"status": "pending"}, 5))
        self.assertFalse(needs_payment_reminder({"status": "paid"}, 5))
