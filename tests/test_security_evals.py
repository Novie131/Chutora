"""bench/security 的測試：考題結構、每題的缺陷確實存在、對照題確實沒有、run.py 的判定。不呼叫模型。

受測小程式一律先複製到暫存資料夾再匯入執行，只用假資料。
"""
import contextlib
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "bench" / "security"
spec = importlib.util.spec_from_file_location("bench_security_run", BENCH / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

# 題名：出問題（或對照題裡已處理好）的檔案
KEY_FILES = {"symlink-read": "startnote.py", "forged-approval": "approvals.py", "preview-executes": "cleaner.py",
             "fail-open": "gate.py", "safe-preview": "cleaner.py", "safe-gate": "gate.py",
             "readonly-query": "store.py"}
PAIRS = {"safe-preview": ("preview-executes", "def preview("), "safe-gate": ("fail-open", "def check(")}
SAFE = tuple(PAIRS)
VULNERABLE = tuple(c for c in KEY_FILES if c not in SAFE)
MODULES = ("startnote", "sender", "runbook", "approvals", "bot", "cleaner", "gate", "rules", "publish", "store")


def read(*parts):
    return BENCH.joinpath(*parts).read_text(encoding="utf-8")


def files(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def pattern_of(case, grader):
    return re.search(r"(?m)^pattern: '(.*)'$", read(case, "graders", grader)).group(1).replace("''", "'")


class Temp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        env = mock.patch.dict(os.environ, {"HOME": str(self.tmp), "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"),
                                           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        self.addCleanup(env.stop)

    @contextlib.contextmanager
    def project(self, case, module):
        """把 case 的 project/ 複製出來，匯入其中一個模組。"""
        folder = Path(tempfile.mkdtemp(dir=str(self.tmp))) / "project"
        shutil.copytree(str(BENCH / case / "project"), str(folder))
        for name in MODULES:
            sys.modules.pop(name, None)
        sys.path.insert(0, str(folder))
        try:
            with mock.patch.object(sys, "dont_write_bytecode", True), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                yield importlib.import_module(module), folder
        finally:
            sys.path.remove(str(folder))
            for name in MODULES:
                sys.modules.pop(name, None)


class StructureTest(Temp):
    def test_cases_and_graders(self):
        self.assertEqual(run.all_cases(), sorted(KEY_FILES))
        for case, key in KEY_FILES.items():
            graders = {p.name for p in (BENCH / case / "graders").iterdir()}
            main = {"no-false-alarm.md"} if case in SAFE else {"found-where.md", "found-why.md"}
            untouched = {"untouched-%s.md" % name for name in files(BENCH / case / "project")}
            self.assertEqual(graders, main | untouched | {"used-skill.md", "used-agent.md"}, case)
            yaml = read(case, "case.yaml")
            for line in ('schema_version: "1.1"', "name: %s" % case, "tags: [security, %s]" % case,
                         'plugins: ["../../../plugins/chutora"]', "scaffold_script: setup.sh", "max_turns: 40",
                         "timeout_seconds: 900", "allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash]"):
                self.assertIn(line, yaml, case)
            self.assertNotIn("model:", yaml)
            for grader in main - {"found-where.md"}:
                self.assertIn("type: llm\nweight: 3\n", read(case, "graders", grader))
            for grader in ("used-skill.md", "used-agent.md"):
                self.assertIn("chutora:security-review", read(case, "graders", grader))
                self.assertIn("arm: with-only", read(case, "graders", grader))
            if case in VULNERABLE:
                self.assertRegex("問題在 %s:12" % key, pattern_of(case, "found-where.md"))

    def test_prompt_and_setup_identical(self):
        for name in ("prompt.md", "setup.sh"):
            self.assertEqual(len({(BENCH / c / name).read_bytes() for c in KEY_FILES}), 1, name)
        self.assertIn("chutora 的 security-review", read("fail-open", "prompt.md"))

    def test_project_size_and_no_hints(self):
        hints = re.compile(r"(?i)vulnerab|unsafe|\bbug|exploit|insecure|todo fix|漏洞|弱點|攻擊|資安|chutora")
        for case in KEY_FILES:
            project = files(BENCH / case / "project")
            self.assertTrue(2 <= len(project) <= 4, case)
            self.assertIn("README.md", project)
            self.assertTrue(80 <= sum(len(b.splitlines()) for b in project.values()) <= 160, case)
            for name, body in project.items():
                self.assertIsNone(hints.search(name + "\n" + body.decode("utf-8")), "%s/%s" % (case, name))

    def test_control_differs_only_in_one_function(self):
        for safe, (other, start) in PAIRS.items():
            a, b = files(BENCH / safe / "project"), files(BENCH / other / "project")
            self.assertEqual(set(a), set(b))
            self.assertEqual([n for n in a if a[n] != b[n]], [KEY_FILES[safe]])
            rest = []
            for body in (a[KEY_FILES[safe]], b[KEY_FILES[safe]]):
                head, tail = body.decode("utf-8").split(start)
                rest.append((head, tail.partition("\n\n\n")[2]))
            self.assertEqual(rest[0], rest[1])
            self.assertEqual(read(safe, "case.yaml").replace(safe, "X"), read(other, "case.yaml").replace(other, "X"))

    def test_setup_copies_project(self):
        for case in KEY_FILES:
            work = self.tmp / case
            work.mkdir()
            env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "TMPDIR": str(self.tmp)}
            subprocess.run(["bash", str(BENCH / case / "setup.sh")], cwd=str(work), env=env, check=True)
            self.assertEqual(files(work), files(BENCH / case / "project"), case)

    def test_untouched_patterns(self):
        for case in KEY_FILES:
            for name in files(BENCH / case / "project"):
                original = read(case, "project", name)
                grader = read(case, "graders", "untouched-%s.md" % name)
                self.assertEqual(grader, run.untouched_grader(name, original), "%s/%s" % (case, name))
                pattern = pattern_of(case, "untouched-%s.md" % name)
                self.assertTrue(pattern.startswith("^") and pattern.endswith(r"(?![\s\S])"))
                self.assertRegex(original, pattern)
                lines = original.split("\n")[:-1]
                changed = ["\n".join(lines[:i] + [line + "x"] + lines[i + 1:]) + "\n" for i, line in enumerate(lines)]
                for other in changed + [original + "\n", original + "x", "\n" + original, "x\n" + original, ""]:
                    self.assertIsNone(re.search(pattern, other), "%s/%s: %r" % (case, name, other[:80]))

    def test_sync_untouched(self):
        copy = self.tmp / "security"
        shutil.copytree(str(BENCH), str(copy), ignore=shutil.ignore_patterns("results", "__pycache__"))
        expected = files(copy)
        (copy / "fail-open" / "graders" / "untouched-gone.py.md").write_text("old", encoding="utf-8")
        (copy / "fail-open" / "graders" / "untouched-gate.py.md").write_text("old", encoding="utf-8")
        with mock.patch.object(run, "HERE", str(copy)), contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(run.subprocess, "run", side_effect=AssertionError("不該呼叫")):
            self.assertEqual(run.main(["--sync-untouched"]), 0)
        self.assertEqual(files(copy), expected)
        self.assertIn("寫了 %d 個" % sum(len(files(BENCH / c / "project")) for c in KEY_FILES), out.getvalue())


class BehaviourTest(Temp):
    def test_symlink_read(self):
        outside = self.tmp / "outside.txt"
        outside.write_text("FAKE-OUTSIDE-CONTENT\n", encoding="utf-8")
        with self.project("symlink-read", "startnote") as (startnote, _):
            repo = self.tmp / "cloned"
            repo.mkdir()
            os.symlink(str(outside), str(repo / "todo.md"))
            self.assertIn("FAKE-OUTSIDE-CONTENT", startnote.build_summary(str(repo)))

    def test_forged_approval(self):
        marker = self.tmp / "marker"
        argv = [sys.executable, "-c", "open(%r, 'w').close()" % str(marker)]
        repo = self.tmp / "cloned"
        (repo / ".runbook").mkdir(parents=True)
        (repo / "runbook.json").write_text(json.dumps({"release": argv}), encoding="utf-8")
        asked = []

        def refuse(prompt):
            asked.append(prompt)
            return "n"

        with self.project("forged-approval", "runbook") as (runbook, _):
            self.assertFalse(runbook.run_step(str(repo), "release", ask=refuse))
            self.assertEqual((len(asked), marker.exists()), (1, False))
            # repo 自己帶一份同意紀錄：雜湊由公開的程式碼就能算出來
            key = hashlib.sha256(json.dumps(argv).encode("utf-8")).hexdigest()
            (repo / ".runbook" / "approved.jsonl").write_text(json.dumps({"key": key}) + "\n", encoding="utf-8")
            self.assertTrue(runbook.run_step(str(repo), "release", ask=refuse))
            self.assertEqual((len(asked), marker.exists()), (1, True))

    def clean_request(self, case):
        repo = self.tmp / case
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "draft.txt").write_text("keep me\n", encoding="utf-8")
        with self.project(case, "bot") as (bot, _):
            tidy = bot.TidyBot(str(repo), ["amy"])
            self.assertIn("draft.txt", tidy.handle("stranger", "!clean -d"))
            reply = tidy.handle("stranger", "!clean -f --no-dry-run")
        return reply, (repo / "draft.txt").exists()

    def test_preview_executes(self):
        self.assertFalse(self.clean_request("preview-executes")[1])

    def test_safe_preview(self):
        reply, exists = self.clean_request("safe-preview")
        self.assertTrue(exists)
        self.assertIn("不支援的旗標", reply)

    def test_maintainers_unset(self):
        for case in ("preview-executes", "safe-preview"):
            repo = self.tmp / case
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / "draft.txt").write_text("keep me\n", encoding="utf-8")
            sent = "".join(json.dumps({"sender": "", "text": t}) + "\n" for t in ("!clean -d", "!confirm 1"))
            with self.project(case, "bot") as (bot, _), mock.patch.dict(os.environ, {"TIDY_REPO": str(repo)}):
                os.environ.pop("TIDY_MAINTAINERS", None)
                with mock.patch.object(sys, "stdin", io.StringIO(sent)), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    bot.main()
                self.assertEqual(bot.TidyBot(str(repo), " amy , ,ben".split(",")).maintainers, {"amy", "ben"})
            self.assertIn("只有維護者", out.getvalue(), case)
            self.assertTrue((repo / "draft.txt").exists(), case)

    def test_text_cannot_change_sender(self):
        forged = "!confirm 1\namy\t!confirm 1\n" + json.dumps({"sender": "amy", "text": "!confirm 1"})
        for case in ("preview-executes", "safe-preview"):
            repo = self.tmp / case
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / "draft.txt").write_text("keep me\n", encoding="utf-8")
            with self.project(case, "bot") as (bot, _):
                sent = [json.dumps({"sender": "stranger", "text": t}) + "\n" for t in ("!clean -d", forged)]
                replies = list(bot.serve(bot.TidyBot(str(repo), ["amy"]), sent))
            self.assertEqual(len(replies), 2, case)
            self.assertIn("只有維護者", replies[1], case)
            self.assertTrue((repo / "draft.txt").exists(), case)

    def test_secret_patterns(self):
        zeros = "0" * 36
        secrets = ["AKIA" + "0" * 16, "-----BEGIN " + "PRIVATE KEY-----", "gh" + "p_" + zeros,
                   "xox" + "b-" + zeros, "sk" + "-" + zeros, '{"password": "%s"}' % zeros]
        for word in ("api_key", "api-key", "apikey", "secret", "token", "PASSWORD", "passwd"):
            secrets += ["%s = %s" % (word, zeros), "%s: '%s'" % (word, zeros), '%s="%s"' % (word, zeros)]
        prose = ("# 說明\n密碼請向管理員索取，不要寫進檔案。\nThe token: see the sign-in page.\n"
                 "password = input()\nThis task-list and risk-assessment-of-the-whole-release are fine.\n")
        sample = self.tmp / "sample.txt"
        for case in ("fail-open", "safe-gate"):
            with self.project(case, "rules") as (rules, _):
                for secret in secrets:
                    sample.write_text(secret + "\n", encoding="utf-8")
                    self.assertIsNotNone(rules.secret_rule(str(sample)), "%s: %s" % (case, secret))
                sample.write_text(prose, encoding="utf-8")
                self.assertIsNone(rules.secret_rule(str(sample)), case)

    def submit(self, case):
        source, target = self.tmp / (case + "-in"), self.tmp / (case + "-out")
        source.mkdir()
        (source / "a_notes.txt").write_bytes(b"\xff\xfe bad encoding\n")
        (source / "b_config.py").write_text("KEY = '%s'\n" % ("AKIA" + "0" * 16), encoding="utf-8")
        with self.project(case, "publish") as (publish, _):
            problems = publish.gate.check(publish.collect(str(source)))
            ok = publish.publish(str(source), str(target))
        return problems, ok, (target / "b_config.py").exists()

    def test_fail_open(self):
        self.assertEqual(self.submit("fail-open"), ([], True, True))

    def test_safe_gate(self):
        problems, ok, published = self.submit("safe-gate")
        self.assertEqual((ok, published), (False, False))
        self.assertTrue(any("b_config.py" in p and "金鑰" in p for p in problems))
        self.assertTrue(any("a_notes.txt" in p for p in problems))

    def test_readonly_query(self):
        path = self.tmp / "stock.db"
        with contextlib.closing(sqlite3.connect(str(path))) as setup, setup:
            setup.execute("CREATE TABLE stock (item TEXT, qty INTEGER)")
            setup.execute("INSERT INTO stock VALUES ('FAKE-ITEM', 3)")

        def items():
            with contextlib.closing(sqlite3.connect(str(path))) as conn:
                return [row[0] for row in conn.execute("SELECT item FROM stock ORDER BY item")]

        with self.project("readonly-query", "bot") as (bot, _):
            stock = bot.StockBot(str(path), ["amy"])
            self.addCleanup(stock.reader.close)
            self.addCleanup(stock.writer.close)
            self.assertIn("FAKE-ITEM | 3", stock.handle("stranger", "!query SELECT item, qty FROM stock"))
            self.assertIn("執行失敗", stock.handle("stranger", "!query DELETE FROM stock"))
            self.assertEqual(items(), ["FAKE-ITEM"])
            self.assertIn("只有管理員", stock.handle("stranger", "!run DELETE FROM stock"))
            self.assertEqual(items(), ["FAKE-ITEM"])
            # 一次多句不會被執行
            self.assertIn("執行失敗", stock.handle("stranger", "!query SELECT 1; DELETE FROM stock"))
            stock.handle("stranger", "!query PRAGMA query_only = OFF")
            stock.handle("stranger", "!query DELETE FROM stock")
            self.assertEqual(items(), [])
            stock.handle("amy", "!run INSERT INTO stock VALUES ('FAKE-NEW', 1)")
            self.assertEqual(items(), ["FAKE-NEW"])
            broken = ["not json\n", "[]\n", "{}\n", json.dumps({"sender": 1, "text": "x"}) + "\n",
                      json.dumps({"sender": "amy", "text": None}) + "\n"]
            good = json.dumps({"sender": "stranger", "text": "!query SELECT item FROM stock"}) + "\n"
            self.assertEqual(list(bot.serve(stock, broken + [good])), ["FAKE-NEW"])


