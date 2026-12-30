"""駕駛艙穩定版：deck.py 白話翻譯、activity.py 紀錄、statusline.py 工作中／閒置顯示、本次 token 統計。"""
import json
import os

# 效果實驗（ab.py）預設會把一半的動作分到對照組；這裡測的是機制本身，固定關掉。分組另外在 test_ab.py 測
os.environ["CHUTORA_AB"] = "0"
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "plugins" / "chutora" / "hooks"
sys.path.insert(0, str(HOOKS))
import deck  # noqa: E402

ANSI = __import__("re").compile(r"\033\[[0-9;]*m")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self._old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.addCleanup(self._restore)

    def _restore(self):
        if self._old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._old

    def env(self, **kw):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("CHUTORA_", "LC_", "LANG", "COLUMNS"))}
        noplug = self.home / "noplugin"  # 外掛固定開銷的描述字元數：測試時指向空目錄，結果才固定
        noplug.mkdir(exist_ok=True)
        # 提醒預設開；這裡固定關掉，狀態列格式才不受它影響（開啟後的格式另有測試）
        e.update(HOME=str(self.home), CHUTORA_LANG="zh", CLAUDE_PLUGIN_ROOT=str(noplug), CHUTORA_CONTEXT_REMIND="0")
        e.update(kw)
        return e

    def hook(self, payload, **kw):
        return subprocess.run([sys.executable, str(HOOKS / "activity.py")], input=json.dumps(payload),
                              capture_output=True, text=True, env=self.env(**kw), timeout=30)

    def sl(self, payload, **kw):
        r = subprocess.run([sys.executable, str(HOOKS / "statusline.py")], input=json.dumps(payload),
                           capture_output=True, text=True, env=self.env(**kw), timeout=30)
        return ANSI.sub("", r.stdout).rstrip("\n")


class PlainTest(unittest.TestCase):
    def test_bash_rules(self):
        cases = {"npm test -- checkout": "跑測試", "cd app && pnpm install": "安裝套件", "python3 -m pytest -q": "跑測試",
                 "git status": "看 git 狀態", "cargo build --release": "建置", "FOO=1 go test ./...": "跑測試",
                 "rm -rf build": "刪除檔案", "some-unknown-tool --x": "執行指令"}
        for cmd, want in cases.items():
            with self.subTest(cmd=cmd):
                self.assertEqual(deck.plain("Bash", {"command": cmd}, "zh")[0], want)
        self.assertEqual(deck.plain("Bash", {"command": "npm test"}, "en")[0], "Run tests")
        self.assertEqual(deck.plain("Bash", {"command": "frob", "description": "Frob the widgets"}, "en")[0], "Frob the widgets")

    def test_shared_cases_with_agent_board(self):
        """驗收 9：deck.py 與面板的 deck-logic.js 對同一組指令說明文字相同（共用 plain-cases.js）。"""
        text = (ROOT / "plugins" / "agent-board" / "tests" / "plain-cases.js").read_text(encoding="utf-8")
        for tool, inp, lng, want in json.loads(text.split("\nexport default\n", 1)[1]):
            with self.subTest(inp=inp, lng=lng):
                self.assertEqual(deck.plain(tool, inp, lng)[0], want)

    def test_tools(self):
        self.assertEqual(deck.plain("Read", {"file_path": "/a/src/checkout.ts"}, "zh"), ("讀 checkout.ts", "Read /a/src/checkout.ts"))
        self.assertEqual(deck.plain("Grep", {"pattern": "TypeError", "path": "/a/src"}, "zh")[0], "在 src 裡找「TypeError」")
        self.assertEqual(deck.plain("Agent", {"subagent_type": "chutora:worker", "description": "修 checkout"}, "zh")[0], "派工給 worker：修 checkout")
        self.assertEqual(deck.plain("WebFetch", {"url": "https://docs.example.com/x"}, "en")[0], "Read web page docs.example.com")
        self.assertEqual(deck.plain("mcp__slack__send_message", {}, "zh")[0], "用 slack 的 send_message")
        todos = {"todos": [{"status": "completed"}, {"status": "in_progress"}, {"status": "pending"}]}
        self.assertEqual(deck.plain("TodoWrite", todos, "zh")[0], "更新待辦清單（1/3）")
        self.assertEqual(deck.plain("Frobnicate", {}, "zh")[0], "Frobnicate")

    def test_never_raises(self):
        for inp in (None, [], "x", {"command": None}):
            deck.plain("Bash", inp, "zh")
            deck.plain("Grep", inp, "en")


