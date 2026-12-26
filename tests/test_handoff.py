"""交接筆記產生器（core/handoff.py）與不靠外掛的入口 tools/handoff.py。一律用暫存 HOME 與暫存 git repo。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "handoff.py"
sys.path.insert(0, str(ROOT / "plugins" / "chutora" / "hooks"))
from core import handoff  # noqa: E402

KEY = "sk-ant-" + "a1B2c3D4" * 5
PEM = "-----BEGIN RSA PRIVATE KEY-----\n" + "MIIEabcd" * 60 + "\n-----END RSA PRIVATE KEY-----"


def part(text, title):
    return text.split("## " + title + "\n")[1].split("\n## ")[0].strip().splitlines()


class RenderTest(unittest.TestCase):
    def render(self, f, **kw):
        with tempfile.TemporaryDirectory() as d:  # 不是 git 專案
            return handoff.render(f, d, "zh", **kw)

    def test_keeps_latest_and_dedupes(self):
        f = handoff.Facts()
        f.prompt("你搞錯了，不是這個檔")
        for i in range(8):
            f.prompt(f"問題 {i}")
            f.failed(f"cmd{i}", "Traceback\n  x\nError: 壞了\n結尾")
            f.touched(f"f{i}.py")
        f.failed("cmd4", "Traceback\n  x\nError: 壞了\n結尾")
        f.touched("f0.py")
        t = self.render(f)
        self.assertEqual(part(t, "最近的使用者提示"), [f"- 問題 {i}" for i in range(3, 8)])
        self.assertEqual(part(t, "使用者糾正過"), ["- 你搞錯了，不是這個檔"])  # 已被擠出最近 5 則仍留著
        self.assertEqual(part(t, "試過但失敗（新對話別再重來）"), [f"- cmd{i} → Error: 壞了" for i in (3, 5, 6, 7, 4)])
        self.assertEqual(part(t, "碰過的檔案"), [f"- f{i}.py" for i in (1, 2, 3, 4, 5, 6, 7, 0)])
        self.assertEqual(part(t, "分支"), ["（無）"])

    def test_private_key_does_not_swallow_the_rest(self):
        """貼了私鑰的那一則遮掉就好，後面的段落要留著。"""
        f = handoff.Facts()
        f.prompt("用這把 " + PEM + " 連線")
        f.prompt("還有這個 " + PEM[:900])  # 沒貼完整，找不到結尾
        f.touched("a.py")
        t = self.render(f)
        self.assertNotIn("MIIE", t)
        self.assertEqual(part(t, "最近的使用者提示"), ["- 用這把 [REDACTED] 連線", "- 還有這個 [REDACTED]"])
        self.assertEqual(part(t, "碰過的檔案"), ["- a.py"])

    def test_key_cut_by_length_limit_leaves_nothing(self):
        for limit, add in ((handoff.PROMPT_CHARS, "prompt"), (handoff.FAIL_CHARS, "failed")):
            for before in range(limit - 30, limit + 1):
                f = handoff.Facts()
                getattr(f, add)("字" * before + " " + KEY)
                self.assertNotIn("sk-ant", self.render(f), (add, before))

    def test_every_section_is_redacted(self):
        f = handoff.Facts()
        f.prompt("password=hunter22")
        f.failed(f"curl -H 'x: {KEY}'", f"error: token {KEY}")
        f.touched("/p/" + KEY)
        f.todos = [{"content": "換掉 " + KEY}]
        t = self.render(f)
        self.assertNotIn("hunter22", t)
        self.assertNotIn("a1B2", t)

    def test_half_emoji_still_written(self):
        """對話紀錄裡被切斷的表情符號不能讓整份筆記寫不出來。"""
        f = handoff.Facts()
        f.prompt("好 \ud83d")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "n.md")
            handoff.write(p, self.render(f))
            self.assertIn("- 好 ?", Path(p).read_text(encoding="utf-8"))
            self.assertEqual(os.listdir(d), ["n.md"])


class ToolTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CHUTORA_", "CLAUDE_", "GIT_"))}
        self.env.update(HOME=str(self.tmp), CHUTORA_LANG="zh")

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.proj), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                       check=True, capture_output=True, env=self.env)

    def run_tool(self, *args, facts=None, **env):
        raw = facts if isinstance(facts, bytes) else json.dumps(facts).encode() if facts is not None else b""
        r = subprocess.run([sys.executable, str(TOOL), *args], input=raw, capture_output=True, cwd=str(self.proj),
                           env=dict(self.env, **env), timeout=30)
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def test_git_only(self):
        self.git("init", "-q", "-b", "feat/x")
        (self.proj / "已暫存.py").write_text("1")
        self.git("add", ".")
        self.assertEqual(part(self.run_tool()[1], "碰過的檔案"), ["- 已暫存.py"])  # 還沒有任何 commit
        self.git("commit", "-q", "-m", "第一個")
        (self.proj / "已暫存.py").write_text("2")
        (self.proj / "sub").mkdir()
        (self.proj / "sub" / "new.py").write_text("1")
        rc, out, err = self.run_tool()
        self.assertEqual((rc, err), (0, ""))
        self.assertRegex(out.splitlines()[0], r"^<!-- time: \d{4}-\d\d-\d\d \d\d:\d\d -->$")
        self.assertEqual(part(out, "分支"), ["feat/x"])
        self.assertIn("第一個", part(out, "最近 commit")[0])
        self.assertEqual(part(out, "碰過的檔案"), ["- 已暫存.py", "- sub/new.py"])
        self.assertEqual(part(self.run_tool("--root", "sub")[1], "碰過的檔案"), ["- new.py"])  # 相對於 --root

    def test_facts_from_stdin_and_file(self):
        facts = {"prompts": ["改 login", "", "你搞錯了，不是這個檔"], "files": ["a.py"],
                 "fails": [{"what": "pytest -q", "error": "Traceback\nImportError: x\n"}, {"what": "重開機"}],
                 "todos": [{"content": "寫測試", "status": "completed"}, {"content": "發 PR"}]}
        rc, out, err = self.run_tool("-", facts=facts)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(part(out, "最近的使用者提示"), ["- 改 login", "- 你搞錯了，不是這個檔"])
        self.assertEqual(part(out, "使用者糾正過"), ["- 你搞錯了，不是這個檔"])
        self.assertEqual(part(out, "試過但失敗（新對話別再重來）"), ["- pytest -q → ImportError: x", "- 重開機"])
        self.assertEqual(part(out, "碰過的檔案"), ["- a.py"])
        self.assertEqual(part(out, "最新待辦"), ["- [x] 寫測試", "- [ ] 發 PR"])
        self.assertNotIn("不經模型", out)  # 內容可能是模型給的，不能這樣寫
        (self.proj / "f.json").write_text(json.dumps(facts))
        self.assertEqual(self.run_tool("f.json")[1].split("\n", 2)[2], out.split("\n", 2)[2])
        self.assertIn("## Files touched", self.run_tool("f.json", CHUTORA_LANG="en")[1])

    def test_out_writes_file_and_prints_only_path(self):
        out = self.proj / "handoff-auto.md"
        rc, printed, _ = self.run_tool("--out", out.name, "-", facts={"prompts": ["第一次"]})
        self.assertEqual((rc, printed), (0, f"{out}\n"))
        self.assertEqual(self.run_tool("--out", out.name, "-", facts={"prompts": ["第二次"]})[0], 0)
        self.assertIn("第二次", out.read_text(encoding="utf-8"))
        rc, printed, err = self.run_tool("--out", out.name)  # 只有 git 資訊，不能蓋掉有內容的
        self.assertEqual((rc, printed), (2, ""))
        self.assertIn("不覆蓋", err)
        self.assertIn("第二次", out.read_text(encoding="utf-8"))

    def test_out_never_replaces_a_human_file(self):
        for name, text in (("handoff.md", "# 交接筆記\n"), ("empty.md", "")):
            (self.proj / name).write_text(text, encoding="utf-8")
            self.assertEqual(self.run_tool("--out", name, "-", facts={"prompts": ["x"]})[0], 2)
            self.assertEqual((self.proj / name).read_text(encoding="utf-8"), text)

    def test_mistakes_are_reported_not_ignored(self):
        for facts in (b"not json", b"\xff", [], {"prompt": ["x"]}, {"prompts": "x"}, {"prompts": [1]}, {"prompts": None},
                      {"fails": ["x"]}, {"fails": [{"error": "x"}]}, {"fails": [{"what": "x", "error": 1}]},
                      {"todos": [{"content": "x", "status": "done"}]}, {"todos": [{"content": "x", "status": []}]},
                      {"todos": [{"title": "x"}]}):
            rc, out, err = self.run_tool("-", facts=facts)
            self.assertEqual((rc, out), (2, ""), facts)
            self.assertTrue(err.startswith("handoff.py: "), err)
            self.assertNotIn("Traceback", err)
        for args in (("nope.json",), ("--root", "nope"), ("--out", "no/such/dir.md"), ("--out", "."), ("--bad",)):
            rc, out, err = self.run_tool(*args)
            self.assertEqual((rc, out), (2, ""), args)
            self.assertNotIn("Traceback", err)


class SafeHandoffTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))

    def test_predictable_tmp_name_is_not_followed(self):
        victim = self.tmp / "victim"
        victim.write_text("keep")
        p = self.tmp / "n.md"
        (self.tmp / ("n.md.%d.tmp" % os.getpid())).symlink_to(victim)
        handoff.write(str(p), "new")
        self.assertEqual((victim.read_text(), p.read_text()), ("keep", "new"))

    @unittest.skipIf(os.name == "nt", "假程式用 sh 寫")
    def test_untrusted_git_config_runs_nothing(self):
        """不可信 repo 的 .git 設定與 hook 不能讓我們跑 git 時執行程式。假程式只 touch 一個暫存檔。"""
        import decide
        repo, marker = self.tmp / "repo", self.tmp / "ran"
        prog = self.tmp / "prog.sh"
        prog.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n")
        prog.chmod(0o755)

        def git(*a, **kw):
            return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                  check=True, capture_output=True, text=True, **kw).stdout.strip()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "f").write_text("1")
        git("add", "f")
        git("commit", "-qm", "c")
        body = git("cat-file", "commit", "HEAD")
        head, _, msg = body.partition("\n\n")
        sig = "gpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n -----END PGP SIGNATURE-----"
        sha = git("hash-object", "-t", "commit", "-w", "--stdin", input=f"{head}\n{sig}\n\n{msg}\n")
        git("update-ref", "HEAD", sha)
        git("config", "core.fsmonitor", str(prog))
        git("config", "log.showSignature", "true")
        git("config", "gpg.program", str(prog))
        hook = repo / ".git" / "hooks" / "reference-transaction"
        hook.write_text(prog.read_text())
        hook.chmod(0o755)
        calls = {"handoff log": lambda: handoff.git(["log", "-1", "--pretty=format:%h %s"], str(repo)),
                 "handoff status": lambda: handoff.git(["status", "--porcelain"], str(repo)),
                 "decide status": lambda: decide._git(str(repo), "status", "--porcelain"),
                 "decide log": lambda: decide._git(str(repo), "log", "-1"),
                 "decide update-ref": lambda: decide._git(str(repo), "update-ref", "refs/x/y", sha)}
        for name, call in calls.items():
            call()
            self.assertFalse(marker.exists(), name)


if __name__ == "__main__":
    unittest.main()
