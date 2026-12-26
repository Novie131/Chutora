"""噪音輸出瘦身 hook（plugins/chutora/hooks/trim.py）的測試。一律用暫存 HOME。"""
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
TRIM = ROOT / "plugins" / "chutora" / "hooks" / "trim.py"


def npm_install_log(n=400):
    lines = ["npm warn deprecated inflight@1.0.6: This module is not supported"]
    for i in range(n):
        lines.append(f"\x1b[32mreify\x1b[0m:pkg-{i} \x1b[90mtiming\x1b[0m reifyNode:node_modules/pkg-{i} Completed in {i}ms")
    lines += ["", "added 412 packages, and audited 413 packages in 9s", "", "found 0 vulnerabilities"]
    return "\n".join(lines)


def pytest_log(n=300):
    lines = ["============================= test session starts ==============================",
             "platform darwin -- Python 3.12.1, pytest-8.3.2", "collected 300 items", ""]
    lines += [f"tests/test_mod.py::test_case_{i} PASSED                                   [{i * 100 // n:3d}%]" for i in range(n)]
    lines += ["tests/test_mod.py::test_checkout FAILED", "",
              "    def test_checkout():", ">       assert cart.total == 30",
              "E       AssertionError: assert 25 == 30", "",
              "=========================== short test summary info ============================",
              "FAILED tests/test_mod.py::test_checkout - AssertionError: assert 25 == 30",
              "======================== 1 failed, 299 passed in 3.21s ========================="]
    return "\n".join(lines)


def jest_log(n=250):
    lines = [f" PASS  src/components/C{i}.test.tsx ({i % 7 + 1}.{i % 10}s)" for i in range(n)]
    lines += ["", "Test Suites: 250 passed, 250 total", "Tests:       1210 passed, 1210 total",
              "Snapshots:   0 total", "Time:        48.3 s"]
    return "\n".join(lines)


def cargo_log(n=300):
    lines = [f"   Compiling crate{i} v0.{i}.0" for i in range(n)]
    lines += ["warning: unused variable: `x`", "  --> src/main.rs:10:9", "   |",
              "    Finished `dev` profile [unoptimized + debuginfo] target(s) in 41.20s"]
    return "\n".join(lines)


WORDS = "user order cart login token cache parse merge route batch query index".split()


def name(i):
    """各不相同的名稱：只有數字不同的行會被當成重複行收斂，量不出逐項輸出有沒有瘦到。"""
    return f"{WORDS[i % 12]}_{WORDS[i // 12 % 12]}_{WORDS[i // 144 % 12]}"


def maven_log(n=150):
    lines = ["[INFO] Scanning for projects...", "[INFO] ", "[INFO] --- maven-surefire-plugin:3.2.5:test (default-test) @ app ---"]
    for i in range(n):
        lines += [f"[INFO] Running com.acme.{name(i)}Test",
                  f"[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.0{i % 9 + 1} s -- in com.acme.{name(i)}Test"]
        if i == n // 2:
            lines += ["[WARNING] Tests run: 2, Failures: 0, Errors: 0, Skipped: 1, Time elapsed: 0.01 s -- in com.acme.SkippyTest",
                      "[ERROR] Tests run: 4, Failures: 1, Errors: 0, Skipped: 0, Time elapsed: 0.02 s <<< FAILURE! -- in com.acme.BrokenTest"]
    lines += [f"[INFO] Copying {name(i)}.jar to target/lib" for i in range(100)]
    lines += ["[INFO] Tests run: 456, Failures: 1, Errors: 0, Skipped: 1", "[INFO] BUILD SUCCESS"]
    return "\n".join(lines)


class TrimTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.conf = self.home / ".claude" / "chutora"

    def run_hook(self, command, stdout, stderr="", env=None, tool_use_id="toolu_1", **resp_extra):
        data = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": tool_use_id,
                "tool_input": {"command": command},
                "tool_response": dict({"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False}, **resp_extra)}
        e = dict(os.environ, HOME=str(self.home), CHUTORA_LANG="zh")
        e.pop("CHUTORA_TRIM", None)
        e.pop("CHUTORA_MODE", None)
        e.update(env or {})
        r = subprocess.run([sys.executable, str(TRIM)], input=json.dumps(data), capture_output=True,
                           text=True, env=e, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def new_output(self, out):
        self.assertIsNotNone(out)
        h = out["hookSpecificOutput"]
        self.assertEqual(h["hookEventName"], "PostToolUse")
        return h["updatedToolOutput"]

    # ---- 會瘦身的情況
    def test_npm_install_trimmed_keeps_summary_and_warnings(self):
        log = npm_install_log()
        new = self.new_output(self.run_hook("npm install", log))
        self.assertLess(len(new["stdout"]), len(log) // 2)
        self.assertIn("added 412 packages", new["stdout"])
        self.assertIn("found 0 vulnerabilities", new["stdout"])
        self.assertIn("npm warn deprecated inflight", new["stdout"])
        self.assertNotIn("\x1b[", new["stdout"])
        self.assertIn("Chutora 瘦身", new["stdout"])
        self.assertFalse(new["interrupted"])  # 其他欄位照抄

    def test_many_similar_warnings_folded(self):
        # 實測（Cowork）：200 行 npm warn deprecated 全被當成重要行保留，一行都沒省
        lines = [f"npm warn deprecated pkg-{i}@1.0.{i}: This package is no longer supported" for i in range(200)]
        lines += ["npm ERR! code ERESOLVE", "added 812 packages, and audited 813 packages in 14s", "found 0 vulnerabilities"]
        log = "\n".join(lines)
        new = self.new_output(self.run_hook("npm install", log))["stdout"]
        self.assertLess(len(new), len(log) // 4)
        self.assertIn("pkg-0@", new)
        self.assertIn("pkg-2@", new)
        self.assertIn("pkg-199@", new)   # 同類最後一行保留
        self.assertNotIn("pkg-100@", new)
        self.assertIn("npm ERR! code ERESOLVE", new)  # 錯誤行不摺
        self.assertIn("added 812 packages", new)
        self.assertIn("同類警告", new)

    def test_few_or_mixed_warnings_kept(self):
        # 不同類、或同類不到門檻的警告照舊全部保留
        lines = [f"npm warn deprecated pkg-{i}@1.0.{i}: old" for i in range(5)]
        lines += [f"src/file{i}.c:12:5: warning: unused variable 'x{i}'" for i in range(20)]
        lines += [f"step {i} ok-ish line" for i in range(300)]
        log = "\n".join(lines)
        new = self.new_output(self.run_hook("npm install", log))["stdout"]
        for i in range(5):
            self.assertIn(f"pkg-{i}@", new)
        for i in range(20):
            self.assertIn(f"src/file{i}.c", new)
        self.assertNotIn("同類警告", new)

    def test_chained_command_uses_noisy_segment(self):
        # 實測發現：rm -rf node_modules && npm install 原本只看第一段（rm），被當成不認得的指令而沒有瘦身
        log = npm_install_log(200)
        new = self.new_output(self.run_hook("rm -rf node_modules package-lock.json && npm install --loglevel=http", log))
        self.assertIn("Chutora 瘦身", new["stdout"])
        self.assertIn("added 412 packages", new["stdout"])
        # 讀檔類放在前面仍然維持原本規則（第一段是 cat 且沒有噪音指令 → 不動）
        self.assertIsNone(self.run_hook("cd app && cat big.log", log))

    def test_pytest_failure_lines_kept(self):
        log = pytest_log()
        new = self.new_output(self.run_hook("cd app && python -m pytest -q", log))
        s = new["stdout"]
        for must in ("FAILED tests/test_mod.py::test_checkout", "AssertionError: assert 25 == 30",
                     "assert cart.total == 30", "1 failed, 299 passed"):
            self.assertIn(must, s)
        self.assertLess(len(s), len(log) // 2)

    def test_jest_and_cargo(self):
        new = self.new_output(self.run_hook("npx jest", jest_log()))
        self.assertIn("Tests:       1210 passed", new["stdout"])
        new = self.new_output(self.run_hook("cargo build", "", cargo_log()))
        self.assertIn("warning: unused variable", new["stderr"])
        self.assertIn("--> src/main.rs:10:9", new["stderr"])
        self.assertIn("Finished `dev` profile", new["stderr"])

    def test_itemized_passes_trimmed(self):
        # 實測：413 項的 unittest -v 有 4.2 萬字元，每行結尾的 ok 都被當成摘要保留，一行都沒省
        formats = {
            "python3 -m unittest -v": "test_%s (tests.test_a.ATest.test_%s) ... ok",
            "pytest -v": "tests/test_a.py::ATest::test_%s[%s] PASSED",
            "cargo test": "test mod_a::%s::%s ... ok",
            "make deno-test": "%s handles %s ... ok (5ms)",
            "./gradlew test": "ATest > %s > handles_%s() PASSED",
            "swift test": "Test Case '-[AppTests.%s test_%s]' passed (0.001 seconds).",
            "dotnet test": "  Passed Acme.%s.Handles_%s [2 ms]",
            "make test": "[       OK ] %s.handles_%s (0 ms)",
            "make check": " 7/300 Test  #7: %s_%s ..........   Passed    0.01 sec",
            "npm test": "ok 7 - %s handles %s",
        }
        for cmd, fmt in formats.items():
            with self.subTest(cmd):
                lines = [fmt % (name(i), name(i)) for i in range(300)]
                lines[150:150] = ["test_net (tests.test_a.ATest.test_net) ... skipped 'no network'",
                                  "test_pay (tests.test_a.ATest.test_pay) ... FAIL",
                                  "ok 8 - reads the socket # SKIP no network",
                                  "ok  \tacme.dev/pkg\t0.312s"]
                lines[200:200] = ["test result: ok. 120 passed; 0 failed", "Ran 120 tests in 1.2s", "OK",
                                  "All checks: PASSED", "[  PASSED  ] 120 tests."]
                log = "\n".join(lines)
                new = self.new_output(self.run_hook(cmd, log))["stdout"]
                self.assertLess(len(new), len(log) // 2)
                for must in lines[150:154] + lines[200:205] + [lines[0], lines[-1]]:
                    self.assertIn(must, new.split("\n"))
                self.assertNotIn(lines[100], new)

    def test_maven_log_tags_are_not_json(self):
        # [INFO] 開頭曾被當成 JSON，Maven 的輸出從不瘦身
        log = maven_log()
        new = self.new_output(self.run_hook("mvn test", log))["stdout"]
        self.assertLess(len(new), len(log) // 2)
        for must in ("in com.acme.SkippyTest", "<<< FAILURE! -- in com.acme.BrokenTest",
                     "Tests run: 456, Failures: 1, Errors: 0, Skipped: 1", "BUILD SUCCESS"):
            self.assertIn(must, new)
        self.assertNotIn(f"in com.acme.{name(100)}Test", new)

    def test_other_log_tags_are_not_json(self):
        body = "\n".join(f"copy {name(i)} to dist" for i in range(400))
        for first in ("[1/5] Resolving", "[ 50%] Building C object", "[12:30:01] Using gulpfile", "[1] webpack started",
                      "[2026-01-02 12:30:01,123] INFO boot", "[\x1b[1;34mINFO\x1b[m] Scanning"):
            with self.subTest(first):
                self.assertIsNotNone(self.run_hook("make", first + "\n" + body))

    def test_unknown_long_output_is_conservative(self):
        lines = [f"processing item {i} of 3000 ok-ish" for i in range(3000)]
        log = "\n".join(lines)
        new = self.new_output(self.run_hook("./scripts/migrate.sh", log))
        s = new["stdout"]
        self.assertIn("processing item 0 of 3000", s)
        self.assertIn("processing item 2999 of 3000", s)
        # other 類保留開頭 80 行
        self.assertIn("processing item 79 of 3000", s)

    def test_progress_lines_collapsed(self):
        lines = [f"Downloading pkg.tar.gz {i}% |{'#' * (i // 5)}|" for i in range(400)]
        log = "\r".join(lines[:200]) + "\n" + "\n".join(lines[200:]) + "\nSuccessfully installed pkg-1.0"
        new = self.new_output(self.run_hook("pip install pkg", log))
        self.assertIn("Successfully installed pkg-1.0", new["stdout"])

    # ---- 不動的情況
    def test_short_output_untouched(self):
        self.assertIsNone(self.run_hook("npm install", "added 1 package in 1s"))

    def test_read_like_commands_untouched(self):
        big = "\n".join(f"line {i}" for i in range(5000))
        for cmd in ("cat big.log", "head -n 4000 a.txt", "sed -n 1,4000p a.txt", "git diff", "git show HEAD",
                    "grep -rn foo .", "npm test | tail -50", "ls -la", "python3 -c 'print(1)'"):
            self.assertIsNone(self.run_hook(cmd, big), cmd)

    def test_json_and_special_responses_untouched(self):
        big_json = json.dumps([{"i": i, "name": f"pkg-{i}"} for i in range(2000)])
        self.assertIsNone(self.run_hook("npm ls --json", big_json))
        rows = [f"{name(i)} {i}" for i in range(400)]
        for text in (json.dumps(rows, indent=1), json.dumps({"rows": rows}, indent=1), json.dumps(list(range(900)), indent=1),
                     json.dumps([[r] for r in rows], indent=1), "\n".join(f"[{i}, {i * 7}]" for i in range(900)),
                     "\n".join(f"[{i}]" for i in range(1500)), "[]\n" + "\n".join(json.dumps([r]) for r in rows),
                     "[" + "\n ".join(f"('{r}', None)," for r in rows) + "]",
                     "\x1b[1;39m[\n" + "\n".join(f'  \x1b[0;32m"{r}"\x1b[0m,' for r in rows) + "\n]"):
            with self.subTest(text[:20]):
                self.assertIsNone(self.run_hook("make report", text))
        log = npm_install_log()
        self.assertIsNone(self.run_hook("npm install", log, persistedOutputPath="/tmp/x"))
        self.assertIsNone(self.run_hook("npm install", log, backgroundTaskId="b1"))

    def test_other_tools_untouched(self):
        data = {"tool_name": "Read", "tool_input": {}, "tool_response": {"stdout": npm_install_log()}}
        e = dict(os.environ, HOME=str(self.home))
        r = subprocess.run([sys.executable, str(TRIM)], input=json.dumps(data), capture_output=True, text=True, env=e)
        self.assertEqual(r.stdout.strip(), "")

    def test_bad_input_is_silent(self):
        e = dict(os.environ, HOME=str(self.home))
        r = subprocess.run([sys.executable, str(TRIM)], input="not json", capture_output=True, text=True, env=e)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    # ---- 開關、模式、原文、統計
    def test_switch_off(self):
        log = npm_install_log()
        self.assertIsNone(self.run_hook("npm install", log, env={"CHUTORA_TRIM": "0"}))
        self.conf.mkdir(parents=True)
        (self.conf / "trim").write_text("off\n")
        self.assertIsNone(self.run_hook("npm install", log))

    def test_mode_thresholds(self):
        log = "\n".join(f"   Compiling crate{i:03d} v0.1.0-dev" for i in range(110))  # 110 行、約 3.4k 字元
        self.assertIsNone(self.run_hook("cargo build", log))  # balanced：未達 120 行／4000 字
        self.assertIsNotNone(self.run_hook("cargo build", log, env={"CHUTORA_MODE": "economy"}))
        log2 = "\n".join(f"   Compiling crate{i} v0.1.0" for i in range(200))
        self.assertIsNotNone(self.run_hook("cargo build", log2))
        self.assertIsNone(self.run_hook("cargo build", log2, env={"CHUTORA_MODE": "quality"}))

    def test_raw_saved_and_rotated(self):
        log = npm_install_log()
        new = self.new_output(self.run_hook("npm install", log, tool_use_id="toolu_abc"))
        raw = self.conf / "raw" / "toolu_abc.log"
        self.assertTrue(raw.is_file())
        self.assertIn(str(raw), new["stdout"])
        self.assertIn("reify:pkg-200", raw.read_text().replace("\x1b[32m", "").replace("\x1b[0m", ""))
        for i in range(55):
            self.run_hook("npm install", log, tool_use_id=f"toolu_{i:03d}")
        self.assertEqual(len(list((self.conf / "raw").glob("*.log"))), 50)


    @unittest.skipIf(os.name == "nt", "POSIX 權限")
    def test_raw_is_private_and_unmasked(self):
        d = self.conf / "raw"
        d.mkdir(parents=True)
        os.chmod(d, 0o755)
        new = self.new_output(self.run_hook("npm install", npm_install_log() + "\npassword=hunter22",
                                            tool_use_id="toolu_p"))
        raw = d / "toolu_p.log"
        self.assertIn(str(raw), new["stdout"])
        self.assertEqual((d.stat().st_mode & 0o777, raw.stat().st_mode & 0o777), (0o700, 0o600))
        self.assertIn("password=hunter22", raw.read_text())

    def test_stats_accumulate(self):
        log = npm_install_log()
        self.run_hook("npm install", log, tool_use_id="a")
        self.run_hook("npm install", log, tool_use_id="b")
        st = json.loads((self.conf / "trim-stats.json").read_text())
        self.assertEqual(st["count"], 2)
        self.assertGreater(st["total_chars"], len(log))
        self.assertEqual(sum(st["days"].values()), st["total_chars"])

    def test_english_note(self):
        new = self.new_output(self.run_hook("npm install", npm_install_log(), env={"CHUTORA_LANG": "en"}))
        self.assertIn("Chutora trim", new["stdout"])


if __name__ == "__main__":
    unittest.main()
