"""中英雙語：語言判斷優先順序，以及各 hook 的英文／中文訊息。"""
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


class LangBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.data = self.tmp / "data"

    def env(self, **kw):
        env = {k: v for k, v in os.environ.items()
               if k not in ("CHUTORA_LANG", "LC_ALL", "LC_MESSAGES", "LANG", "CLAUDE_PLUGIN_ROOT")}
        env["HOME"] = str(self.home)
        env["CLAUDE_PLUGIN_DATA"] = str(self.data)
        env["CHUTORA_WEEKLY"] = "0"
        env.update(kw)
        return env

    def lang(self, **kw):
        code = f"import sys; sys.path.insert(0, {str(HOOKS)!r}); from core.lang import lang; print(lang())"
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              env=self.env(**kw), timeout=30).stdout.strip()


class LangPickTest(LangBase):
    def test_default_is_english(self):
        self.assertEqual(self.lang(), "en")

    def test_locale_zh(self):
        self.assertEqual(self.lang(LANG="zh_TW.UTF-8"), "zh")

    def test_lc_all_wins_over_lang(self):
        self.assertEqual(self.lang(LANG="zh_TW.UTF-8", LC_ALL="en_US.UTF-8"), "en")

    def test_file_wins_over_locale(self):
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "lang").write_text("zh\n")
        self.assertEqual(self.lang(LANG="en_US.UTF-8"), "zh")

    def test_env_wins_over_file(self):
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "lang").write_text("zh\n")
        self.assertEqual(self.lang(CHUTORA_LANG="en"), "en")


class DetectLangTest(LangBase):
    def note(self, text, **kw):
        code = (f"import sys; sys.path.insert(0, {str(HOOKS)!r}); from core.lang import note_prompt_lang, lang; "
                f"note_prompt_lang({text!r}); print(lang())")
        return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              env=self.env(**kw), timeout=30).stdout.strip()

    def detected(self):
        p = self.home / ".claude" / "chutora" / "lang-detected"
        return p.read_text().strip() if p.exists() else None

    def test_chinese_prompt_is_zh(self):
        self.assertEqual(self.note("請幫我看一下這個函式為什麼會失敗，謝謝"), "zh")
        self.assertEqual(self.detected(), "zh")

    def test_english_prompt_is_en(self):
        self.assertEqual(self.note("Please look at why this function fails on empty input", LANG="zh_TW.UTF-8"), "en")
        self.assertEqual(self.detected(), "en")

    def test_explicit_setting_beats_detection(self):
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "lang").write_text("en\n")
        self.assertEqual(self.note("請幫我看一下這個函式為什麼會失敗，謝謝"), "en")
        self.assertEqual(self.note("請幫我看一下這個函式為什麼會失敗，謝謝", CHUTORA_LANG="en"), "en")

    def test_too_short_does_not_change(self):
        self.assertEqual(self.note("ok thanks"), "en")
        self.assertIsNone(self.detected())
        self.note("請幫我看一下這個函式為什麼會失敗，謝謝")
        self.assertEqual(self.note("好"), "zh")
        self.assertEqual(self.note("yes please do it"), "zh")  # 不到 20 個拉丁字母：維持原判斷

    def test_one_canned_english_prompt_does_not_flip(self):
        zh = "請幫我看一下這個函式為什麼會失敗，謝謝"
        canned = "Commit the working tree changes with a sensible message."
        pend = self.home / ".claude" / "chutora" / "lang-detected.pending"
        self.note(zh)
        self.assertEqual(self.note(canned), "zh")  # 一則英文只記候選
        self.assertEqual(self.detected(), "zh")
        self.assertTrue(pend.exists())
        self.assertEqual(self.note(zh), "zh")  # 中間插一則中文 → 候選清掉
        self.assertFalse(pend.exists())
        self.assertEqual(self.note(canned), "zh")
        self.assertEqual(self.note("Please look at why this function fails on empty input"), "en")  # 連續兩則才切
        self.assertEqual(self.detected(), "en")
        self.assertFalse(pend.exists())
        self.assertEqual(self.note(zh), "en")  # 反方向一樣要兩則
        self.assertEqual(self.note(zh), "zh")

    def test_short_prompt_keeps_pending(self):
        self.note("請幫我看一下這個函式為什麼會失敗，謝謝")
        self.note("Please look at why this function fails on empty input")
        self.assertEqual(self.note("ok"), "zh")  # 太短不算數，也不清候選
        self.assertEqual(self.note("Please look at why this function fails on empty input"), "en")

    def test_urls_and_code_are_ignored(self):
        text = "請看 https://example.com/a/very/long/path/with/many/letters\n```python\n" + "def foo(): return 1\n" * 10 + "```\n謝謝你的協助喔"
        self.assertEqual(self.note(text), "zh")

    def test_nothing_known_is_english(self):
        self.assertEqual(self.lang(), "en")

    def test_prompt_hook_writes_file_and_prints_nothing(self):
        r = subprocess.run([sys.executable, str(HOOKS / "context-check.py")], capture_output=True, text=True,
                           input=json.dumps({"prompt": "請幫我看一下這個函式為什麼會失敗，謝謝"}),
                           env=self.env(), timeout=30)
        self.assertEqual(r.stdout, "")
        self.assertEqual(self.detected(), "zh")


