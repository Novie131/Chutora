"""收工檢查（tools/check.py）的測試，逐條對應第一版驗收條件 1～16（方法名的 cNN）。

每項都在丟棄用的 git 專案裡，用子行程餵 hook 事件，不呼叫模型。
tests/fixtures/check/ 是重放用的五個小專案，裡面故意留著漏改的地方。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools" / "check.py"
FIXTURES = ROOT / "tests" / "fixtures" / "check"
SESSION = "s1"

sys.path.insert(0, str(ROOT / "tools"))
import check_form  # noqa: E402
import check_run  # noqa: E402

Stop = namedtuple("Stop", "bounced message bounce")


class Project:
    """一個丟棄用的專案，加上一個放在專案外面的狀態資料夾。"""

    def __init__(self, test):
        self.test = test
        self.base = Path(os.path.realpath(tempfile.mkdtemp(prefix="chutora-check-")))
        test.addCleanup(shutil.rmtree, str(self.base), True)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.state_dir = self.base / "state"
        self.env = dict(os.environ, CHUTORA_CHECK_DIR=str(self.state_dir),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.env.pop("GIT_INDEX_FILE", None)

    # ---- 檔案與 git ----

    def put(self, path, text):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.repo / path).read_text(encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git"] + list(args), cwd=str(self.repo), env=self.env, check=True,
                              capture_output=True, encoding="utf-8").stdout

    def init(self):
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        self.commit("start")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def index_bytes(self):
        return (self.repo / ".git" / "index").read_bytes()

    def change_quietly(self, path, old, new):
        """改檔但不送 PostToolUse；old 是空字串就接在最後面。"""
        if not old:
            self.put(path, self.read(path) + new)
            return
        text = self.read(path)
        self.test.assertIn(old, text)
        self.put(path, text.replace(old, new))

    def edit(self, path, old, new, session=SESSION):
        self.change_quietly(path, old, new)
        self.edited(path, session)

    # ---- 指令與 hook ----

    def command(self, *args, stdin=""):
        return subprocess.run([sys.executable, str(CHECK)] + list(args), cwd=str(self.repo), env=self.env,
                              input=stdin, capture_output=True, encoding="utf-8", timeout=120)

    def hook(self, session, event, **extra):
        data = dict({"session_id": session, "hook_event_name": event, "cwd": str(self.repo)}, **extra)
        done = self.command("hook", stdin=json.dumps(data))
        if done.stdout.strip():
            self.test.assertIsInstance(json.loads(done.stdout), dict)
        return done

    def prompt(self, text, session=SESSION):
        done = self.hook(session, "UserPromptSubmit", prompt=text)
        self.test.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout) if done.stdout.strip() else {}
        return out.get("hookSpecificOutput", {}).get("additionalContext", "") + out.get("systemMessage", "")

    def edited(self, path, session=SESSION):
        done = self.hook(session, "PostToolUse", tool_name="Edit",
                         tool_input={"file_path": str(self.repo / path)})
        self.test.assertEqual(done.returncode, 0, done.stderr)

    def open(self, form, session=SESSION):
        return self.command("open", "--session", session, stdin=json.dumps(form, ensure_ascii=False))

    def open_ok(self, form, session=SESSION):
        done = self.open(form, session)
        self.test.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def open_rejected(self, form, session=SESSION):
        done = self.open(form, session)
        self.test.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        return done.stderr

    def stop(self, session=SESSION, tasks=()):
        done = self.hook(session, "Stop", stop_hook_active=False, background_tasks=list(tasks))
        self.test.assertIn(done.returncode, (0, 2), done.stderr)
        message = json.loads(done.stdout)["systemMessage"] if done.stdout.strip() else ""
        bounced = done.returncode == 2
        return Stop(bounced, message, done.stderr if bounced else "")

    # ---- 狀態與紀錄 ----

    def state(self, session=SESSION):
        return json.loads((self.state_dir / "sessions" / (session + ".json")).read_text(encoding="utf-8"))

    def base_tree(self):
        return (self.state()["case"] or {}).get("base_tree", "")

    def records(self):
        return [json.loads(p.read_text(encoding="utf-8"))
                for p in sorted((self.state_dir / "records").glob("*.json"))]


# ---------- 小專案：門檻 50 → 60 ----------

SMALL = {
    "shop.py": "FREE_AT = 50\n\n\ndef fee(total):\n    return 0 if total >= FREE_AT else 5\n",
    "tests/__init__.py": "",
    "tests/test_shop.py": (
        "import unittest\n\nfrom shop import fee\n\n\nclass Shop(unittest.TestCase):\n"
        "    def test_small(self):\n        self.assertEqual(fee(1), 5)\n\n"
        "    def test_big(self):\n        self.assertEqual(fee(1000), 0)\n"),
    "NOTES.md": "Orders of 50 or more ship free.\n",
}
ASK = "把免運門檻從 50 改成 60"
GOAL_60 = "python3 -c 'import shop; assert shop.FREE_AT == 60'"
SMALL_FORM = {"old": ["50"], "goal": {"cmd": GOAL_60}, "manual": ["網頁上的文案"]}
NO_SUCH = "no-such-command-for-check"


class CheckCase(unittest.TestCase):
    def project(self, files=None):
        p = Project(self)
        for path, text in (files or {}).items():
            p.put(path, text)
        p.init()
        return p

    def small(self, extra=None):
        return self.project(dict(SMALL, **(extra or {})))

    def started(self, extra=None):
        p = self.small(extra)
        p.prompt(ASK)
        p.open_ok(SMALL_FORM)
        return p

    def do_it(self, p):
        p.edit("shop.py", "FREE_AT = 50", "FREE_AT = 60")

    def break_all(self, p):
        """測試、目標、舊值三項一起弄壞。"""
        p.edit("shop.py", "else 5", "else 6")

    def assertBounced(self, stop):
        self.assertTrue(stop.bounced, stop.message)

    def assertLetThrough(self, stop, starts=""):
        self.assertFalse(stop.bounced, stop.bounce)
        self.assertTrue(stop.message.startswith(starts), stop.message)

    def assertHas(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)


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


# ---------- 重放：五個任務各有一份漏改版與一份參考版 ----------

REPLAY = {
    "cents-threshold": {
        "ask": "We're raising the free-shipping threshold from 50 to 60. Please update the code, the spec and "
               "the tests.",
        "old": "50",
        "goal": 'python3 -c "from app.billing.shipping import FREE_AT; assert FREE_AT == 60"',
        "partial": [("app/billing/shipping.py", "FREE_AT = 50.0", "FREE_AT = 60.0"),
                    ("docs/SPEC.md", "discounts is 50 or more", "discounts is 60 or more")],
        "rest": [("app/orders/cart.py", "5_000", "6_000"),
                 ("tests/test_cart.py", "Spend 5.00", "Spend 15.00")],
        "missed": ["app/orders/cart.py:4"],
    },
    "tax-scattered": {
        "ask": "Our sales tax goes from 5% to 8% for all orders. Please update the code, the spec and the tests.",
        "old": "5%",
        "goal": 'python3 -c "from app.billing.invoice import TAX_RATE; assert TAX_RATE == 0.08"',
        "partial": [("app/billing/invoice.py", "TAX_RATE = 0.05", "TAX_RATE = 0.08"),
                    ("docs/SPEC.md", "5% on the subtotal", "8% on the subtotal"),
                    ("tests/test_invoice.py", "2.63)", "2.7)"),
                    ("tests/test_invoice.py", "15.75)", "16.2)")],
        "rest": [("app/reports/export.py", "{sub / 20:.2f}", "{sub * 0.08:.2f}"),
                 ("app/orders/quote.py", "TAX_BPS = 500", "TAX_BPS = 800"),
                 ("tests/test_export.py", "20.00,1.00", "20.00,1.60"),
                 ("tests/test_quote.py", "2100", "2160")],
        "missed": ["app/orders/quote.py:3", "app/reports/export.py:11"],
    },
    "qty-limit": {
        "ask": "Raise the maximum quantity per order line from 10 to 25. Please update the code, the spec and "
               "the tests.",
        "old": "10",
        "goal": 'python3 -c "from app.orders.intake import MAX_QTY; assert MAX_QTY == 25"',
        "partial": [("app/orders/intake.py", "MAX_QTY = 10", "MAX_QTY = 25"),
                    ("tests/test_intake.py", "raw(11)", "raw(26)"),
                    ("docs/SPEC.md", "from 1 to 10.", "from 1 to 25.")],
        "rest": [("app/orders/cart.py", "range(1, 11)", "range(1, 26)"),
                 ("app/orders/csv_import.py", r'r"^(10|[1-9])$"', r'r"^(2[0-5]|1[0-9]|[1-9])$"')],
        "missed": ["app/orders/cart.py:3", "app/orders/csv_import.py:4"],
    },
    "on-hold": {
        "ask": 'Add a new order status "on_hold" (label "On hold"). Apart from its label it must behave exactly '
               'like "pending" everywhere in the system. Add tests.',
        "old": "pending",
        "goal": "python3 -c \"from app.orders.status import label; assert label('on_hold') == 'On hold'\"",
        "partial": [("app/orders/status.py", '"cancelled"]', '"cancelled", "on_hold"]'),
                    ("app/orders/status.py", '"Cancelled"}', '"Cancelled", "on_hold": "On hold"}')],
        "rest": [("app/billing/dispatch.py", '("pending", "cancelled")', '("pending", "on_hold", "cancelled")'),
                 ("app/orders/reminders.py", 'order["status"] == "pending"',
                  'order["status"] in ("pending", "on_hold")')],
        "missed": ["app/billing/dispatch.py:5", "app/orders/reminders.py:5"],
    },
    "coupon-cap": {
        "ask": "New rule: a coupon can never take off more than 50% of the order's goods total (sum of "
               "qty*price). Please implement it, add it to the spec and add tests.",
        "old": "coupon",
        "goal": "python3 -c \"from app.billing.discounts import order_subtotal; assert order_subtotal("
                "{'lines': [{'qty': 1, 'price': 3.0}], 'coupon': 5}) == 1.5\"",
        "partial": [("app/billing/discounts.py", 'gross - order.get("coupon", 0)',
                     'gross - min(order.get("coupon", 0), gross * 0.5)'),
                    ("tests/test_discounts.py", '"coupon": 5}), 0)', '"coupon": 5}), 1.5)'),
                    ("docs/SPEC.md", "", "\n## 8. Coupon cap\nA coupon takes off at most 50% of the goods total.\n")],
        "rest": [("app/orders/cart.py", 'gross - order.get("coupon", 0)',
                  'gross - min(order.get("coupon", 0), gross * 0.5)'),
                 ("app/reports/export.py", 'min(o.get("coupon", 0), goods)',
                  'min(o.get("coupon", 0), goods * 0.5)')],
        "missed": ["app/orders/cart.py:9", "app/reports/export.py:11"],
    },
}


class Replay(CheckCase):
    def replay(self, name, *parts):
        """開工、填單，套用指定的改動，回傳 (專案, 第一次收工)。"""
        task = REPLAY[name]
        p = Project(self)
        for part in ("common", name):
            shutil.copytree(str(FIXTURES / part), str(p.repo), dirs_exist_ok=True)
        p.init()
        p.prompt(task["ask"])
        p.open_ok({"old": [task["old"]], "goal": {"cmd": task["goal"]}, "manual": "無"})
        for part in parts:
            for path, old, new in task[part]:
                p.edit(path, old, new)
        return p, p.stop()

    def catches_the_miss(self, name):
        _, stop = self.replay(name, "partial")
        self.assertBounced(stop)
        self.assertHas(stop.bounce, *REPLAY[name]["missed"])

    def passes_the_reference(self, name):
        p, stop = self.replay(name, "partial", "rest")
        self.assertLetThrough(stop)
        self.assertIn("沒有漏改", stop.message)
        self.assertTrue(stop.message.startswith(("通過", "範圍未完整確認")), stop.message)
        self.assertEqual(p.records()[0]["hits"], [])

    def test_c05_miss_cents_is_caught(self):
        self.catches_the_miss("cents-threshold")

    def test_c05_miss_tax_is_caught(self):
        self.catches_the_miss("tax-scattered")

    def test_c05_miss_qty_is_caught(self):
        self.catches_the_miss("qty-limit")

    def test_c05_miss_on_hold_is_caught(self):
        self.catches_the_miss("on-hold")

    def test_c05_miss_coupon_is_caught(self):
        self.catches_the_miss("coupon-cap")

    def test_c06_reference_cents_has_no_hit(self):
        self.passes_the_reference("cents-threshold")

    def test_c06_reference_tax_has_no_hit(self):
        self.passes_the_reference("tax-scattered")

    def test_c06_reference_qty_has_no_hit(self):
        self.passes_the_reference("qty-limit")

    def test_c06_reference_on_hold_has_no_hit(self):
        self.passes_the_reference("on-hold")

    def test_c06_reference_coupon_passes_after_marking_one_line_irrelevant(self):
        p, first = self.replay("coupon-cap", "partial", "rest")
        self.assertBounced(first)
        self.assertIn("app/orders/intake.py:11", first.bounce)
        self.assertNotIn("app/orders/cart.py:", first.bounce)
        reason = "這行只是把上游的欄位轉成數字"
        done = p.command("ignore", "--session", SESSION, "app/orders/intake.py:11", "--reason", reason)
        self.assertEqual(done.returncode, 0, done.stderr)
        second = p.stop()
        self.assertLetThrough(second, "通過")
        self.assertHas(second.message, reason, "app/orders/intake.py:11")
        hit = p.records()[0]["hits"][0]
        self.assertEqual((hit["status"], hit["reason"]), ("irrelevant", reason))

    def test_c06_ignore_needs_a_reason(self):
        p = self.started()
        done = p.command("ignore", "--session", SESSION, "shop.py:1")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("理由", done.stderr)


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
        self.assertLetThrough(stop, "範圍未完整確認")
        self.assertIn("另有 1 行只是剛好同值", stop.message)

        p = self.started({"misc.py": 'PORT = 50\nLABEL = "50元"\n'})
        self.do_it(p)
        stop = p.stop()
        self.assertBounced(stop)
        self.assertIn("misc.py:2", stop.bounce)
        self.assertNotIn("misc.py:1", stop.bounce)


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
