"""core/paths.py 的共用函式：claude-memory 的位置檢查、私人資料夾與暫存檔、自動忽略清單。一律用暫存資料夾。"""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "plugins" / "chutora" / "hooks"
sys.path.insert(0, str(HOOKS))
from core import paths  # noqa: E402


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        self.out = self.tmp / "outside"
        self.out.mkdir()


class MemoryDirTest(Base):
    def test_plain_and_missing(self):
        self.assertIsNone(paths.memory_dir(str(self.proj)))
        (self.proj / "claude-memory").mkdir()
        self.assertEqual(paths.memory_dir(str(self.proj)), str(self.proj / "claude-memory"))

    def test_symlink_must_stay_inside_project(self):
        link = self.proj / "claude-memory"
        (self.proj / "docs").mkdir()
        for target, ok in ((self.out, False), (self.proj, False), (self.tmp, False), (self.proj / "docs", True)):
            link.symlink_to(target)
            self.assertEqual(paths.memory_dir(str(self.proj)) is not None, ok, target)
            link.unlink()


@unittest.skipIf(os.name == "nt", "POSIX 權限")
class PrivateTest(Base):
    def test_private_dir_tightens_existing(self):
        d = self.tmp / "d"
        d.mkdir(mode=0o755)
        os.chmod(d, 0o755)
        paths.private_dir(str(d))
        self.assertEqual(mode(d), 0o700)

    def test_write_private_replaces_link_and_is_0600(self):
        victim = self.out / "victim"
        victim.write_text("keep")
        p = self.proj / "n.md"
        p.symlink_to(victim)
        paths.write_private(str(p), "new")
        self.assertEqual((victim.read_text(), p.read_text(), p.is_symlink(), mode(p)), ("keep", "new", False, 0o600))
        self.assertEqual(os.listdir(self.proj), ["n.md"])

    def test_write_private_removes_tmp_on_failure(self):
        with self.assertRaises(UnicodeEncodeError):
            paths.write_private(str(self.proj / "n.md"), "\ud83d")
        self.assertEqual(os.listdir(self.proj), [])


if __name__ == "__main__":
    unittest.main()
