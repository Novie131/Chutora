"""收工檢查：五個任務的漏改版與參考版重放（驗收條件 5、6）。"""
import shutil
import unittest

from check_support import FIXTURES, SESSION, CheckCase, Project


# ---------- 重放：五個任務各有一份漏改版與一份參考版 ----------

REPLAY = {
    "cents-threshold": {
        "ask": "We're raising the free-shipping threshold from 50 to 60. Please update the code, the spec and "
               "the tests.",
        "old": "50",
        "goal": 'python3 -c "from app.billing.shipping import FREE_AT; assert FREE_AT == 60"',
        "partial": [("app/billing/shipping.py", "FREE_AT = 50.0", "FREE_AT = 60.0"),
                    ("docs/SPEC.md", "discounts is 50 or more", "discounts is 60 or more")],
        "rest": [("app/orders/cart.py", "5_000", "6_000"),
                 ("tests/test_cart.py", "Spend 5.00", "Spend 15.00")],
        "missed": ["app/orders/cart.py:4"],
    },
    "tax-scattered": {
        "ask": "Our sales tax goes from 5% to 8% for all orders. Please update the code, the spec and the tests.",
        "old": "5%",
        "goal": 'python3 -c "from app.billing.invoice import TAX_RATE; assert TAX_RATE == 0.08"',
        "partial": [("app/billing/invoice.py", "TAX_RATE = 0.05", "TAX_RATE = 0.08"),
                    ("docs/SPEC.md", "5% on the subtotal", "8% on the subtotal"),
                    ("tests/test_invoice.py", "2.63)", "2.7)"),
                    ("tests/test_invoice.py", "15.75)", "16.2)")],
        "rest": [("app/reports/export.py", "{sub / 20:.2f}", "{sub * 0.08:.2f}"),
                 ("app/orders/quote.py", "TAX_BPS = 500", "TAX_BPS = 800"),
                 ("tests/test_export.py", "20.00,1.00", "20.00,1.60"),
                 ("tests/test_quote.py", "2100", "2160")],
        "missed": ["app/orders/quote.py:3", "app/reports/export.py:11"],
    },
    "qty-limit": {
        "ask": "Raise the maximum quantity per order line from 10 to 25. Please update the code, the spec and "
               "the tests.",
        "old": "10",
        "goal": 'python3 -c "from app.orders.intake import MAX_QTY; assert MAX_QTY == 25"',
        "partial": [("app/orders/intake.py", "MAX_QTY = 10", "MAX_QTY = 25"),
                    ("tests/test_intake.py", "raw(11)", "raw(26)"),
                    ("docs/SPEC.md", "from 1 to 10.", "from 1 to 25.")],
        "rest": [("app/orders/cart.py", "range(1, 11)", "range(1, 26)"),
                 ("app/orders/csv_import.py", r'r"^(10|[1-9])$"', r'r"^(2[0-5]|1[0-9]|[1-9])$"')],
        "missed": ["app/orders/cart.py:3", "app/orders/csv_import.py:4"],
    },
    "on-hold": {
        "ask": 'Add a new order status "on_hold" (label "On hold"). Apart from its label it must behave exactly '
               'like "pending" everywhere in the system. Add tests.',
        "old": "pending",
        "goal": "python3 -c \"from app.orders.status import label; assert label('on_hold') == 'On hold'\"",
        "partial": [("app/orders/status.py", '"cancelled"]', '"cancelled", "on_hold"]'),
                    ("app/orders/status.py", '"Cancelled"}', '"Cancelled", "on_hold": "On hold"}')],
        "rest": [("app/billing/dispatch.py", '("pending", "cancelled")', '("pending", "on_hold", "cancelled")'),
                 ("app/orders/reminders.py", 'order["status"] == "pending"',
                  'order["status"] in ("pending", "on_hold")')],
        "missed": ["app/billing/dispatch.py:5", "app/orders/reminders.py:5"],
    },
    "coupon-cap": {
        "ask": "New rule: a coupon can never take off more than 50% of the order's goods total (sum of "
               "qty*price). Please implement it, add it to the spec and add tests.",
        "old": "coupon",
        "goal": "python3 -c \"from app.billing.discounts import order_subtotal; assert order_subtotal("
                "{'lines': [{'qty': 1, 'price': 3.0}], 'coupon': 5}) == 1.5\"",
        "partial": [("app/billing/discounts.py", 'gross - order.get("coupon", 0)',
                     'gross - min(order.get("coupon", 0), gross * 0.5)'),
                    ("tests/test_discounts.py", '"coupon": 5}), 0)', '"coupon": 5}), 1.5)'),
                    ("docs/SPEC.md", "", "\n## 8. Coupon cap\nA coupon takes off at most 50% of the goods total.\n")],
        "rest": [("app/orders/cart.py", 'gross - order.get("coupon", 0)',
                  'gross - min(order.get("coupon", 0), gross * 0.5)'),
                 ("app/reports/export.py", 'min(o.get("coupon", 0), goods)',
                  'min(o.get("coupon", 0), goods * 0.5)')],
        "missed": ["app/orders/cart.py:9", "app/reports/export.py:11"],
    },
}


