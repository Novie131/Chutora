"""收工：跑哪些指令、給多少時間（第二批驗收條件 10）。"""
import json
import shutil
import unittest

from check_slow_support import PICK, QUICK, SlowCase
import check_form
import check_stop

NAP = ("import time\nimport unittest\n\n\nclass T(unittest.TestCase):\n    def test_nap(self):\n"
       "        with open('delay.txt') as f:\n            time.sleep(float(f.read()))\n")


class PickedAtStop(SlowCase):
    @unittest.skipUnless(shutil.which("npm"), "這台沒有 npm")
    def test_c10_no_full_suite_but_other_commands_still_run(self):
        p = self.slow({"package.json": json.dumps({"scripts": {"test": "node -e \"process.exit("
                                                   "require('fs').existsSync('ok')?0:1)\""}}), "ok": ""})
        p.open_ok(PICK)
        (p.repo / "ok").unlink()
        self.do_it(p)
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("npm test", stop.bounce)
        self.assertEqual(p.full_runs(), 1)

    def test_c10_picked_files_get_twice_the_time_at_stop(self):
        p = self.slow({"tests/test_nap_a.py": NAP, "tests/test_nap_b.py": NAP, "delay.txt": "0"})
        p.open_ok(dict(PICK, test_files=["tests/test_nap_a.py", "tests/test_nap_b.py"]))
        self.do_it(p)
        p.change_quietly("delay.txt", "0", "1.2")  # 合計約 2.6 秒，超過時限但在兩倍以內
        self.assertLetThrough(p.stop(), "範圍未完整確認｜")
        self.assertEqual(check_stop.budget(30), 60)
        self.assertEqual(check_stop.budget(200), check_form.MAX_TIMEOUT)

    def test_c10_over_twice_the_time_is_unconfirmed(self):
        p = self.slow({"tests/test_nap_a.py": NAP, "delay.txt": "0"})
        p.open_ok(dict(PICK, test_files=["tests/test_nap_a.py"]))
        self.do_it(p)
        p.change_quietly("delay.txt", "0", "30")
        stop = p.stop()
        self.assertLetThrough(stop, "無法確認｜")
        self.assertIn("超過 {} 秒".format(QUICK * 2), stop.message)


if __name__ == "__main__":
    unittest.main()