class ActivityTest(Base):
    def payload(self, ev, **kw):
        d = {"hook_event_name": ev, "session_id": "s1", "transcript_path": "", "cwd": "/w",
             "tool_name": "Bash", "tool_input": {"command": "npm test"}, "tool_use_id": "t1"}
        d.update(kw)
        return d

    def test_lifecycle_and_quiet(self):
        r = self.hook(self.payload("PreToolUse"))
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        st = deck.load("s1")
        self.assertEqual(st["running"]["t1"]["agent"], "main")
        self.assertEqual(st["running"]["t1"]["summary"]["command"], "npm test")
        self.hook(self.payload("PostToolUse", tool_response={"stdout": "ok"}))
        st = deck.load("s1")
        self.assertEqual(st["running"], {})
        self.assertTrue(st["last"]["ok"])
        self.hook(self.payload("PreToolUse", tool_use_id="t2"))
        self.hook(self.payload("PostToolUseFailure", tool_use_id="t2", error="boom"))
        self.assertFalse(deck.load("s1")["last"]["ok"])

    def test_subagent_label_and_model(self):
        self.hook({"hook_event_name": "SubagentStart", "session_id": "s1", "agent_id": "a1", "agent_type": "chutora:worker"})
        self.hook(self.payload("PreToolUse", agent_id="a1", agent_type="chutora:worker"))
        item = deck.load("s1")["running"]["t1"]
        self.assertEqual((item["agent"], item["model"]), ("worker", "Sonnet"))
        self.hook({"hook_event_name": "SubagentStop", "session_id": "s1", "agent_id": "a1", "agent_type": "chutora:worker",
                   "stop_hook_active": False, "agent_transcript_path": ""})
        st = deck.load("s1")
        self.assertEqual(st["running"], {})
        self.assertIn("end", st["agents"]["a1"])

    def test_off_switch_and_bad_input(self):
        self.hook(self.payload("PreToolUse"), CHUTORA_ACTIVITY="0")
        self.assertEqual(deck.load("s1"), {})
        for raw in ("not json", "[]", "null"):
            r = subprocess.run([sys.executable, str(HOOKS / "activity.py")], input=raw, capture_output=True, text=True,
                               env=self.env(), timeout=30)
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_unsafe_session_id_ignored(self):
        self.hook(self.payload("PreToolUse", session_id="../../etc"))
        self.assertFalse((self.home / "etc").exists())

    def test_saved_per_session(self):
        deck.add_saved("s1", 4000, "bash")
        deck.add_saved("s1", 800, "dedup")
        self.assertEqual(deck.saved_chars(deck.load("s1")), 4800)


