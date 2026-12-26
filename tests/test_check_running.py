"""收工檢查：執行指令與絕不卡住（驗收條件 9、10、14；第二批的條件 6 判讀部分）。"""
import json
import os
import shlex
import sys
import time
import unittest

from check_support import ASK, NO_SUCH, SESSION, SMALL_FORM, Stop, CheckCase, Project
import check_run  # noqa: E402  check_support 已把 tools/ 放進搜尋路徑


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class Running(CheckCase):
    OLD_RED = {"tests/test_old.py": "import unittest\n\n\nclass Old(unittest.TestCase):\n"
                                    "    def test_broken_before(self):\n        self.fail()\n"}

    def test_c09_tests_that_were_already_red_are_listed_not_counted(self):
        p = self.small(self.OLD_RED)
        p.prompt(ASK)
        summary = p.open_ok(SMALL_FORM)
        self.assertHas(summary, "本來就紅", "test_broken_before")
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        stop = p.stop()
        self.assertLetThrough(stop)
        self.assertIn("開工前就紅的 1 項不算", stop.message)

    def test_c09_a_newly_broken_test_still_counts_next_to_an_old_red_one(self):
        p = self.started(self.OLD_RED)
        self.do_it(p)
        p.edit("shop.py", "else 5", "else 6")
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("test_small", stop.bounce)

    def test_c10_a_stuck_command_is_stopped_with_its_children(self):
        p = self.small()
        pids = p.base / "pids"
        p.prompt(ASK)
        p.open_ok({"old": ["50"], "manual": "無", "timeout": 3,
                   "goal": {"cmd": "sleep 60 & echo $! >> '{}'; wait".format(pids)}})
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        began = time.monotonic()
        stop = p.stop()
        self.assertLess(time.monotonic() - began, 30)
        self.assertLetThrough(stop, "無法確認")
        self.assertIn("超過 3 秒", stop.message)
        children = [int(line) for line in pids.read_text().split()]
        self.assertEqual(len(children), 2, "開工試跑與收工各跑一次")
        deadline = time.monotonic() + 5
        while any(map(alive, children)) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse([pid for pid in children if alive(pid)], "子程序還活著")


class NeverBlocks(CheckCase):
    def test_c14_broken_state_file_never_blocks(self):
        p = self.started()
        self.break_all(p)
        state = p.state_dir / "sessions" / (SESSION + ".json")
        state.write_text("{壞掉", encoding="utf-8")
        self.assertLetThrough(p.stop(), "無法確認")
        state.write_text("[]", encoding="utf-8")
        self.assertIn("無法確認", p.prompt("繼續"))
        self.assertEqual(p.stop(), Stop(False, "", ""))

    def test_c14_outside_git_never_blocks(self):
        p = Project(self)
        p.put("a.txt", "50\n")
        p.prompt(ASK)
        said = p.open_rejected({"old": ["50"], "goal": {"cmd": "false"}, "manual": "無"})
        self.assertIn("不是 git 專案", said)
        p.edit("a.txt", "50", "60")
        self.assertLetThrough(p.stop(), "無法確認")

    def test_c14_missing_command_never_blocks(self):
        p = self.small()
        p.prompt(ASK)
        p.open_ok({"old": ["50"], "goal": {"cmd": NO_SUCH}, "manual": "無"})
        self.do_it(p)
        p.edit("NOTES.md", "50 or more", "60 or more")
        stop = p.stop()
        self.assertLetThrough(stop, "無法確認")
        self.assertIn("找不到指令", stop.message)

    def test_c14_garbage_from_the_app_never_blocks(self):
        p = self.small()
        for garbage in ("", "not json", "[1]", "{}"):
            done = p.command("hook", stdin=garbage)
            self.assertEqual(done.returncode, 0, done.stderr)
            if done.stdout.strip():
                self.assertIsInstance(json.loads(done.stdout), dict)

    def test_c14_unwritable_state_folder_never_blocks(self):
        p = self.small()
        p.state_dir.write_text("這是一個檔案，不是資料夾", encoding="utf-8")
        self.assertIn("無法確認", p.prompt(ASK))
        p.change_quietly("shop.py", "FREE_AT = 50", "FREE_AT = 60")
        p.edited("shop.py")
        self.assertLetThrough(p.stop())


class Counting(CheckCase):
    """一項都沒真的跑到時，3.9 的 unittest 回 OK、3.12 以後回 5，兩邊都要算「沒有任何測試」。"""
    HEAD = "import unittest\n\n\n"
    PASSES = "class B(unittest.TestCase):\n    def test_b(self):\n        pass\n"
    SKIPPED_CLASS = ("class A(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
                     "        raise unittest.SkipTest('x')\n\n    def test_a(self):\n        pass\n\n\n")

    def status(self, body):
        p = self.project({"tests/test_x.py": self.HEAD + body})
        cmd = shlex.quote(sys.executable) + " -m unittest discover -s tests -p test_x.py"
        return check_run.run_tests(cmd, str(p.repo), 60)["status"]

    def test_slow_c06_no_test_or_all_skipped_counts_as_no_test(self):
        self.assertEqual(self.status(""), check_run.NONE_FOUND)
        self.assertEqual(self.status("@unittest.skip('x')\n" + self.PASSES), check_run.NONE_FOUND)
        self.assertEqual(self.status(self.SKIPPED_CLASS), check_run.NONE_FOUND)
        self.assertEqual(self.status("raise unittest.SkipTest('x')\n"), check_run.NONE_FOUND)

    def test_slow_c06_a_real_test_beside_a_skipped_class_still_counts(self):
        self.assertEqual(self.status(self.PASSES), check_run.GREEN)
        self.assertEqual(self.status(self.SKIPPED_CLASS + self.PASSES), check_run.GREEN)

    def test_slow_c06_other_commands_are_judged_as_before(self):
        p = self.project()
        self.assertEqual(check_run.run_tests("true", str(p.repo), 60)["status"], check_run.GREEN)


if __name__ == "__main__":
    unittest.main()
