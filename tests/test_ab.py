"""效果實驗（plugins/chutora/hooks/ab.py）與各機制接上分組後的行為。一律用暫存 HOME。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "plugins" / "chutora" / "hooks"
sys.path.insert(0, str(HOOKS))
import ab  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_trim import npm_install_log  # noqa: E402


def unit_for(feature, session, want, prefix="u"):
    """找一個分到 want 組的單位名稱。"""
    for i in range(200):
        u = f"{prefix}{i}"
        if ab.arm(feature, session, u) == want:
            return u
    raise AssertionError("找不到")


class AbTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.proj = self.tmp / "proj"
        self.proj.mkdir()

    def env(self, **extra):
        e = dict(os.environ, HOME=str(self.home), CLAUDE_PLUGIN_DATA=str(self.tmp / "data"), CHUTORA_LANG="zh",
                 CHUTORA_AB="1")
        for k in ("CHUTORA_AB_SKIP", "CHUTORA_DELEGATE_AB", "CHUTORA_OBSERVE", "CHUTORA_TRIM", "CHUTORA_MODE"):
            e.pop(k, None)
        e.update(extra)
        return e

    def hook(self, hook, data, **env):
        r = subprocess.run([sys.executable, str(HOOKS / hook)], input=json.dumps(data), text=True,
                           capture_output=True, env=self.env(**env), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def records(self, feature=None):
        out = []
        for f in (self.home / ".claude" / "chutora" / "projects").glob("*/observations.jsonl"):
            out += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        return [r for r in out if r.get("signal") == "ab" and (feature is None or r.get("feature") == feature)]

    # ---- ab.py 本身

    def test_arm_is_deterministic_and_roughly_half(self):
        arms = [ab.arm("trim", "s", f"u{i}") for i in range(400)]
        self.assertEqual(arms, [ab.arm("trim", "s", f"u{i}") for i in range(400)])
        self.assertTrue(150 < arms.count("on") < 250, arms.count("on"))
        self.assertNotEqual([ab.arm("trim", "s", f"u{i}") for i in range(40)],
                            [ab.arm("dedup", "s", f"u{i}") for i in range(40)])   # 各機制各自分組

    def test_switches(self):
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        os.environ.update(HOME=str(self.home), CHUTORA_AB="1")
        os.environ.pop("CHUTORA_OBSERVE", None)
        self.assertTrue(ab.enabled())
        os.environ["CHUTORA_AB"] = "0"
        self.assertFalse(ab.enabled())
        os.environ.pop("CHUTORA_AB")
        conf = self.home / ".claude" / "chutora"
        conf.mkdir(parents=True)
        (conf / "ab").write_text("off")
        self.assertFalse(ab.enabled())
        (conf / "ab").write_text("on")
        self.assertTrue(ab.enabled())
        os.environ["CHUTORA_OBSERVE"] = "0"          # 沒有觀察紀錄就不做實驗
        self.assertFalse(ab.enabled())
        os.environ.pop("CHUTORA_OBSERVE")
        os.environ["CHUTORA_AB_SKIP"] = "trim, dedup"
        self.assertTrue(ab.skipped("dedup") and not ab.skipped("ask"))
        os.environ["CHUTORA_DELEGATE_AB"] = "0"
        self.assertTrue(ab.skipped("delegate"))

    def test_gate_off_is_on_when_disabled(self):
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        os.environ.update(HOME=str(self.home), CHUTORA_AB="0")
        u = unit_for("trim", "s", "off")
        self.assertTrue(ab.gate("trim", {"session_id": "s"}, u))
        self.assertTrue(ab.gate("no-such-feature", {"session_id": "s"}, u))

    # ---- 各機制

    def bash(self, tuid):
        return {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": tuid, "session_id": "s",
                "cwd": str(self.proj), "tool_input": {"command": "npm install"},
                "tool_response": {"stdout": npm_install_log(), "stderr": "", "interrupted": False, "isImage": False}}

    def test_trim_control_keeps_output_and_drops_raw(self):
        on, off = unit_for("trim", "s", "on", "toolu_on"), unit_for("trim", "s", "off", "toolu_off")
        self.assertIsNotNone(self.hook("trim.py", self.bash(on)))
        self.assertIsNone(self.hook("trim.py", self.bash(off)))
        raw = self.home / ".claude" / "chutora" / "raw"
        names = {p.name for p in raw.iterdir()} if raw.exists() else set()
        self.assertTrue(any(on in n for n in names))
        self.assertFalse(any(off in n for n in names))
        recs = {r["unit"]: r for r in self.records("trim")}
        self.assertEqual((recs[on]["arm"], recs[off]["arm"]), ("on", "off"))
        self.assertGreater(recs[off]["saved_chars"], 1000)       # 對照組也記下「本來會省多少」
        self.assertEqual(recs[off]["unit_kind"], "call")

    def test_ab_off_means_always_on(self):
        off = unit_for("trim", "s", "off", "toolu_off")
        self.assertIsNotNone(self.hook("trim.py", self.bash(off), CHUTORA_AB="0"))
        self.assertEqual(self.records("trim"), [])

    def test_ask_explicit_never_in_experiment(self):
        data = {"hook_event_name": "UserPromptSubmit", "session_id": "s", "cwd": str(self.proj),
                "prompt": "先問我，再動手"}
        for _ in range(3):
            self.assertIsNotNone(self.hook("ask.py", data))
        self.assertEqual(self.records("ask"), [])
        unsure = dict(data, prompt="我不太清楚要怎麼做")
        outs = [self.hook("ask.py", unsure) for _ in range(1)]
        recs = self.records("ask")
        self.assertEqual(len(recs), 1)
        self.assertEqual(bool(outs[0]), recs[0]["arm"] == "on")

    def test_remind_is_per_session(self):
        def transcript(name):
            p = self.tmp / name
            p.write_text(json.dumps({"type": "assistant", "message": {"id": name, "usage": {"input_tokens": 5000}}}))
            return str(p)
        # 以 session 為單位：session 與 unit 都是 session_id
        on = next(f"s{i}" for i in range(200) if ab.arm("remind", f"s{i}", f"s{i}") == "on")
        off = next(f"s{i}" for i in range(200) if ab.arm("remind", f"s{i}", f"s{i}") == "off")
        env = dict(CONTEXT_REMIND_TOKENS="1000", CHUTORA_CONTEXT_REMIND="1")
        r_on = self.hook("context-check.py", {"session_id": on, "cwd": str(self.proj),
                                             "transcript_path": transcript("a.jsonl")}, **env)
        r_off = self.hook("context-check.py", {"session_id": off, "cwd": str(self.proj),
                                              "transcript_path": transcript("b.jsonl")}, **env)
        self.assertIsNotNone(r_on)
        self.assertIsNone(r_off)
        self.assertEqual({r["arm"] for r in self.records("remind")}, {"on", "off"})

    def test_loop_guard_control_is_silent_but_recorded(self):
        def err(sess, n):
            return {"session_id": sess, "tool_name": "Bash", "cwd": str(self.proj),
                    "tool_response": {"is_error": True, "stderr": f"ModuleNotFoundError: No module named foo {n}"}}
        got = {}
        for s in ("L1", "L2", "L3", "L4", "L5", "L6"):
            outs = [self.hook("post-tool.py", err(s, i), LOOP_GUARD_REPEAT="3") for i in range(6)]
            got[s] = [o for o in outs if o]
        recs = self.records("loop")
        by = {}
        for r in recs:
            by.setdefault(r["session"], []).append(r)
        self.assertEqual(set(by), set(got))
        for s, rs in by.items():
            self.assertEqual([r["level"] for r in rs], [1, 2])          # 兩段提醒都記
            self.assertEqual(len({r["arm"] for r in rs}), 1)             # 同一種錯誤同一組
            self.assertEqual(len(got[s]), 2 if rs[0]["arm"] == "on" else 0)
        self.assertEqual({rs[0]["arm"] for rs in by.values()}, {"on", "off"})

    def test_dedup_control_sends_full_content(self):
        f = self.proj / "big.py"
        content = "x = 1\n" * 400
        f.write_text(content)

        def read(tuid, tp):
            return {"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_use_id": tuid, "session_id": "d",
                    "cwd": str(self.proj), "transcript_path": tp, "tool_input": {"file_path": str(f)},
                    "tool_response": {"type": "text", "file": {"filePath": str(f), "content": content,
                                                               "numLines": 400, "startLine": 1, "totalLines": 400}}}
        on, off = unit_for("dedup", "d", "on", "r_on"), unit_for("dedup", "d", "off", "r_off")
        results = {}
        for second in (off, on):
            first = "first_" + second
            tp = self.tmp / f"t-{second}.jsonl"
            tp.write_text("\n".join(json.dumps(r) for r in [
                {"uuid": "1", "parentUuid": None, "type": "assistant",
                 "message": {"content": [{"type": "tool_use", "id": first, "name": "Read"}]}},
                {"uuid": "2", "parentUuid": "1", "type": "user",
                 "message": {"content": [{"type": "tool_result", "tool_use_id": first}]}},
                {"uuid": "3", "parentUuid": "2", "type": "assistant",
                 "message": {"content": [{"type": "tool_use", "id": second, "name": "Read"}]}}]) + "\n")
            self.hook("dedup.py", read(first, str(tp)))
            results[second] = self.hook("dedup.py", read(second, str(tp)))
        self.assertIsNotNone(results[on])
        self.assertIsNone(results[off])
        self.assertEqual({r["arm"] for r in self.records("dedup")}, {"on", "off"})


if __name__ == "__main__":
    unittest.main()
