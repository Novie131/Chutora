"""收工：只跑指定的檔時，結果怎麼下（第二批驗收條件 11～14）。"""
import json
import unittest

from check_slow_support import NOTE, PICK, SHOP, SLOW_FORM, SlowCase


class PickedVerdict(SlowCase):
    def test_c11_c14_broken_picked_test_bounces_once_then_fails(self):
        p = self.slow()
        p.open_ok(PICK)
        self.do_it(p)
        p.edit("shop.py", "else 5", "else 6")
        stop = p.stop()
        self.assertBounced(stop)
        self.assertHas(stop.bounce, "test_small", "-p test_shop.py")
        again = p.stop()
        self.assertLetThrough(again, "未通過｜")
        self.assertEqual([r["only_tests"] for r in p.records()], [[SHOP]])
        self.assertEqual(p.full_runs(), 1)

    def test_c12_all_picked_tests_passing_is_never_a_pass(self):
        p = self.slow()
        p.open_ok(dict(PICK, test_files=[SHOP, NOTE]))
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "範圍未完整確認｜")
        second = next(line for line in stop.message.splitlines() if line.startswith("②"))
        self.assertHas(second, "只跑指定的 2 支", SHOP, NOTE, "全套沒確認")
        self.assertEqual(p.full_runs(), 1)
        self.assertEqual(p.records()[-1]["only_tests"], [SHOP, NOTE])

    def test_c13_a_vanished_picked_file_is_unconfirmed(self):
        p = self.slow()
        p.open_ok(dict(PICK, test_files=[NOTE]))
        self.do_it(p)
        (p.repo / NOTE).unlink()
        stop = p.stop()
        self.assertLetThrough(stop, "無法確認｜")
        self.assertHas(stop.message, NOTE, "不見了")

    def test_c14_old_state_and_records_without_the_new_column(self):
        p = self.slow()
        p.open_ok(dict(SLOW_FORM, test_files="無"))
        path = p.state_dir / "sessions" / "s1.json"
        state = p.state()
        del state["case"]["picked"], state["case"]["pinned"]
        path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        records = p.state_dir / "records"
        records.mkdir(parents=True, exist_ok=True)
        (records / "old-0001.json").write_text(json.dumps({"result": "通過", "had_form": True}), encoding="utf-8")
        self.assertIn("共 1 件事", p.command("log").stdout)
        self.do_it(p)
        self.assertLetThrough(p.stop(), "無法確認｜")
        self.assertEqual(p.records()[-1]["only_tests"], [])


if __name__ == "__main__":
    unittest.main()
