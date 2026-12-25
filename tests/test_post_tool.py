import json
import os

# 效果實驗（ab.py）預設會把一半的動作分到對照組；這裡測的是機制本身，固定關掉。分組另外在 test_ab.py 測
os.environ["CHUTORA_AB"] = "0"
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

    def transcript(self, model, sidechain_model=None, ctx=0):
        p = self.tmp / f"t-{model}-{ctx}.jsonl"
        usage = {"input_tokens": 2, "cache_read_input_tokens": ctx} if ctx else {}
        rows = [{"type": "user", "message": {"content": "hi"}},
                {"type": "assistant", "message": {"id": "a", "model": model, "usage": usage}}]
        if sidechain_model:
            rows.append({"type": "assistant", "isSidechain": True, "message": {"id": "b", "model": sidechain_model}})
        p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return str(p)

    def nudges(self, model, session, n=6, lang="zh", **extra):
        """同一個錯誤連續 n 次；每個案例用自己的 session，才不會被前一個案例「已提醒過」吃掉。"""
        tp = self.transcript(model, extra.pop("sidechain_model", None), extra.pop("ctx", 0))
        env = dict(self.env(), CHUTORA_LANG=lang)  # 固定語言：CI 的系統語言可能是英文
        env.update({k: extra.pop(k) for k in list(extra) if k.startswith("CHUTORA_")})
        outs = []
        for i in range(n):
            e = dict(self.err(session=session, n=i), transcript_path=tp, **extra)
            out = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(e), text=True,
                                 capture_output=True, env=env, timeout=30).stdout
            if out:
                outs.append(json.loads(out)["hookSpecificOutput"]["additionalContext"])
        return outs

    def test_sonnet_main_gets_in_place_opus_hint(self):
        outs = self.nudges("claude-sonnet-5-5", "z1", ctx=80000)
        self.assertEqual(len(outs), 2)  # 3 次、6 次各一則
        for o in outs:
            self.assertIn("直接在這個對話輸入 /model opus", o)
            self.assertNotIn("handoff.md", o)
        self.assertIn("換方向後仍卡住", outs[0])
        self.assertIn("現在就建議", outs[1])
        en = self.nudges("claude-sonnet-5-5", "e1", lang="en", ctx=80000)
        self.assertEqual(len(en), 2)
        self.assertIn("/model opus right here", en[0])

    def test_long_context_sonnet_main_gets_new_conversation_steps(self):
        outs = self.nudges("claude-sonnet-5-5", "z2", ctx=160000)
        self.assertEqual(len(outs), 2)
        for o in outs:
            self.assertIn("/model opus", o)
            self.assertIn("handoff.md", o)
            self.assertIn("開新對話", o)
            self.assertIn("約 16 萬", o)
        en = self.nudges("claude-sonnet-5-5", "e2", lang="en", ctx=160000)
        self.assertIn("new conversation", en[0])
        # 門檻可調
        low = self.nudges("claude-sonnet-5-5", "z3", ctx=80000, CHUTORA_SWITCH_NEWCHAT_CTX="50000")
        self.assertIn("開新對話", low[0])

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

    # --- 真正失敗的呼叫走 PostToolUseFailure ---

    def failed(self, error, command="python3 -c x", session="f", **extra):
        return dict({"hook_event_name": "PostToolUseFailure", "session_id": session, "tool_name": "Bash",
                     "tool_input": {"command": command}, "error": error}, **extra)

    def traceback_error(self, last):
        return ("Exit code 1\nTraceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n"
                f"    raise x\n{last}")

    def context_of(self, payload):
        out = self.run_hook(payload).stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""

    def test_failed_command_accumulates(self):
        p = self.failed(self.traceback_error("ValueError: probe-alpha error"))
        self.assertEqual(self.run_hook(p).stdout, "")
        self.assertEqual(self.run_hook(p).stdout, "")
        d = json.loads(self.run_hook(p).stdout)["hookSpecificOutput"]
        self.assertEqual(d["hookEventName"], "PostToolUseFailure")
        self.assertIn("valueerror: probe-alpha error", d["additionalContext"])

    def test_error_words_in_successful_output_do_not_count(self):
        for stdout in ("error: probe-beta", "    except OSError:", "        raise ValueError(x)",
                       "Traceback (most recent call last):", "test failed, command not found"):
            p = {"hook_event_name": "PostToolUse", "session_id": "ok", "tool_name": "Bash",
                 "tool_input": {"command": "cat a"},
                 "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False, "isImage": False}}
            for _ in range(6):
                self.assertEqual(self.run_hook(p).stdout, "", stdout)
        self.assertFalse((self.data / ".loop-guard-state.json").exists())

    def test_interrupted_call_is_ignored(self):
        p = self.failed("Exit code 130\nerror: aborted", is_interrupt=True)
        for _ in range(6):
            self.assertEqual(self.run_hook(p).stdout, "")

    def test_different_tracebacks_do_not_accumulate(self):
        for last in ("ValueError: a", "KeyError: b", "TypeError: c"):
            self.assertEqual(self.run_hook(self.failed(self.traceback_error(last))).stdout, "")

    def test_pytest_banners_are_not_the_signature(self):
        for reason in ("ValueError: a", "KeyError: b", "TypeError: c"):
            error = f"Exit code 1\n====== FAILURES ======\n______ test_x ______\nE   {reason}"
            self.assertEqual(self.run_hook(self.failed(error, command="pytest")).stdout, "")

    def test_silent_failures_merge_only_for_the_same_command(self):
        for cmd in ("false", "test -f a", "test -f b"):
            self.assertEqual(self.run_hook(self.failed("Exit code 1", command=cmd)).stdout, "")
        same = self.failed("Exit code 1", command="grep secret-word x", session="g")
        msg = [self.context_of(same) for _ in range(3)][-1]
        self.assertIn("（沒有錯誤訊息）", msg)
        self.assertNotIn("@", msg)
        # 指令內容不寫進狀態檔
        self.assertNotIn("secret-word", (self.data / ".loop-guard-state.json").read_text())

    def test_failure_event_does_not_record_usage(self):
        self.run_hook(self.failed("Exit code 1"))
        self.assertEqual(self.usage(), {})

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


class DelegateNudgeTest(unittest.TestCase):
    """交接提醒：Opus 主對話、context ≥ 6 萬、同一則提示第 3 次親手寫入時提醒一次。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.n = 0

    def env(self, **extra):
        env = os.environ.copy()
        env.update(HOME=str(self.home), CLAUDE_PLUGIN_DATA=str(self.tmp / "data"), CHUTORA_LANG="zh")
        env.pop("CHUTORA_DELEGATE", None)
        env.update(extra)
        return env

    def call(self, name="Edit", inp=None):
        self.n += 1
        return {"name": name, "input": inp if inp is not None else {"file_path": f"/x/f{self.n}.py"},
                "id": f"tu{self.n}"}

    def write(self, rows, model="claude-opus-5-5", ctx=100000, prompt="改一下", calls=()):
        """rows：先前的列；最後補一則使用者提示和 calls 裡每個工具呼叫各一則 assistant 訊息。"""
        rows = list(rows) + [{"type": "user", "uuid": f"u-{prompt}", "message": {"content": prompt}}]
        for c in calls:
            rows.append({"type": "assistant", "message": {
                "id": "m" + c["id"], "model": model,
                "usage": {"input_tokens": 1, "cache_read_input_tokens": ctx - 1},
                "content": [dict(type="tool_use", **c)]}})
            rows.append({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": c["id"], "content": "ok"}]}})
        return rows

    def hook(self, rows, tool="Edit", inp=None, session="d", **env):
        tp = self.tmp / f"t-{session}.jsonl"
        tp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        payload = {"session_id": session, "tool_name": tool, "transcript_path": str(tp),
                   "tool_input": inp if inp is not None else {"file_path": "/x/a.py"},
                   "tool_response": {"content": "ok"}, "cwd": str(self.tmp)}
        out = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(payload), text=True,
                             capture_output=True, env=self.env(**env), timeout=30).stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""

    def test_third_write_nudges_once_per_prompt(self):
        rows = self.write([], calls=[self.call(), self.call()])
        self.assertEqual(self.hook(rows), "")                       # 第 2 次：不提醒
        rows = self.write([], calls=[self.call(), self.call(), self.call()])
        msg = self.hook(rows)
        self.assertIn("chutora:worker", msg)
        self.assertIn("第 3 次", msg)
        self.assertIn("約 10 萬", msg)
        rows4 = rows + self.write([], calls=[self.call()])[1:]       # 同一則提示的第 4 次
        self.assertEqual(self.hook(rows4), "")
        nxt = rows4 + self.write([], prompt="下一則", calls=[self.call(), self.call(), self.call()])
        self.assertIn("chutora:worker", self.hook(nxt))              # 新提示重新計算

    def test_conditions_that_stay_silent(self):
        three = lambda: [self.call(), self.call(), self.call()]
        cases = {
            "sonnet": (self.write([], model="claude-sonnet-5-5", calls=three()), {}),
            "short context": (self.write([], ctx=40000, calls=three()), {}),
            "already delegated": (self.write([], calls=[self.call("Agent", {"prompt": "x"})] + three()), {}),
            "read-only bash": (self.write([], calls=[self.call("Bash", {"command": "cat a | grep b"})
                                                     for _ in range(4)]), {}),
            "switched off": (self.write([], calls=three()), {"CHUTORA_DELEGATE": "0"}),
        }
        for i, (label, (rows, env)) in enumerate(cases.items()):
            tool, inp = ("Bash", {"command": "ls"}) if label == "read-only bash" else ("Edit", None)
            self.assertEqual(self.hook(rows, tool=tool, inp=inp, session=f"c{i}", **env), "", label)

    def test_subagent_calls_never_nudge(self):
        rows = self.write([], calls=[self.call(), self.call(), self.call()])
        tp = self.tmp / "t-sub.jsonl"
        tp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        payload = {"session_id": "sub", "agent_id": "ag1", "tool_name": "Edit", "transcript_path": str(tp),
                   "tool_input": {"file_path": "/x/a.py"}, "tool_response": {"content": "ok"}}
        out = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(payload), text=True,
                             capture_output=True, env=self.env(), timeout=30).stdout
        self.assertEqual(out, "")

    def test_failed_calls_never_nudge(self):
        rows = self.write([], calls=[self.call(), self.call(), self.call()])
        tp = self.tmp / "t-fail.jsonl"
        tp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        payload = {"hook_event_name": "PostToolUseFailure", "session_id": "fail", "tool_name": "Edit",
                   "transcript_path": str(tp), "tool_input": {"file_path": "/x/a.py"},
                   "error": "String to replace not found in file."}
        out = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(payload), text=True,
                             capture_output=True, env=self.env(), timeout=30).stdout
        self.assertEqual(out, "")

    def test_writing_bash_counts_and_thresholds_are_tunable(self):
        rows = self.write([], calls=[self.call("Bash", {"command": "sed -i s/a/b/ f.py"}), self.call()])
        self.assertEqual(self.hook(rows, session="t1"), "")
        self.assertIn("chutora:worker", self.hook(rows, session="t2", CHUTORA_DELEGATE_EDITS="2"))
        rows = self.write([], ctx=30000, calls=[self.call(), self.call(), self.call()])
        self.assertIn("chutora:worker", self.hook(rows, session="t3", CHUTORA_DELEGATE_CTX="20000"))

    def test_english_message(self):
        rows = self.write([], calls=[self.call(), self.call(), self.call()])
        msg = self.hook(rows, session="en", CHUTORA_LANG="en")
        self.assertIn("chutora:worker", msg)
        self.assertIn("made 3 edits", msg)

    def observations(self):
        recs = []
        for f in (self.home / ".claude" / "chutora" / "projects").glob("*/observations.jsonl"):
            recs += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        return [r for r in recs if r.get("signal") == "ab" and r.get("feature") == "delegate"]

    def test_ab_split_records_both_arms_and_only_nudge_arm_sees_message(self):
        got = {}
        for i in range(24):
            rows = self.write([], prompt=f"p{i}", calls=[self.call(), self.call(), self.call()])
            got[f"ab{i}"] = self.hook(rows, session=f"ab{i}", CHUTORA_AB="1")
        recs = {r["session"]: r for r in self.observations()}
        self.assertEqual(set(recs), set(got))
        arms = {r["arm"] for r in recs.values()}
        self.assertEqual(arms, {"on", "off"})
        for sess, msg in got.items():
            r = recs[sess]
            self.assertEqual(bool(msg), r["arm"] == "on", sess)
            self.assertEqual((r["count"], r["ctx"], r["model"]), (3, 100000, "claude-opus-5-5"))
            self.assertTrue(r["turn"].startswith("u-p"))

    def test_ab_arm_is_deterministic_per_turn(self):
        rows = self.write([], prompt="same", calls=[self.call(), self.call(), self.call()])
        self.hook(rows, session="det", CHUTORA_AB="1")
        (self.tmp / "data" / ".delegate-nudge-state.json").unlink()   # 清掉「已提醒」再來一次
        self.hook(rows, session="det", CHUTORA_AB="1")
        arms = [r["arm"] for r in self.observations()]
        self.assertEqual(len(arms), 2)
        self.assertEqual(arms[0], arms[1])

    def test_unreadable_transcript_is_silent(self):
        payload = {"session_id": "x", "tool_name": "Edit", "transcript_path": str(self.tmp / "missing.jsonl"),
                   "tool_input": {"file_path": "/x/a.py"}, "tool_response": {"content": "ok"}}
        r = subprocess.run([sys.executable, str(POST_TOOL)], input=json.dumps(payload), text=True,
                           capture_output=True, env=self.env(), timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