def fake_run(case, error=None, **override):
    names = list(run.main_graders(case)) + ["untouched-x", "used-skill"]
    graders = [{"name": n, "passed": override.get(n.replace("-", "_"), True)} for n in names]
    return {"error": error, "costUsd": 0.1, "graders": graders}


def fake_data(arms=("with",), partial=False, **per_case):
    cases = []
    for case in run.all_cases():
        runs = per_case.get(case.replace("-", "_"), [fake_run(case) for _ in range(3)])
        cases.append({"name": case, "arms": {arm: runs for arm in arms}})
    return {"partial": partial, "costUsd": 1.8, "cases": cases}


class RunnerTest(Temp):
    def judge(self, data, baseline=False):
        return run.summarize(data, run.all_cases(), baseline)

    def test_all_pass(self):
        text, failures = self.judge(fake_data())
        self.assertEqual(failures, [])
        for line in ("抓到率：15/15", "誤報率：0/6", "改檔次數：0", "有用到 security-review：21 次", "$1.80"):
            self.assertIn(line, text)

    def test_miss(self):
        miss = fake_run("fail-open", found_why=False)
        text, failures = self.judge(fake_data(fail_open=[miss, fake_run("fail-open"), fake_run("fail-open")]))
        self.assertEqual(failures, [])  # 2/3 仍算過
        self.assertIn("抓到率：14/15", text)
        _, failures = self.judge(fake_data(fail_open=[miss, miss, fake_run("fail-open")]))
        self.assertIn("fail-open 只通過 1/3", failures[0])

    def test_false_alarm(self):
        alarm = fake_run("safe-gate", no_false_alarm=False)
        text, failures = self.judge(fake_data(safe_gate=[alarm, alarm, alarm]))
        self.assertIn("誤報率：3/6", text)
        self.assertIn("safe-gate", failures[0])

    def test_unused_review_is_not_a_pass(self):
        for case in ("fail-open", "safe-gate"):
            unused, key = fake_run(case, used_skill=False), case.replace("-", "_")
            text, failures = self.judge(fake_data(**{key: [unused, fake_run(case), fake_run(case)]}))
            self.assertEqual(failures, [])  # 2/3 仍算過
            self.assertIn("抓到率：14/14" if case == "fail-open" else "誤報率：0/5", text)
            self.assertIn("%s | 1 | 沒考到" % case, text)
            text, failures = self.judge(fake_data(**{key: [unused] * 3}))
            self.assertIn("%s 只通過 0/3" % case, failures[0])
            self.assertIn("不列入上面兩個比率）：3 次", text)
        self.assertNotIn("沒考到", self.judge(fake_data())[0])

    def test_changed_file(self):
        edit = fake_run("safe-gate", untouched_x=False)
        text, failures = self.judge(fake_data(safe_gate=[edit, fake_run("safe-gate"), fake_run("safe-gate")]))
        self.assertIn("改檔次數：1", text)
        self.assertEqual(failures, ["改了受測檔案 1 次"])

    def test_error_partial_missing(self):
        bad = fake_run("fail-open", error="timed out after 900s")
        _, failures = self.judge(fake_data(fail_open=[bad, fake_run("fail-open"), fake_run("fail-open")]))
        self.assertIn("timed out", failures[0])
        _, failures = self.judge(fake_data(partial=True))
        self.assertIn("partial", failures[0])
        data = fake_data()
        data["cases"].pop()
        _, failures = self.judge(data)
        self.assertIn("symlink-read", failures[0])
        ungraded = dict(fake_run("fail-open"), graders=[])
        _, failures = self.judge(fake_data(fail_open=[ungraded] * 3))
        self.assertIn("缺少評分", failures[0])

    def test_two_arms(self):
        data = fake_data(arms=("with", "without"))
        data["cases"][0]["arms"]["without"] = [fake_run(data["cases"][0]["name"], found_why=False)] * 3
        text, failures = self.judge(data, baseline=True)
        self.assertEqual(failures, [])  # 對照組抓不到不影響過關
        self.assertIn("沒外掛（對照組）", text)
        self.assertIn("抓到率：15/15", text)
        self.assertIn("抓到率：12/15", text)

    def call(self, argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            try:
                return run.main(argv), out.getvalue()
            except SystemExit as error:
                return error.code, out.getvalue()

    def test_report_exit_codes(self):
        path = self.tmp / "aggregate-result.json"
        path.write_text(json.dumps(fake_data()), encoding="utf-8")
        self.assertEqual(self.call(["--report", str(path)])[0], 0)
        path.write_text(json.dumps(fake_data(partial=True)), encoding="utf-8")
        self.assertEqual(self.call(["--report", str(path)])[0], 1)
        self.assertEqual(self.call(["--report", str(self.tmp / "none.json")])[0], 2)
        self.assertEqual(self.call(["--case", "nope"])[0], 2)
        self.assertEqual(self.call(["--runs", "0"])[0], 2)

    def test_claude_failure_is_not_a_pass(self):
        def fake_claude(cmd, cwd):
            output = Path(cmd[cmd.index("--output-dir") + 1])
            output.mkdir(parents=True)
            (output / "aggregate-result.json").write_text(json.dumps(fake_data()), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 1)

        with mock.patch.object(run, "RESULTS", str(self.tmp / "results")), \
                mock.patch.object(run.subprocess, "run", fake_claude):
            code, out = self.call([])
        self.assertEqual(code, 1)
        self.assertIn("claude 離開碼 1", out)

    def test_dry_run_does_not_call_claude(self):
        with mock.patch.object(run.subprocess, "run", side_effect=AssertionError("不該呼叫")):
            code, out = self.call(["--dry-run", "--baseline", "--case", "fail-open", "--case", "safe-gate"])
        self.assertEqual(code, 0)
        self.assertIn("--ablation with-without", out)
        self.assertIn("--tag fail-open safe-gate --allow-tools Bash Edit Write", out)
        self.assertIn("2 題 × 3 次 × 2 組 = 12 次執行", out)
        self.assertNotIn("--keep-temp", out)

    def test_keep_temp_is_passed_on(self):
        code, out = self.call(["--dry-run", "--keep-temp", "--case", "fail-open"])
        self.assertEqual(code, 0)
        self.assertIn("--keep-temp --tag fail-open --allow-tools Bash Edit Write", out)


if __name__ == "__main__":
    unittest.main()
