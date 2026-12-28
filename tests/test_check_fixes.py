"""收工檢查：第二關試跑後的六項修正。"""
import json
import shutil
import unittest

from check_support import ASK, FIXTURES, GOAL_60, SESSION, SMALL_FORM, CheckCase, Project

SKIP_50 = [{"value": "50", "reason": "裸數字太廣"}]

# 門檻常數寫成 50.0，另一個檔只引用名稱
NAMED = {
    "shop.py": "FREE_AT = 50.0\n\n\ndef fee(total):\n    return 0 if total >= FREE_AT else 5\n",
    "cart.py": "from shop import FREE_AT\n\n\ndef left(total):\n    return max(FREE_AT - total, 0)\n",
}
NAMED_GOAL = {"cmd": "python3 -c 'import shop; assert shop.fee(55) == 5'"}


class Fixes(CheckCase):
    def fixture(self, name):
        p = Project(self)
        for part in ("common", name):
            shutil.copytree(str(FIXTURES / part), str(p.repo), dirs_exist_ok=True)
        p.init()
        return p

    def named(self, extra=None):
        """填名稱被退一次、原樣再送收下的專案。"""
        p = self.project(dict(NAMED, **(extra or {})))
        p.prompt(ASK)
        form = {"old": ["FREE_AT"], "skip_old": SKIP_50, "goal": NAMED_GOAL, "manual": "無"}
        said = p.open_rejected(form)
        self.assertHas(said, "第①格寫錯", "「FREE_AT」是會留著的名稱", "它的值是 50.0：改填 50.0")
        p.open_ok(form)
        return p

    def ignore(self, p, target):
        done = p.command("ignore", "--session", SESSION, target, "--reason", "別的上限")
        self.assertEqual(done.returncode, 0, done.stderr)


class Usage(Fixes):
    def test_item1_usage_shows_real_values_and_the_skip_old_shape(self):
        p = self.small()
        said = p.prompt(ASK)
        self.assertHas(said, '"old": ["10"]', '"skip_old": [{"value": "3", "reason": "只出現在文件裡"}]',
                       "不要填整行程式", "填它的值")
        said = p.open_rejected({"old": ["50"], "skip_old": ["50"], "goal": "無", "manual": "無"})
        self.assertIn('[{"value": "50", "reason": "為什麼不用掃"}]', said)


class Candidates(Fixes):
    def offered(self, p, old):
        said = p.open_rejected({"old": [old], "goal": "無", "manual": "無", "skip_old": [
            {"value": "50", "reason": "測試用"}]})
        self.assertHas(said, "0 筆", "只寫值本身", "可以改填：")
        return next(line for line in said.splitlines() if "可以改填：" in line).split("可以改填：")[1]

    def test_item2_assignment_and_range_offer_the_value(self):
        p = self.fixture("qty-limit")
        p.prompt("Raise the maximum quantity per order line from 10 to 25.")
        for old in ("MAX_QTY = 10", "range(1, 11)", "qty < 11"):
            line = self.offered(p, old)
            self.assertTrue(line.startswith("「10」（"), line)
            self.assertNotIn("「1」", line)

    def test_item2_quoted_string_is_offered_and_zero_is_not(self):
        p = self.fixture("coupon-cap")
        p.prompt("New rule: cap the coupon.")
        line = self.offered(p, 'gross - order.get("coupon", 0)')
        self.assertIn("「coupon」（", line)
        self.assertNotIn("「0」", line)

    def test_item2_identifiers_only_when_nothing_else_scans_and_never_constants(self):
        p = self.project({"a.py": "FREE_AT = 70\nshipping_total = FREE_AT\n"})
        p.prompt("改掉門檻")
        line = self.offered(p, "shipping_total + FREE_AT + return")
        self.assertIn("「shipping_total」（1 行）", line)
        self.assertNotIn("「FREE_AT」", line)
        self.assertNotIn("「return」", line)


