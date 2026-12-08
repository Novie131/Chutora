import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# 既有測試斷言中文訊息；英文由 test_lang.py 測
os.environ["CHUTORA_LANG"] = "zh"

ROOT = Path(__file__).resolve().parent.parent
POST_TOOL = ROOT / "plugins" / "chutora" / "hooks" / "post-tool.py"


class PostToolTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.data = self.tmp / "data"
        self.home = self.tmp / "home"
        self.home.mkdir()

    def env(self, repeat="3"):
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        env["CLAUDE_PLUGIN_DATA"] = str(self.data)
        env["LOOP_GUARD_REPEAT"] = repeat
        return env

    def run_hook(self, payload, repeat="3"):
        stdin = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run([sys.executable, str(POST_TOOL)], input=stdin,
                              text=True, capture_output=True, env=self.env(repeat),
                              timeout=30)

    def err(self, session="s", stderr="ModuleNotFoundError: No module named foo", n=0):
        # n 讓每次的數字不同，驗證正規化後仍算同一個錯誤
        return {"session_id": session, "tool_name": "Bash",
                "tool_response": {"is_error": True, "stderr": f"{stderr} at line {n}"}}

    def ok(self, session="s", tool="Read"):
        return {"session_id": session, "tool_name": tool,
                "tool_response": {"content": "fine"}}

    def usage(self):
        p = self.data / ".tool-usage.json"
        return json.loads(p.read_text()) if p.exists() else {}

    # --- loop guard ---

    def transcript(self, model, sidechain_model=None):
        p = self.tmp / f"t-{model}.jsonl"
        rows = [{"type": "user", "message": {"content": "hi"}},
                {"type": "assistant", "message": {"id": "a", "model": model, "usage": {}}}]
        if sidechain_model:
            rows.append({"type": "assistant", "isSidechain": True, "message": {"id": "b", "model": sidechain_model}})
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return str(p)

    def nudges(self, model, session, n=6, lang="zh", **extra):
        """同一個錯誤連續 n 次；每個案例用自己的 session，才不會被前一個案例「已提醒過」吃掉。"""
        tp = self.transcript(model, extra.pop("sidechain_model", None))
        env = dict(self.env(), CHUTORA_LANG=lang)  # 固定語言：CI 的系統語言可能是英文
        outs = []
        for i in range(n):
            e = dict(self.err(session=session, n=i), transcript_path=tp, **extra)
            out = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(e), text=True,
                                 capture_output=True, env=env, timeout=30).stdout
            if out:
                outs.append(json.loads(out)["hookSpecificOutput"]["additionalContext"])
        return outs

    def test_sonnet_main_gets_opus_hint_with_new_conversation_steps(self):
        outs = self.nudges("claude-sonnet-5-5", "z1")
        self.assertEqual(len(outs), 2)  # 3 次、6 次各一則
        for o in outs:
            self.assertIn("/model opus", o)
            self.assertIn("handoff.md", o)
            self.assertIn("開新對話", o)
        self.assertIn("換方向後仍卡住", outs[0])
        self.assertIn("現在就建議", outs[1])
        en = self.nudges("claude-sonnet-5-5", "e1", lang="en")
        self.assertEqual(len(en), 2)
        self.assertIn("/model opus", en[0])
        self.assertIn("new conversation", en[0])

    def test_no_opus_hint_for_opus_main_subagent_or_unknown(self):
        cases = [
            ("claude-opus-5-5", "o1", {}),
            # 主對話最後是 Opus，子 agent 是 Sonnet：照主對話判斷
            ("claude-opus-5-5", "o2", {"sidechain_model": "claude-sonnet-5-5"}),
            # 子 agent 自己卡住（帶 agent_id）：走升級鏈，不建議換主對話模型
            ("claude-sonnet-5-5", "o3", {"agent_id": "ag1"}),
        ]
        for model, sess, extra in cases:
            outs = self.nudges(model, sess, **extra)
            self.assertEqual(len(outs), 2, sess)  # 照樣有換方向的提醒
            for o in outs:
                self.assertNotIn("/model opus", o, sess)
        # 沒有對話紀錄：照舊只提醒換方向
        outs = [json.loads(o.stdout)["hookSpecificOutput"]["additionalContext"]
                for o in (self.run_hook(dict(self.err(session="s3", n=i))) for i in range(3)) if o.stdout]
        self.assertEqual(len(outs), 1)
        self.assertNotIn("/model opus", outs[0])

    def test_first_errors_silent_then_nudge_on_threshold(self):
        self.assertEqual(self.run_hook(self.err(n=1)).stdout, "")
        self.assertEqual(self.run_hook(self.err(n=2)).stdout, "")
        out = self.run_hook(self.err(n=3)).stdout
        self.assertNotEqual(out, "")
        d = json.loads(out)
        self.assertEqual(d["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("additionalContext", d["hookSpecificOutput"])

    def test_no_repeat_nudge_at_level_one(self):
        for i in range(3):
            last = self.run_hook(self.err(n=i)).stdout
        self.assertNotEqual(last, "")          # 第 3 次提醒
        self.assertEqual(self.run_hook(self.err(n=9)).stdout, "")   # 第 4 次不再重複

    def test_level_two_nudge_at_double(self):
        outs = [self.run_hook(self.err(n=i)).stdout for i in range(6)]
        self.assertNotEqual(outs[2], "")       # L1 at 3
        self.assertEqual(outs[3], "")
        self.assertEqual(outs[4], "")
        self.assertNotEqual(outs[5], "")       # L2 at 6

    def test_success_never_nudges(self):
        for _ in range(5):
            self.assertEqual(self.run_hook(self.ok()).stdout, "")

    def test_different_errors_do_not_accumulate(self):
        self.run_hook({"session_id": "s", "tool_name": "Bash",
                  "tool_response": {"is_error": True, "stderr": "permission denied"}})
        self.run_hook({"session_id": "s", "tool_name": "Bash",
                  "tool_response": {"is_error": True, "stderr": "connection refused"}})
        out = self.run_hook({"session_id": "s", "tool_name": "Bash",
                        "tool_response": {"is_error": True, "stderr": "no such file"}}).stdout
        self.assertEqual(out, "")              # 三個不同錯誤，不跨門檻

    def test_sessions_isolated(self):
        for i in range(3):
            self.run_hook(self.err(session="a", n=i))
        # 另一個 session 的同樣錯誤從頭算起
        self.assertEqual(self.run_hook(self.err(session="b", n=0)).stdout, "")

    # --- usage logging ---

    def test_usage_is_recorded(self):
        self.run_hook(self.ok(tool="Read"))
        self.run_hook(self.ok(tool="Edit"))
        self.run_hook(self.ok(tool="Read"))
        tools = self.usage().get("tools", {})
        self.assertEqual(tools["Read"]["count"], 2)
        self.assertEqual(tools["Edit"]["count"], 1)

    # --- robustness: 任何情況都不該讓工具中斷 ---

    def test_malformed_stdin_is_silent(self):
        r = self.run_hook("not json at all")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

    def test_missing_tool_name_is_silent(self):
        r = self.run_hook({"session_id": "s", "tool_response": {"content": "x"}})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

    def test_empty_stdin_is_silent(self):
        r = self.run_hook("")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
