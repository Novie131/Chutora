"""收工檢查：退回一次與放行（驗收條件 11～13）。"""
import re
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


def many(count, value):
    """count 項測試，全部要求 shop.fee(1) 等於 value。"""
    return ("import unittest\n\nfrom shop import fee\n\n\nclass Many(unittest.TestCase):\n"
            + "".join("    def test_n{:02d}(self):\n        self.assertEqual(fee(1), {})\n\n".format(i, value)
                      for i in range(count)))


class LongLists(CheckCase):
    """測試名稱最多列 5 項加總數；舊值漏改的行不截短，因為只退回一次，少列就會漏改。"""

    def line_with(self, text, part):
        return next(line for line in text.splitlines() if part in line)

    def names(self, line):
        """列出的測試名稱。3.10 以前寫 test_n00 (…Many)，3.11 起寫 test_n00 (…Many.test_n00)，都只算一次。"""
        return re.findall(r"\btest_n\d\d(?= \()", line)

    def assertShort(self, line, total):
        self.assertEqual(len(self.names(line)), 5, line)
        self.assertIn("等共 {} 項".format(total), line)

    def test_many_broken_tests_show_five_names_and_the_total_everywhere(self):
        p = self.started({"tests/test_shop.py": many(12, 5)})
        self.break_all(p)
        first = p.stop()
        self.assertBounced(first)
        self.assertShort(self.line_with(first.bounce, "【測試弄壞"), 12)
        self.assertIn("跑下面的指令看全部", first.bounce)
        p.edit("shop.py", "def fee", "# 還是沒對\ndef fee")
        second = p.stop()
        self.assertLetThrough(second, "未通過｜")
        self.assertShort(self.line_with(second.message, "② 原有測試"), 12)
        self.assertShort(self.line_with(p.stop().message, "上次剩下"), 12)
        self.assertShort(self.line_with(p.prompt("再修修看"), "剩下："), 12)

    def test_five_broken_tests_are_all_listed_without_a_total(self):
        p = self.started({"tests/test_shop.py": many(5, 5)})
        self.break_all(p)
        first = p.stop()
        self.assertBounced(first)
        title = self.line_with(first.bounce, "【測試弄壞")
        self.assertEqual(len(self.names(title)), 5, title)
        self.assertNotIn("等共", first.bounce)
        self.assertNotIn("看全部", first.bounce)

    def test_many_tests_red_before_the_work_are_shortened_but_still_compared_in_full(self):
        p = self.small({"tests/test_many.py": many(12, 9)})
        p.prompt(ASK)
        self.assertShort(self.line_with(p.open_ok(SMALL_FORM), "本來就紅"), 12)
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop)
        self.assertNotIn("未通過", stop.message)
        line = self.line_with(stop.message, "開工前就紅的 12 項不算")
        self.assertShort(line, 12)

    def test_leftover_old_values_are_never_shortened(self):
        p = self.started({"other.py": "".join("FREE_LIMIT_{} = 50\n".format("ABCDEFGHI"[i]) for i in range(9))})
        self.do_it(p)
        first = p.stop()
        self.assertBounced(first)
        self.assertHas(first.bounce, "舊值還有 9 行沒改", *["other.py:{} ".format(i + 1) for i in range(9)])


if __name__ == "__main__":
    unittest.main()