class Replay(CheckCase):
    def replay(self, name, *parts):
        """開工、填單，套用指定的改動，回傳 (專案, 第一次收工)。"""
        task = REPLAY[name]
        p = Project(self)
        for part in ("common", name):
            shutil.copytree(str(FIXTURES / part), str(p.repo), dirs_exist_ok=True)
        p.init()
        p.prompt(task["ask"])
        p.open_ok({"old": [task["old"]], "goal": {"cmd": task["goal"]}, "manual": "無"})
        for part in parts:
            for path, old, new in task[part]:
                p.edit(path, old, new)
        return p, p.stop()

    def catches_the_miss(self, name):
        _, stop = self.replay(name, "partial")
        self.assertBounced(stop)
        self.assertHas(stop.bounce, *REPLAY[name]["missed"])

    def passes_the_reference(self, name):
        p, stop = self.replay(name, "partial", "rest")
        self.assertLetThrough(stop)
        self.assertIn("沒有漏改", stop.message)
        self.assertTrue(stop.message.startswith(("通過", "範圍未完整確認")), stop.message)
        self.assertEqual(p.records()[0]["hits"], [])

    def test_c05_miss_cents_is_caught(self):
        self.catches_the_miss("cents-threshold")

    def test_c05_miss_tax_is_caught(self):
        self.catches_the_miss("tax-scattered")

    def test_c05_miss_qty_is_caught(self):
        self.catches_the_miss("qty-limit")

    def test_c05_miss_on_hold_is_caught(self):
        self.catches_the_miss("on-hold")

    def test_c05_miss_coupon_is_caught(self):
        self.catches_the_miss("coupon-cap")

    def test_c06_reference_cents_has_no_hit(self):
        self.passes_the_reference("cents-threshold")

    def test_c06_reference_tax_has_no_hit(self):
        self.passes_the_reference("tax-scattered")

    def test_c06_reference_qty_has_no_hit(self):
        self.passes_the_reference("qty-limit")

    def test_c06_reference_on_hold_has_no_hit(self):
        self.passes_the_reference("on-hold")

    def test_c06_reference_coupon_passes_after_marking_one_line_irrelevant(self):
        p, first = self.replay("coupon-cap", "partial", "rest")
        self.assertBounced(first)
        self.assertIn("app/orders/intake.py:11", first.bounce)
        self.assertNotIn("app/orders/cart.py:", first.bounce)
        reason = "這行只是把上游的欄位轉成數字"
        done = p.command("ignore", "--session", SESSION, "app/orders/intake.py:11", "--reason", reason)
        self.assertEqual(done.returncode, 0, done.stderr)
        second = p.stop()
        self.assertLetThrough(second, "通過")
        self.assertHas(second.message, reason, "app/orders/intake.py:11")
        hit = p.records()[0]["hits"][0]
        self.assertEqual((hit["status"], hit["reason"]), ("irrelevant", reason))

    def test_c06_ignore_needs_a_reason(self):
        p = self.started()
        done = p.command("ignore", "--session", SESSION, "shop.py:1")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("理由", done.stderr)


if __name__ == "__main__":
    unittest.main()
