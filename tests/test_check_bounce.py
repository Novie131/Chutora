"""收工檢查：退回一次與放行（驗收條件 11～13）。"""
import unittest

from check_support import ASK, GOAL_60, SMALL_FORM, CheckCase


class Bouncing(CheckCase):
    def test_c11_bounces_once_with_everything_then_lets_through_as_failed(self):
        p = self.started()
        self.break_all(p)
        first = p.stop()
        self.assertBounced(first)
        self.assertHas(first.bounce, "測試弄壞", "目標沒過", "舊值還有", "test_small", "shop.py:1", "結束代碼 1")
        self.assertLess(len(first.bounce.encode("utf-8")), 3000, "只附錯誤重點")
        p.edit("shop.py", "def fee", "# 改了還是沒對\ndef fee")
        second = p.stop()
        self.assertLetThrough(second, "未通過｜")
        self.assertHas(second.message, "第 2 次", "test_small", "shop.py:1", "結束代碼 1")
        self.assertIs(p.records()[0]["fixed_after_bounce"], False)

    def test_c11_each_single_failure_also_bounces(self):
        p = self.started()
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        p.edit("shop.py", "else 5", "else 6")
        only_tests = p.stop()
        self.assertBounced(only_tests)
        self.assertIn("測試弄壞", only_tests.bounce)
        self.assertNotIn("目標沒過", only_tests.bounce)
        self.assertNotIn("舊值還有", only_tests.bounce)

        p = self.started()
        p.edit("shop.py", "FREE_AT = 50", "FREE_AT = 70")
        only_goal = p.stop()
        self.assertBounced(only_goal)
        self.assertIn("目標沒過", only_goal.bounce)
        self.assertNotIn("舊值還有", only_goal.bounce)
        self.assertNotIn("測試弄壞", only_goal.bounce)

        p = self.started({"other.py": "FREE_LIMIT = 50\n"})
        self.do_it(p)
        only_old = p.stop()
        self.assertBounced(only_old)
        self.assertIn("舊值還有", only_old.bounce)
        self.assertNotIn("目標沒過", only_old.bounce)
        self.assertNotIn("測試弄壞", only_old.bounce)

    def test_c11_refilling_within_one_message_does_not_bounce_twice(self):
        p = self.started()
        self.break_all(p)
        self.assertBounced(p.stop())
        p.open_ok(dict(SMALL_FORM, goal={"cmd": GOAL_60.replace("== 60", "== 61")}))
        p.edit("shop.py", "def fee", "# 重填過\ndef fee")
        self.assertLetThrough(p.stop(), "未通過")

    def failed_once(self):
        """退回一次、再沒過，停在「未通過」。"""
        p = self.started()
        self.break_all(p)
        self.assertBounced(p.stop())
        p.edit("shop.py", "def fee", "# 一\ndef fee")
        self.assertLetThrough(p.stop(), "未通過")
        return p

    def test_c12_after_failed_it_only_reports_until_a_new_form(self):
        p = self.failed_once()
        again = p.stop()
        self.assertLetThrough(again, "未通過")
        self.assertIn("沒有重跑", again.message)
        p.prompt("再修修看")
        p.edit("shop.py", "# 一", "# 二")
        third = p.stop()
        self.assertLetThrough(third, "未通過")
        self.assertIn("第 3 次", third.message)
        p.prompt("換個做法，門檻改成 70 就好")
        p.open_ok({"old": ["50"], "goal": {"cmd": GOAL_60.replace("== 60", "== 70")}, "manual": "無"})
        p.edit("shop.py", "# 二", "# 三")
        self.assertBounced(p.stop())

    def test_c12_no_rerun_when_nothing_changed_since_failed(self):
        p = self.small()
        calls = p.base / "calls"
        p.prompt(ASK)
        p.open_ok({"old": ["50"], "manual": "無", "goal": {"cmd": "echo run >> '{}'; false".format(calls)}})
        self.do_it(p)
        self.assertBounced(p.stop())
        self.assertLetThrough(p.stop(), "未通過")
        count = calls.read_text().count("run")
        self.assertLetThrough(p.stop(), "未通過")
        self.assertEqual(calls.read_text().count("run"), count)

    def test_c13_working_subagent_means_let_through_without_using_the_bounce(self):
        p = self.started()
        self.break_all(p)
        for kind in ("subagent", "workflow", "teammate"):
            stop = p.stop(tasks=[{"type": kind, "status": "running"}])
            self.assertLetThrough(stop)
            self.assertIn("子 agent", stop.message)
        self.assertBounced(p.stop(tasks=[{"type": "subagent", "status": "completed"}]))

    def test_c13_a_running_dev_server_does_not_delay_the_check(self):
        p = self.started()
        self.break_all(p)
        self.assertBounced(p.stop(tasks=[{"type": "shell", "status": "running", "command": "npm run dev"}]))


if __name__ == "__main__":
    unittest.main()
