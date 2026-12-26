"""開工：合計時限、改完才填、重填只能加（第二批驗收條件 7～9）。"""
import unittest

from check_slow_support import NOTE, PICK, SHOP, SlowCase

NAP = ("import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_nap(self):\n"
       "        time.sleep(1.2)\n")


class PickedRefill(SlowCase):
    def test_c07_all_picked_files_share_the_time_limit(self):
        p = self.slow({"tests/test_nap_a.py": NAP, "tests/test_nap_b.py": NAP})
        error = p.open_rejected(self.picking("tests/test_nap_a.py", "tests/test_nap_b.py"))
        self.assertHas(error, "合計", "少")
        p.open_ok(self.picking("tests/test_nap_a.py"))
        self.assertIn("合計", p.open_rejected(self.picking("tests/test_nap_a.py", "tests/test_nap_b.py")))

    def test_c08_a_late_form_is_tried_on_the_starting_files(self):
        p = self.slow()
        self.break_all(p)
        reply = p.open_ok(PICK)
        self.assertIn(SHOP + "（目前全過）", reply)
        self.assertTrue(p.state()["case"]["form_late"])
        self.assertBounced(p.stop())

    def test_c09_picked_files_can_only_be_added(self):
        p = self.slow()
        p.open_rejected(self.picking(SHOP, "tests/test_missing.py"))  # 同張單裡合格的 SHOP 算指定過
        self.assertHas(p.open_rejected(self.picking(NOTE)), "不能拿掉", SHOP)
        p.open_ok(self.picking(SHOP))  # 不合格的那支不算
        for form in (self.picking(NOTE), dict(PICK, test_files="無")):
            self.assertHas(p.open_rejected(form), "不能拿掉", SHOP)
        p.open_ok(self.picking(SHOP, NOTE))
        reply = p.open_ok({k: v for k, v in PICK.items() if k != "test_files"})  # 沒寫就沿用
        self.assertHas(reply, NOTE, SHOP)
        self.assertEqual([x["file"] for x in p.state()["case"]["picked"]], [SHOP, NOTE])


if __name__ == "__main__":
    unittest.main()