class HookMessagesTest(LangBase):
    def transcript(self, n):
        p = self.tmp / "t.jsonl"
        p.write_text(json.dumps({"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": n}}}) + "\n")
        return p

    def context_check(self, **kw):
        r = subprocess.run([sys.executable, str(HOOKS / "context-check.py")],
                           input=json.dumps({"transcript_path": str(self.transcript(5000))}),
                           capture_output=True, text=True, env=self.env(CONTEXT_REMIND_TOKENS="1000", CHUTORA_CONTEXT_REMIND="1", **kw), timeout=30)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_context_check_en(self):
        self.assertIn("past the 1k reminder threshold", self.context_check(CHUTORA_LANG="en"))

    def test_context_check_zh(self):
        self.assertIn("已超過 1k 的提醒門檻", self.context_check(CHUTORA_LANG="zh"))

    def loop(self, **kw):
        out = ""
        for i in range(3):
            r = subprocess.run([sys.executable, str(HOOKS / "post-tool.py")],
                               input=json.dumps({"session_id": "s", "tool_name": "Bash",
                                                 "tool_response": {"is_error": True, "stderr": f"Error: boom {i}"}}),
                               capture_output=True, text=True, env=self.env(**kw), timeout=30)
            out = r.stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def test_loop_guard_en(self):
        self.assertIn("The same error has repeated 3 times", self.loop(CHUTORA_LANG="en"))

    def test_loop_guard_zh(self):
        self.assertIn("偵測到同一個錯誤重複出現 3 次", self.loop(CHUTORA_LANG="zh"))

    def statusline(self, **kw):
        r = subprocess.run([sys.executable, str(HOOKS / "statusline.py")],
                           input=json.dumps({"model": {"display_name": "Opus"}, "context_window": {"total_input_tokens": 5000}}),
                           capture_output=True, text=True, env=self.env(CHUTORA_CONTEXT_REMIND="1", **kw), timeout=30)
        return r.stdout

    def test_statusline_en(self):
        self.assertIn("remind 100k", self.statusline(CHUTORA_LANG="en"))

    def test_statusline_zh(self):
        self.assertIn("提醒 100k", self.statusline(CHUTORA_LANG="zh"))


class SessionStartLangTest(LangBase):
    def run_hook(self, **kw):
        proj = self.tmp / "proj"
        proj.mkdir(exist_ok=True)
        return subprocess.run(["sh", str(HOOKS / "session-start.sh")], capture_output=True, text=True,
                              env=self.env(CLAUDE_PROJECT_DIR=str(proj), **kw), cwd=proj,
                              stdin=subprocess.DEVNULL, timeout=30)

    def mark_done(self):
        self.data.mkdir(exist_ok=True)
        (self.data / ".route-setup-done").touch()

    def test_english_guide_and_prompt(self):
        d = json.loads(self.run_hook(CHUTORA_LANG="en").stdout)
        self.assertIn("chutora is ready to use", d["systemMessage"])
        self.assertIn("/chutora", d["systemMessage"])
        ctx = d["hookSpecificOutput"]["additionalContext"]
        self.assertIn("delegation conventions for this session", ctx)
        self.assertIn("Current mode: balanced", ctx)

    def test_chinese_guide(self):
        self.mark_done()
        out = self.run_hook(CHUTORA_LANG="zh").stdout
        self.assertIn("本 session 的分工慣例", out)
        self.assertIn("目前模式：平衡", out)

    def test_mode_file(self):
        self.mark_done()
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "mode").write_text("economy\n")
        out = self.run_hook(CHUTORA_LANG="en").stdout
        self.assertIn("Current mode: economy", out)
        self.assertNotIn("Current mode: balanced", out)

    def test_bad_mode_falls_back(self):
        self.mark_done()
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "mode").write_text("../../etc\n")
        self.assertIn("目前模式：平衡", self.run_hook(CHUTORA_LANG="zh").stdout)

    def test_lang_file_used(self):
        self.mark_done()
        (self.home / ".claude" / "chutora").mkdir()
        (self.home / ".claude" / "chutora" / "lang").write_text("zh\n")
        self.assertIn("本 session 的分工慣例", self.run_hook(LANG="en_US.UTF-8").stdout)

    def test_every_mode_file_exists(self):
        for m in ("economy", "balanced", "quality"):
            for l in ("zh", "en"):
                self.assertTrue((HOOKS / "modes" / f"{m}.{l}.md").is_file(), (m, l))


if __name__ == "__main__":
    unittest.main()
