"""tools/slim.py 測試：結束碼不變、失敗與結構化輸出原樣、瘦身時原文找得回來、存不了原文就不瘦身。"""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLIM = ROOT / "tools" / "slim.py"
LINES = "".join(f"line {i}\n" for i in range(900))
LOOP = "i=0; while [ $i -lt 900 ]; do echo \"line $i\"; i=$((i+1)); done"


class SlimTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, TMPDIR=str(self.tmp), HOME=str(self.tmp), CHUTORA_LANG="zh")

    def run_slim(self, *args, stdin="", script=SLIM, **env):
        return subprocess.run([sys.executable, str(script), *args], input=stdin.encode(), capture_output=True,
                              env=dict(self.env, **env), timeout=30)

    def raws(self):
        return sorted(self.tmp.glob("chutora-raw-*.log"))

    def assert_slimmed(self, r, original=LINES):
        out = r.stdout.decode()
        self.assertIn("略過", out)
        self.assertLess(len(out), len(original))
        path = Path(re.search(r"完整原文：(\S+?\.log)", out).group(1))
        self.assertEqual(path.read_text(), original)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_long_output_is_slimmed_and_original_kept(self):
        r = self.run_slim(LOOP)
        self.assertEqual(r.returncode, 0)
        self.assert_slimmed(r)
        self.assertTrue(r.stdout.startswith(b"line 0\n"))
        self.assertIn(b"line 899\n", r.stdout)

    def test_argv_form_and_symlink(self):
        link = self.tmp / "slim-link.py"
        link.symlink_to(SLIM)
        self.assert_slimmed(self.run_slim("--mode", "economy", "--", "sh", "-c", LOOP, script=link))

    def test_failure_is_printed_in_full_with_same_exit_code(self):
        r = self.run_slim(LOOP + "; echo oops >&2; exit 7")
        self.assertEqual((r.returncode, r.stdout.decode()), (7, LINES + "oops\n"))
        self.assertEqual(self.raws(), [])

    def test_stderr_is_merged_in_order(self):
        r = self.run_slim("sh", "-c", "echo a; echo b >&2; echo c")
        self.assertEqual((r.stdout, r.stderr), (b"a\nb\nc\n", b""))
        self.assertEqual(self.raws(), [])

    def test_command_options_belong_to_the_command(self):
        r = self.run_slim(sys.executable, "-c", "import sys; print(sys.argv[1:])", "--mode", "x", "--", "-h")
        self.assertEqual(r.stdout.decode().strip(), "['--mode', 'x', '--', '-h']")

    def test_read_commands_run_untouched(self):
        big = self.tmp / "big.txt"
        big.write_text(LINES)
        r = self.run_slim("cat", str(big))
        self.assertEqual((r.returncode, r.stdout.decode()), (0, LINES))
        self.assertEqual(self.run_slim("cat", str(self.tmp / "none")).returncode, 1)

    def test_json_is_never_cut_even_after_warnings(self):
        body = "{\n" + LINES + "}\n"
        for text in (body, "npm warn config old\n" + body):
            self.assertEqual(self.run_slim(stdin=text).stdout.decode(), text)

    def test_binary_is_untouched(self):
        self.assertEqual(self.run_slim(stdin="\0" + LINES).stdout.decode(), "\0" + LINES)

    def test_pipe(self):
        self.assert_slimmed(self.run_slim(stdin=LINES))
        self.assertEqual(self.run_slim(stdin="ok\n").stdout, b"ok\n")

    def test_cannot_run(self):
        self.assertEqual(self.run_slim("no-such-cmd-x", "a").returncode, 127)
        plain = self.tmp / "plain"
        plain.write_text("x")
        self.assertEqual(self.run_slim(str(plain), "a").returncode, 126)
        self.assertEqual(self.raws(), [])

    def test_bad_usage(self):
        for args in (["--mode", "fast", "ls"], ["--nope", "ls"], ["--mode"]):
            r = self.run_slim(*args)
            self.assertEqual((r.returncode, r.stdout), (2, b""), args)

    def test_no_temp_dir_means_no_slimming(self):
        """存不了原文就不瘦身：指令照跑、輸出完整。"""
        code = ("import runpy, sys, tempfile\n"
                "def no(*a, **k): raise PermissionError(13, 'no')\n"
                "tempfile.mkstemp = no\n"
                f"sys.argv = ['slim.py', {LOOP!r}]\n"
                f"runpy.run_path({str(SLIM)!r}, run_name='__main__')\n")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, LINES))

    def test_keeps_only_recent_originals(self):
        for i in range(55):
            p = self.tmp / f"chutora-raw-old{i}.log"
            p.write_text("x")
            os.utime(p, (1000 + i, 1000 + i))
        other = self.tmp / "mine.log"
        other.write_text("x")
        self.run_slim(LOOP)
        names = [p.name for p in self.raws()]
        self.assertEqual(len(names), 50)
        self.assertNotIn("chutora-raw-old5.log", names)
        self.assertIn("chutora-raw-old6.log", names)
        self.assertTrue(other.exists())

    def test_terminated_command_still_shows_output(self):
        p = subprocess.Popen([sys.executable, str(SLIM), "sh", "-c", "echo started; exec sleep 20"],
                             stdout=subprocess.PIPE, env=self.env)
        self.addCleanup(p.stdout.close)
        for _ in range(100):
            if any(f.stat().st_size for f in self.raws()):
                break
            time.sleep(0.05)
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=10)
        self.assertEqual((p.returncode, out), (128 + signal.SIGTERM, b"started\n"))

    def test_reader_closing_early_is_quiet(self):
        r = subprocess.run(["sh", "-c", f'"{sys.executable}" "{SLIM}" "$1" | head -1', "x", LOOP + "; exit 1"],
                           capture_output=True, env=self.env, timeout=30)
        self.assertEqual((r.stdout, r.stderr), (b"line 0\n", b""))


if __name__ == "__main__":
    unittest.main()
