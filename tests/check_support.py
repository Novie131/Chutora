"""收工檢查測試的共用輔助（檔名不是 test_ 開頭，不會被當成一支測試）。

每項測試都在丟棄用的 git 專案裡，用子行程餵 hook 事件，不呼叫模型。
tests/fixtures/check/ 是重放用的五個小專案，裡面故意留著漏改的地方。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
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

    program = CHECK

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
        return subprocess.run([sys.executable, str(self.program)] + list(args), cwd=str(self.repo), env=self.env,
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
    project_class = Project

    def project(self, files=None):
        p = self.project_class(self)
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
