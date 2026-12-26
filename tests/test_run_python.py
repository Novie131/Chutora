"""hooks/run-python.sh：CHUTORA_PYTHON 指定直譯器，沒有或不能執行就退回 PATH 上的 python3。"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "plugins" / "chutora" / "hooks" / "run-python.sh"


class RunPythonTest(unittest.TestCase):
    def run_sh(self, **env):
        e = dict(os.environ)
        e.pop("CHUTORA_PYTHON", None)
        e.update(env)
        return subprocess.run(["sh", str(RUN), "-c", "print('real-python')"], text=True,
                              capture_output=True, env=e, timeout=30).stdout.strip()

    def test_default_uses_python3(self):
        self.assertEqual(self.run_sh(), "real-python")

    def test_chutora_python_wins(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "py"
            fake.write_text("#!/bin/sh\necho fake-python \"$@\"\n")
            fake.chmod(0o755)
            self.assertTrue(self.run_sh(CHUTORA_PYTHON=str(fake)).startswith("fake-python -c"))

    def test_missing_chutora_python_falls_back(self):
        self.assertEqual(self.run_sh(CHUTORA_PYTHON="/no/such/python"), "real-python")


if __name__ == "__main__":
    unittest.main()