class TokensTest(Base):
    def write(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def row(self, mid, model, inp=100, cw=0, out=10, cr=5000):
        return {"type": "assistant", "requestId": "r" + mid,
                "message": {"id": mid, "model": model, "usage": {"input_tokens": inp, "cache_creation_input_tokens": cw,
                                                                  "output_tokens": out, "cache_read_input_tokens": cr}}}

    def test_dedupe_subagents_incremental(self):
        tp = self.home / "proj" / "s1.jsonl"
        self.write(tp, [self.row("m1", "claude-opus-5-5", 100, 2000, 50), self.row("m1", "claude-opus-5-5", 100, 2000, 50)])
        self.write(self.home / "proj" / "s1" / "subagents" / "agent-a1.jsonl", [self.row("m2", "claude-sonnet-5-5", 10, 500, 5)])
        got = deck.session_tokens(str(tp), "s1")
        self.assertEqual(got["by_model"], {"Opus": 2150, "Sonnet": 515})
        self.assertEqual(got["total"], 2665)
        self.write(tp, [self.row("m3", "claude-opus-5-5", 0, 0, 100)])
        self.assertEqual(deck.session_tokens(str(tp), "s1")["by_model"]["Opus"], 2250)
        self.assertIsNone(deck.session_tokens(str(self.home / "missing.jsonl"), "s1"))


class StatuslineDeckTest(Base):
    def payload(self, n=95000, **kw):
        d = {"model": {"display_name": "Opus"}, "context_window": {"total_input_tokens": n}, "session_id": "s1",
             "transcript_path": ""}
        d.update(kw)
        return d

    def test_idle_without_activity_keeps_old_format(self):
        self.assertEqual(self.sl(self.payload(50000)), "Opus │ ctx 50k")
        self.assertEqual(self.sl(self.payload(50000), CHUTORA_CONTEXT_REMIND="1"), "Opus │ ctx 50k │ 提醒 100k")
        e = self.env()
        e.pop("CHUTORA_CONTEXT_REMIND")  # 沒有任何設定：預設開啟，狀態列顯示提醒門檻
        r = subprocess.run([sys.executable, str(HOOKS / "statusline.py")], input=json.dumps(self.payload(50000)),
                           capture_output=True, text=True, env=e, timeout=30)
        self.assertEqual(ANSI.sub("", r.stdout).rstrip("\n"), "Opus │ ctx 50k │ 提醒 100k")

    def test_opus_hint_when_small_ctx(self):
        self.assertEqual(self.sl(self.payload(10000)), "Opus·日常可切 Sonnet │ ctx 10k")
        self.assertEqual(self.sl(self.payload(10000), CHUTORA_LANG="en"), "Opus·Sonnet is cheaper │ ctx 10k")
        self.assertEqual(self.sl(self.payload(30000)), "Opus │ ctx 30k")  # 門檻以上不提示
        self.assertEqual(self.sl(self.payload(10000), CHUTORA_OPUS_HINT="0"), "Opus │ ctx 10k")
        sonnet = self.payload(10000, model={"display_name": "Sonnet"})
        self.assertEqual(self.sl(sonnet), "Sonnet │ ctx 10k")

    def test_opus_hint_kept_on_narrow_width(self):
        out = self.sl(self.payload(10000), CHUTORA_STATUS_WIDTH="30")
        self.assertIn("Opus", out)

    def test_running_subagent(self):
        self.hook({"hook_event_name": "SubagentStart", "session_id": "s1", "agent_id": "a1", "agent_type": "worker"})
        self.hook({"hook_event_name": "PreToolUse", "session_id": "s1", "agent_id": "a1", "agent_type": "worker",
                   "tool_name": "Bash", "tool_input": {"command": "npm test"}, "tool_use_id": "t1"})
        deck.add_saved("s1", 32000, "bash")
        (self.home / ".claude" / "chutora" / "overhead").mkdir(parents=True)
        (self.home / ".claude" / "chutora" / "overhead" / "s1").write_text("4000\n")  # 1k tokens 固定開銷
        out = self.sl(self.payload())
        self.assertTrue(out.startswith("▶ worker·Sonnet 跑測試 npm test · "), out)
        self.assertIn("淨省≈+6.5k", out)  # 8k − 1k×1.5 校正
        self.assertNotIn("瘦身省", out)
        self.assertTrue(out.endswith("ctx 95k │ 淨省≈+6.5k"), out)
        self.assertIn("ctx 95k/100k", self.sl(self.payload(), CHUTORA_CONTEXT_REMIND="1"))

    def test_running_main_english_and_narrow(self):
        self.hook({"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read",
                   "tool_input": {"file_path": "/x/README.md"}, "tool_use_id": "t1"})
        deck.add_saved("s1", 32000, "bash")
        out = self.sl(self.payload(), CHUTORA_LANG="en")
        self.assertTrue(out.startswith("▶ Opus Read README.md · "), out)
        narrow = self.sl(self.payload(), CHUTORA_LANG="en", CHUTORA_STATUS_WIDTH="40")
        self.assertNotIn("net saved", narrow)
        self.assertLessEqual(len(narrow), 40)

    def test_idle_with_tokens(self):
        tp = self.home / "proj" / "s1.jsonl"
        tp.parent.mkdir(parents=True)
        tp.write_text(json.dumps({"type": "assistant", "requestId": "r", "message": {
            "id": "m", "model": "claude-opus-5-5", "usage": {"input_tokens": 42000, "output_tokens": 0}}}) + "\n")
        out = self.sl(self.payload(50000, transcript_path=str(tp)))
        self.assertEqual(out, "Opus │ ctx 50k │ 上輪 42k │ 本次 42k tok")


class SafeActivityTest(Base):
    def test_summary_redacted_before_cut_keeps_newlines(self):
        key = "ghp_" + "Q" * 36
        out = deck._summary("Bash", {"command": "echo a\n" + "x" * 180 + " " + key,
                                     "description": "password=hunter22"})
        self.assertNotIn("ghp_", out["command"])
        self.assertIn("\n", out["command"])
        self.assertLessEqual(len(out["command"]), 200)
        self.assertNotIn("hunter22", out["description"])

    @unittest.skipIf(os.name == "nt", "POSIX 權限")
    def test_activity_files_are_private(self):
        d = self.home / ".claude" / "chutora" / "activity"
        d.mkdir(parents=True)
        os.chmod(d, 0o755)
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        deck.add_saved("s1", 4, "bash")
        tp = self.home / "t.jsonl"
        tp.write_text(json.dumps({"type": "assistant", "message": {"id": "m", "usage": {"input_tokens": 1}}}) + "\n")
        deck.session_tokens(str(tp), "s1")
        self.assertEqual(d.stat().st_mode & 0o777, 0o700)
        modes = {f.name: f.stat().st_mode & 0o777 for f in d.iterdir()}
        self.assertEqual(modes, {"s1.json": 0o600, "s1.json.lock": 0o600, "s1.tok.json": 0o600})


if __name__ == "__main__":
    unittest.main()