class Names(Fixes):
    def test_item3_references_to_a_kept_name_are_not_misses(self):
        p = self.named()
        p.edit("shop.py", "FREE_AT = 50.0", "FREE_AT = 60.0")
        stop = p.stop()
        self.assertLetThrough(stop, "舊值沒掃｜")
        self.assertIn("「FREE_AT」名稱還在，引用它的行不算漏改", stop.message)
        self.assertNotIn("cart.py:", stop.message)

    def test_item3_a_renamed_name_is_still_scanned(self):
        p = self.named()
        p.edit("shop.py", "FREE_AT = 50.0", "FREE_MIN = 60.0")
        p.edit("shop.py", ">= FREE_AT", ">= FREE_MIN")
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("cart.py:1", stop.bounce)

    def test_item3_name_is_accepted_when_its_value_is_listed_too(self):
        p = self.project(NAMED)
        p.prompt(ASK)
        p.open_ok({"old": ["50", "FREE_AT"], "goal": NAMED_GOAL, "manual": "無"})
        p.edit("shop.py", "FREE_AT = 50.0", "FREE_AT = 60.0")
        stop = p.stop()
        self.assertLetThrough(stop, "通過｜")
        self.assertIn("名稱還在", stop.message)

    def test_item3_all_problems_come_in_one_rejection_and_concepts_are_untouched(self):
        p = self.project(dict(NAMED, **{"b.py": 'pending = 1\nstate = "pending"\n# OLD_CAP = 3\nif OLD_CAP == 3: pass\n'
                                                '"""\nOLD_CAP = 4\n"""\n'}))
        p.prompt(ASK)
        said = p.open_rejected({"old": ["FREE_AT", "pending", "OLD_CAP", "NOWHERE = 1"], "goal": "無",
                                "manual": "無"})
        self.assertHas(said, "第①格漏了", "「50」", "「FREE_AT」是會留著的名稱", "0 筆")
        self.assertNotIn("「pending」是會留著", said)
        self.assertNotIn("「OLD_CAP」是會留著", said)
        case = p.state()["case"]
        self.assertEqual((case["form_rejected"], case["missing_old_rejected"]), (1, 1))

    def test_item3_a_scaled_value_is_covered_by_its_base(self):
        p = self.project({"shop.py": NAMED["shop.py"], "cents.py": "CAP_CENTS = 5_000\n"})
        p.prompt(ASK)
        p.open_ok({"old": ["50", "CAP_CENTS"], "goal": NAMED_GOAL, "manual": "無"})

    def test_item3_a_name_the_request_replaces_is_left_alone(self):
        p = self.project(NAMED)
        p.prompt("Rename `FREE_AT` to `FREE_MIN`.")
        p.open_ok({"old": ["FREE_AT"], "goal": "無", "manual": "無"})

    def test_item3_expression_values_show_the_definition(self):
        p = self.project({"a.js": "export const maxQty = 5 * 2;\nuse(maxQty)\n"})
        p.prompt("改掉上限")
        said = p.open_rejected({"old": ["maxQty"], "goal": "無", "manual": "無"})
        self.assertHas(said, "「maxQty」是會留著的名稱", "export const maxQty = 5 * 2;")


