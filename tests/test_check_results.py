"""收工檢查：四種結果、紀錄與補充規則（驗收條件 15、16）。"""
import unittest

from check_support import ASK, GOAL_60, NO_SUCH, SESSION, SMALL_FORM, Stop, CheckCase


class Results(CheckCase):
    def has_the_whole_report(self, stop, attempt):
        self.assertHas(stop.message, "① 舊值", "② 原有測試", "③ 目標", "④ 驗不了", "改過的測試檔：",
                       "第 {} 次".format(attempt))

    def test_c15_passed(self):
        p = self.project({
            "app.py": 'MODE = "alpha"\n',
            "tests/__init__.py": "",
            "tests/test_app.py": "import unittest\n\nimport app\n\n\nclass App(unittest.TestCase):\n"
                                 "    def test_mode(self):\n        self.assertTrue(app.MODE)\n",
        })
        p.prompt("把模式換掉")
        p.open_ok({"old": ["alpha"], "goal": {"cmd": "python3 -c 'import app; assert app.MODE == \"beta\"'"},
                   "manual": ["手感"]})
        p.edit("app.py", "alpha", "beta")
        p.edit("tests/test_app.py", "assertTrue(app.MODE)", 'assertEqual(app.MODE, "beta")')
        stop = p.stop()
        self.assertLetThrough(stop, "通過｜")
        self.has_the_whole_report(stop, 1)
        self.assertHas(stop.message, "手感", "改過的測試檔：tests/test_app.py")
        self.assertIsNone(p.state()["case"])

    def test_c15_skipped_old_value_is_not_reported_as_fully_checked(self):
        p = self.small()
        p.prompt(ASK)
        reason = "只出現在文件裡"
        p.open_ok({"old": "無", "skip_old": [{"value": "50", "reason": reason}], "goal": {"cmd": GOAL_60},
                   "manual": "無"})
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "範圍未完整確認")
        self.assertIn(reason, stop.message)

    def test_c15_failed(self):
        p = self.started()
        self.break_all(p)
        self.assertBounced(p.stop())
        p.edit("tests/test_shop.py", "fee(1000)", "fee(999)")
        stop = p.stop()
        self.assertLetThrough(stop, "未通過｜")
        self.has_the_whole_report(stop, 2)
        self.assertIn("改過的測試檔：tests/test_shop.py", stop.message)

    def test_c15_cannot_tell(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok({"old": ["50"], "goal": {"cmd": NO_SUCH}, "manual": "無"})
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        stop = p.stop()
        self.assertLetThrough(stop, "無法確認｜")
        self.has_the_whole_report(stop, 1)

    def test_c15_partly_checked(self):
        p = self.small()
        p.prompt("加一個手續費常數")
        p.open_ok({"old": "無", "goal": {"cmd": "python3 -c 'import shop; shop.TIP'"}, "manual": "無"})
        p.edit("shop.py", "FREE_AT = 50", "FREE_AT = 50\nTIP = 1")
        stop = p.stop()
        self.assertLetThrough(stop, "範圍未完整確認｜")
        self.has_the_whole_report(stop, 1)


class Records(CheckCase):
    def test_c16_one_record_per_thing_with_what_the_threshold_needs(self):
        p = self.small({"other.py": "FREE_LIMIT = 50\nFREE_STILL = 50\n"})
        p.prompt(ASK)
        p.open_rejected({"old": "無", "goal": {"cmd": "false"}, "manual": "無"})
        p.open_ok(SMALL_FORM)
        self.do_it(p)
        self.assertBounced(p.stop())
        p.edit("other.py", "FREE_LIMIT = 50", "FREE_LIMIT = 60")
        done = p.command("ignore", "--session", SESSION, "other.py:2", "--reason", "別的上限")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertLetThrough(p.stop())
        p.prompt("解釋一下 fee")
        self.assertEqual(p.stop(), Stop(False, "", ""))
        p.prompt("順手改個註解")
        p.edit("shop.py", "def fee", "# 運費\ndef fee")
        self.assertBounced(p.stop())
        p.stop()

        first, second = p.records()
        for key in ("had_form", "changed_code", "bounced", "fixed_after_bounce"):
            self.assertIs(first[key], True, key)
        self.assertEqual((first["attempt"], first["missing_old_rejected"]), (2, 1))
        statuses = {h["status"] for h in first["hits"]}
        self.assertTrue({"fixed", "irrelevant"} <= statuses, statuses)
        self.assertEqual((second["had_form"], second["result"]), (False, "無法確認"))
        log = p.command("log").stdout
        self.assertHas(log, "共 2 件事", "有填單 1 件", "退回後修好 1", "改掉 1 行", "標成無關 1 行",
                       "真的抓到 1 件", "誤報 1 件", "寫漏被退 1 次")
        self.assertNotIn("records", p.git("status", "--porcelain"))

    def test_c16_a_false_alarm_is_not_counted_as_a_catch(self):
        p = self.started({"other.py": "FREE_STILL = 50\n"})
        self.do_it(p)
        self.assertBounced(p.stop())
        done = p.command("ignore", "--session", SESSION, "other.py:1", "--reason", "別的上限")
        self.assertEqual(done.returncode, 0, done.stderr)
        p.stop()
        self.assertHas(p.command("log").stdout, "真的抓到 0 件", "誤報 1 件")


class Rules(CheckCase):
    def test_rule_b_edit_without_a_form_is_bounced_once(self):
        p = self.small()
        p.prompt(ASK)
        self.do_it(p)
        first = p.stop()
        self.assertBounced(first)
        self.assertHas(first.bounce, "沒有填單", "open --session s1")
        self.assertLetThrough(p.stop(), "無法確認")
        self.assertEqual(p.stop(), Stop(False, "", ""))

    def test_rule_b_a_form_filled_late_is_checked_but_not_bounced_again(self):
        p = self.small({"other.py": "FREE_LIMIT = 50\n"})
        p.prompt(ASK)
        self.do_it(p)
        self.assertBounced(p.stop())
        self.assertIn("開工試跑沒過", p.open_ok(SMALL_FORM), "補填時要拿起點試跑")
        stop = p.stop()
        self.assertLetThrough(stop, "未通過")
        self.assertHas(stop.message, "改完才補填", "other.py:1")

    def test_rule_b_changes_by_someone_else_only_get_one_line(self):
        p = self.small()
        p.prompt(ASK)
        p.change_quietly("shop.py", "FREE_AT = 50", "FREE_AT = 60")
        stop = p.stop()
        self.assertLetThrough(stop)
        self.assertIn("沒有用編輯工具改檔", stop.message)
        self.assertNotIn("\n", stop.message.strip())

    def test_rule_b_edits_outside_the_project_or_ignored_do_not_count(self):
        p = self.small({".gitignore": "*.log\n"})
        p.prompt(ASK)
        p.put("debug.log", "x\n")
        p.edited("debug.log")
        p.put("../outside.txt", "x\n")
        p.edited("../outside.txt")
        self.assertEqual(p.stop(), Stop(False, "", ""))

    def test_rule_c_sessions_do_not_share_state(self):
        p = self.small()
        p.prompt(ASK, "alice")
        p.prompt("看一下", "bob")
        p.open_ok(SMALL_FORM, "alice")
        self.assertIsNone(p.state("bob")["case"]["form"])
        p.change_quietly("shop.py", "def fee", "# a\ndef fee")
        p.edited("shop.py", "alice")
        # bob 沒用編輯工具：只看到一行
        bob = p.stop("bob")
        self.assertLetThrough(bob)
        self.assertIn("沒有用編輯工具改檔", bob.message)
        self.assertBounced(p.stop("alice"))

    def test_rule_c_session_id_cannot_escape_the_state_folder(self):
        p = self.small()
        p.prompt(ASK, "../../escape")
        self.assertFalse((p.base / "escape.json").exists())
        self.assertEqual(len(list((p.state_dir / "sessions").iterdir())), 1)

    def test_first_message_gets_the_full_usage_later_ones_one_line(self):
        p = self.small()
        first = p.prompt("看一下")
        self.assertHas(first, '"old"', "open --session s1")
        later = p.prompt("再看一下")
        self.assertIn("open --session s1", later)
        self.assertNotIn("\n", later)
        self.assertEqual(p.prompt("<task-notification>x</task-notification>"), "")


if __name__ == "__main__":
    unittest.main()
