"""收工檢查：開工與填單、掃舊值（第一版驗收條件 1～4、7、8，方法名的 cNN）。"""
import unittest

from check_support import ASK, GOAL_60, SESSION, SMALL_FORM, CheckCase
import check_form  # noqa: E402  check_support 已把 tools/ 放進搜尋路徑
import check_run  # noqa: E402  check_support 已把 tools/ 放進搜尋路徑


class Start(CheckCase):
    def test_c01_start_leaves_the_user_index_alone(self):
        clean = self.small()
        untracked = self.small()
        untracked.put("new.txt", "hello\n")
        staged = self.small()
        staged.put("staged.txt", "hello\n")
        staged.git("add", "staged.txt")
        staged.change_quietly("shop.py", "FREE_AT = 50", "FREE_AT = 55")
        for p, old in ((clean, "50"), (untracked, "50"), (staged, "55")):
            before = p.index_bytes()
            p.prompt(ASK)
            self.assertEqual(len(p.base_tree()), 40)
            self.assertEqual(p.index_bytes(), before, "開工後使用者的 index 變了")
            p.open_ok({"old": [old], "goal": {"cmd": GOAL_60}, "manual": "無",
                       "skip_old": [{"value": "50", "reason": "測試用"}]})
            p.change_quietly("shop.py", "def fee", "# 改過\ndef fee")
            p.edited("shop.py")
            p.stop()
            self.assertEqual(p.index_bytes(), before, "填單與收工後使用者的 index 變了")

    def test_c02_start_stays_until_the_thing_is_closed(self):
        p = self.started()
        base = p.base_tree()
        # 做到一半又觸發開工事件（含子 agent 回報這種不是使用者打的）
        p.edit("shop.py", "def fee", "# 進行中\ndef fee")
        p.prompt("順便看一下")
        p.prompt("<task-notification>done</task-notification>")
        self.assertEqual(p.base_tree(), base)
        self.assertBounced(p.stop())
        p.edit("shop.py", "# 進行中", "# 還在進行")
        self.assertLetThrough(p.stop(), "未通過")
        p.prompt("再試一次")
        self.assertEqual(p.base_tree(), base, "未通過之後起點不能清掉")
        self.assertNotIn("使用者放棄", [r["result"] for r in p.records()])
        self.assertIn("使用者放棄", p.prompt("算了。"))
        self.assertIsNone(p.state()["case"])
        record, = p.records()
        self.assertEqual(record["result"], "使用者放棄")
        self.assertIs(record["fixed_after_bounce"], False)

    def test_c02_give_up_command_clears_the_start(self):
        p = self.started()
        done = p.command("give-up", "--session", SESSION)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("使用者放棄", done.stdout)
        self.assertIsNone(p.state()["case"])
        self.assertEqual([r["result"] for r in p.records()], ["使用者放棄"])


class Open(CheckCase):
    def test_c03_old_value_with_no_hits_is_rejected(self):
        p = self.small()
        p.prompt("改掉那個上限")
        said = p.open_rejected({"old": ["FREE_LIMIT"], "goal": {"cmd": "false"}, "manual": "無"})
        self.assertHas(said, "第①格寫錯", "FREE_LIMIT", "0 筆")
        self.assertIsNone(p.state()["case"]["form"])

    def test_c03_goal_that_already_passes_is_rejected(self):
        p = self.small()
        p.prompt(ASK)
        for goal in ({"cmd": "true"}, {"cmd": "echo 5", "contains": "5"}):
            said = p.open_rejected({"old": ["50"], "goal": goal, "manual": "無"})
            self.assertHas(said, "第③格寫錯")

    def test_c04_old_value_named_in_the_request_must_be_listed(self):
        p = self.small()
        p.prompt(ASK)
        said = p.open_rejected({"old": ["FREE_AT"], "goal": {"cmd": GOAL_60}, "manual": "無"})
        self.assertHas(said, "第①格漏了", "「50」")
        p.open_ok(SMALL_FORM)
        self.do_it(p)
        p.stop()
        self.assertEqual(p.records()[0]["missing_old_rejected"], 1)


class Scanning(CheckCase):
    def test_c07_old_value_in_a_file_never_added_to_git(self):
        p = self.small()
        p.put("legacy.py", "FREE_SHIPPING_MIN = 50\n")
        p.prompt(ASK)
        p.open_ok(SMALL_FORM)
        self.do_it(p)
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("legacy.py:1", stop.bounce)

    def test_c08_committing_before_the_stop_hides_nothing(self):
        p = self.started({"other.py": "FREE_LIMIT = 50\n"})
        self.do_it(p)
        p.commit("done")
        first = p.stop()
        self.assertBounced(first)
        self.assertIn("other.py:1", first.bounce)
        second = p.stop()
        self.assertLetThrough(second, "未通過")
        self.assertIn("已 commit", second.message)
        p.edit("other.py", "50", "60")
        p.commit("fix")
        done = p.stop()
        self.assertLetThrough(done)
        self.assertFalse(done.message.startswith("未通過"), done.message)
        self.assertIn("已 commit", done.message)

    def test_same_value_lines_are_counted_unless_they_look_deliberate(self):
        p = self.started({"misc.py": "PORT = 50\n"})
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "通過，有同值行")
        self.assertIn("另有 1 行只是剛好同值", stop.message)

        p = self.started({"misc.py": 'PORT = 50\nLABEL = "50元"\n'})
        self.do_it(p)
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("misc.py:2", stop.bounce)
        self.assertNotIn("misc.py:1", stop.bounce)


class Judgement(unittest.TestCase):
    """不用開專案就能驗的兩個判斷。"""

    def test_same_value_looks_deliberate_inside_a_string_or_next_to_a_unit(self):
        for line, old in (('label = "50 and up"', "50"), ("msg = 'over 50.0'", "50"), ("滿50元 = True", "50"),
                          ('tip = "打5%折"', "5%"), ('state = "Pending"', "pending")):
            self.assertTrue(check_run.looks_deliberate("a.py", line, old), line)

    def test_same_value_by_coincidence_does_not_look_deliberate(self):
        for path, line, old in (("a.py", "PORT = 50", "50"), ("a.py", 'x = "150" + "50.5" + "v50"', "50"),
                                ("a.py", "a = 1  # don't \"50\"", "50"), ("a.py", 'b = "a" + str(50)', "50"),
                                ("a.py", "pendings = queue", "pending"), ("a.js", "f(50) // '50'", "50")):
            self.assertFalse(check_run.looks_deliberate(path, line, old), line)

    def test_values_being_replaced_are_picked_out_of_the_request(self):
        for text, expected in (
                ("把免運門檻 50 改成 60", ["50"]),
                ("稅率從 5% 調高到 8%", ["5%"]),
                ("上限10件提高到25件", ["10"]),
                ("Our sales tax goes from 5% to 8% for all orders.", ["5%"]),
                ("We're raising the threshold from 50 to 60.", ["50"]),
                ("Rename `old_name` to `new_name`.", ["old_name"]),
                ('It must behave exactly like "pending" everywhere.', ["pending"]),
                ("timeout 30 -> 60", ["30"])):
            self.assertEqual([value for value, _ in check_form.mentioned_olds(text)], expected, text)

    def test_ranges_arrows_in_code_and_additions_name_no_old_value(self):
        for text in ("Accept quantities from 1 to 25.", "加一個匯出按鈕，改成英文", "const f = x => x + 1",
                     "A coupon can never take off more than 50% of the total."):
            self.assertEqual(check_form.mentioned_olds(text), [], text)


if __name__ == "__main__":
    unittest.main()