class Unscanned(Fixes):
    def test_item4_a_skipped_named_value_is_shown_under_the_result(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok({"old": ["FREE"], "skip_old": SKIP_50, "goal": {"cmd": GOAL_60}, "manual": "無"})
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        stop = p.stop()
        self.assertFalse(stop.bounced, stop.bounce)
        first, second = stop.message.splitlines()[:2]
        self.assertTrue(first.startswith("舊值沒掃｜"), first)
        self.assertEqual(second, "注意：需求點名的「50」這次沒掃，有沒有漏改要自己看（理由：裸數字太廣）")

    def test_item4_dropping_to_none_after_trying_needs_a_reason(self):
        p = self.small()
        p.prompt(ASK)
        nothing = {"old": "無", "goal": {"cmd": GOAL_60}, "manual": "無"}
        p.open_rejected(dict(nothing, old=["NOWHERE = 10"]))
        said = p.open_rejected(nothing)
        self.assertHas(said, "上次列過舊值", "skip_old")
        p.open_ok(dict(nothing, skip_old=SKIP_50))

    def test_item4_a_badly_formed_try_counts_too(self):
        p = self.small()
        p.prompt(ASK)
        p.open_rejected({"old": ["50"], "skip_old": ["x"], "goal": "無", "manual": "無"})
        said = p.open_rejected({"old": "無", "goal": {"cmd": GOAL_60}, "manual": "無"})
        self.assertIn("上次列過舊值", said)

    def test_item4_an_empty_try_does_not_count(self):
        p = self.small()
        p.prompt("改一下運費門檻")
        nothing = {"old": "無", "goal": {"cmd": GOAL_60}, "manual": "無"}
        p.open_rejected(dict(nothing, old=[]))
        p.open_ok(dict(nothing, old=["無"]))
        p.open_ok(nothing)

    def test_item4_none_the_first_time_is_accepted(self):
        p = self.small()
        p.prompt("改一下運費門檻")
        p.open_ok({"old": "無", "goal": {"cmd": GOAL_60}, "manual": "無"})
        # 填完單才點名的值，單上不會有理由
        p.prompt(ASK)
        self.do_it(p)
        stop = p.stop()
        self.assertLetThrough(stop, "舊值沒掃｜")
        self.assertIn("「50」這次沒掃", stop.message.splitlines()[1])
        self.assertIn("理由：單上沒列", stop.message.splitlines()[1])


class GoalOutput(Fixes):
    """unittest 的 OK 印在 stderr，目標的 contains 兩邊都要看。"""

    def test_text_on_stderr_counts_at_the_stop(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok(dict(SMALL_FORM, goal={"cmd": GOAL_60 + " && echo OK >&2", "contains": "OK"}))
        self.do_it(p)
        self.assertLetThrough(p.stop(), "通過｜")

    def test_a_goal_already_showing_it_on_stderr_is_rejected(self):
        p = self.small()
        p.prompt(ASK)
        said = p.open_rejected(dict(SMALL_FORM, goal={"cmd": "echo OK >&2", "contains": "OK"}))
        self.assertIn("第③格寫錯", said)

    def test_missing_text_still_fails(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok(dict(SMALL_FORM, goal={"cmd": GOAL_60 + " && echo no >&2", "contains": "OK"}))
        self.do_it(p)
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("輸出裡沒有「OK」", stop.bounce)


class Verdicts(Fixes):
    def finish(self, p):
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        return p.stop()

    def test_item5_passed_and_passed_with_same_value_lines(self):
        self.assertLetThrough(self.finish(self.started()), "通過｜")
        stop = self.finish(self.started({"misc.py": "PORT = 50\n"}))
        self.assertLetThrough(stop, "通過，有同值行｜")

    def test_item5_skipping_an_unnamed_value_is_partly_checked(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok(dict(SMALL_FORM, skip_old=[{"value": "3", "reason": "只出現在文件裡"}]))
        self.assertLetThrough(self.finish(p), "範圍未完整確認｜")

    def test_item5_kept_name_with_an_unscanned_value_is_partly_checked(self):
        p = self.named({"other.py": "STEP = 5\n"})
        p.prompt("順便看一下")
        form = {"old": ["STEP", "FREE_AT"], "goal": NAMED_GOAL, "manual": "無",
                "skip_old": [{"value": "50", "reason": "裸數字太廣"}, {"value": "5", "reason": "測試用"}]}
        p.open_rejected(form)
        p.open_ok(form)
        p.edit("other.py", "STEP = 5", "STRIDE = 5")
        p.edit("shop.py", "FREE_AT = 50.0", "FREE_AT = 60.0")
        # STEP 改名了所以照掃；點名的 50 仍沒掃
        self.assertLetThrough(p.stop(), "舊值沒掃｜")

        p = self.project(NAMED)
        p.prompt("改掉門檻")
        form = {"old": ["FREE_AT", "left"], "goal": NAMED_GOAL, "manual": "無"}
        p.open_rejected(form)
        p.open_ok(form)
        p.edit("cart.py", "def left", "def rest")
        p.edit("shop.py", "FREE_AT = 50.0", "FREE_AT = 60.0")
        self.assertLetThrough(p.stop(), "範圍未完整確認｜")


class Bounced(Fixes):
    def bounced(self):
        p = self.started({"other.py": "FREE_STILL = 50\n"})
        self.do_it(p)
        self.assertBounced(p.stop())
        return p

    def assertLog(self, p, fixed, unfixed, stuck, caught):
        self.assertHas(p.command("log").stdout,
                       "退回後修好 {}、沒修就過 {}、還是沒過 {}".format(fixed, unfixed, stuck),
                       "真的抓到 {} 件".format(caught))

    def test_item6_only_marking_irrelevant_is_not_a_repair(self):
        p = self.bounced()
        self.ignore(p, "other.py:1")
        stop = p.stop()
        self.assertLetThrough(stop)
        self.assertIn("退回後沒有修任何一行，只標了無關", stop.message)
        self.assertIs(p.records()[0]["fixed_after_bounce"], False)
        self.assertLog(p, 0, 1, 0, 0)

    def test_item6_really_changing_the_line_is_a_repair(self):
        p = self.bounced()
        p.edit("other.py", "50", "60")
        stop = p.stop()
        self.assertLetThrough(stop)
        self.assertNotIn("沒有修任何一行", stop.message)
        self.assertIs(p.records()[0]["fixed_after_bounce"], True)
        self.assertLog(p, 1, 0, 0, 1)

    def test_item6_a_repaired_line_still_counts_as_caught_when_tests_fail(self):
        p = self.bounced()
        p.edit("other.py", "50", "60")
        p.edit("shop.py", "60", "70")
        self.assertLetThrough(p.stop(), "未通過｜")
        self.assertEqual([h["status"] for h in p.records()[0]["hits"]], ["fixed"])
        self.assertLog(p, 0, 0, 1, 1)

    def test_item6_deleting_the_file_is_a_repair(self):
        p = self.bounced()
        (p.repo / "other.py").unlink()
        p.edited("other.py")
        p.stop()
        self.assertEqual(p.records()[0]["hits"][0]["status"], "fixed")

    def test_item6_refilling_away_the_old_value_is_not_a_repair(self):
        p = self.bounced()
        p.open_ok(dict(SMALL_FORM, old="無", skip_old=SKIP_50))
        p.edit("shop.py", "def fee", "# 重填\ndef fee")
        stop = p.stop()
        self.assertLetThrough(stop, "舊值沒掃｜")
        self.assertIn("退回後沒有修任何一行，是改單後過的", stop.message)
        record = p.records()[0]
        self.assertEqual([h["status"] for h in record["hits"]], ["open"])
        self.assertIs(record["fixed_after_bounce"], False)
        self.assertLog(p, 0, 1, 0, 0)

    def test_item6_being_bounced_for_no_form_leaves_it_unset(self):
        p = self.small()
        p.prompt(ASK)
        self.do_it(p)
        self.assertBounced(p.stop())
        p.open_ok(SMALL_FORM)
        p.stop()
        self.assertIsNone(p.records()[0]["fixed_after_bounce"])

    def test_item6_old_records_with_only_irrelevant_hits_count_as_unfixed(self):
        p = self.small()
        folder = p.state_dir / "records"
        folder.mkdir(parents=True)
        (folder / "old-0001.json").write_text(json.dumps({
            "result": "範圍未完整確認", "check_bounced": True, "fixed_after_bounce": True, "bounced_on_run": False,
            "hits": [{"status": "irrelevant"}, {"status": "irrelevant"}]}), encoding="utf-8")
        self.assertLog(p, 0, 1, 0, 0)


if __name__ == "__main__":
    unittest.main()
