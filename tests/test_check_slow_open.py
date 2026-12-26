"""開工：什麼時候可以只指定相關測試（第二批驗收條件 1～4）。"""
import unittest

from check_slow_support import PICK, SHOP, SLOW_FORM, SlowCase
from check_support import ASK, SMALL, SMALL_FORM
import check_form


class WhenPickingIsAllowed(SlowCase):
    def test_c01_fast_suite_ignores_the_picked_files(self):
        p = self.small()
        p.prompt(ASK)
        reply = p.open_ok(dict(SMALL_FORM, test_files=[SHOP]))
        self.assertIn("全套跑得完，不用指定", reply)
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "通過｜")
        self.assertIn("通過（python3 -m unittest discover -s tests -t .", stop.message)
        self.assertEqual(p.records()[-1]["only_tests"], [])

    def test_c01_only_unittest_can_be_picked(self):
        p = self.project(dict(SMALL, **{"conftest.py": ""}))
        p.prompt(ASK)
        reply = p.open_ok(dict(SMALL_FORM, test_files=[SHOP]))
        self.assertIn("只支援 unittest", reply)

    def test_c02_slow_suite_without_picked_files_is_sent_back(self):
        p = self.slow()
        said = p.prompt("好")
        self.assertNotIn("test_files", said)
        self.assertNotIn("test_files", check_form.form_usage("s", "x"))
        error = p.open_rejected(SLOW_FORM)
        self.assertIn("test_files", error)
        self.assertIn('"無"', error)
        self.assertIn("tests/", error)
        self.assertEqual(p.state()["case"]["form_rejected"], 0)  # 不是 AI 寫錯
        self.assertIsNone(p.state()["case"]["form"])
        p.open_ok(PICK)
        self.assertEqual(p.full_runs(), 1)

    def test_c03_picking_none_keeps_it_unconfirmed(self):
        p = self.slow()
        p.open_ok(dict(SLOW_FORM, test_files="無"))
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "無法確認｜")
        self.assertHas(stop.message, "全套", "沒跑完")

    def test_c04_short_timeout_is_not_slow_and_a_longer_one_reruns(self):
        p = self.slow()
        error = p.open_rejected(dict(PICK, timeout=1))
        self.assertHas(error, "不算太慢", "timeout")
        self.assertEqual(p.full_runs(), 1)
        p.open_ok(PICK)  # 時限調高：沒跑完的要重跑，不沿用舊結果
        self.assertEqual(p.full_runs(), 2)
        p.open_ok(PICK)
        p.open_ok(dict(PICK, timeout=1))
        self.assertEqual(p.full_runs(), 2)  # 時限沒變高就不重跑

    def test_c04_the_real_program_needs_thirty_seconds(self):
        self.assertEqual(check_form.SLOW_AFTER, 30)
        stuck = ("import time\nimport unittest\n\n\nclass Stuck(unittest.TestCase):\n"
                 "    def test_stuck(self):\n        time.sleep(60)\n")
        p = self.project_class.__bases__[0](self)  # 不經過啟動器，跑真的 check.py
        for path, text in dict(SMALL, **{"tests/test_stuck.py": stuck}).items():
            p.put(path, text)
        p.init()
        p.prompt(ASK)
        self.assertIn("不算太慢", p.open_rejected(dict(PICK, timeout=1)))
        p.open_ok(dict(SMALL_FORM, timeout=1))  # 沒指定就照舊收單


if __name__ == "__main__":
    unittest.main()
