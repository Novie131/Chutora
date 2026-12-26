"""開工：指定的檔要合格（第二批驗收條件 5、6）。"""
import os
import unittest

from check_slow_support import ONE_TEST, PICK, SHOP, SlowCase


class PickedFiles(SlowCase):
    def test_c05_only_old_unittest_files_in_the_test_folder(self):
        p = self.slow({"tests/helper.py": ONE_TEST, "test_outside.py": ONE_TEST,
                       "tests/loose/test_deep.py": ONE_TEST, "tests/test_dup.py": ONE_TEST,
                       "tests/pkg/__init__.py": "", "tests/pkg/test_dup.py": ONE_TEST})
        p.put("tests/test_new.py", ONE_TEST)
        for name, why in (("tests/test_new.py", "goal"), ("tests/test_missing.py", "起點沒有"),
                          ("tests/helper.py", "test*.py"), ("test_outside.py", "不在偵測到的測試資料夾"),
                          ("tests/loose/test_deep.py", "__init__.py"), ("tests/test_dup.py", "同名"),
                          (str(p.repo / SHOP), "相對路徑"), ("../repo/" + SHOP, "相對路徑"),
                          ("tests/../" + SHOP, "相對路徑"), (SHOP + "; touch pwned", "檔名"),
                          ("tests/$(touch pwned).py", "檔名"), ("tests/test shop.py", "檔名"),
                          (SHOP + '"', "檔名"), ("tests/test_*.py", "檔名")):
            with self.subTest(name=name):
                error = p.open_rejected(self.picking(name))
                self.assertHas(error, name, why)
        self.assertFalse((p.repo / "pwned").exists() or os.path.exists("pwned"))
        self.assertIn("「test_files」", p.open_rejected(dict(PICK, test_files="tests")))

    def test_c06_the_picked_file_must_really_test_something(self):
        p = self.slow({
            "tests/test_empty.py": "import unittest\n",
            "tests/test_skipped.py": "import unittest\n\n\n@unittest.skip('x')\n" + ONE_TEST.split("\n\n\n")[1],
            "tests/test_broken.py": "import no_such_module_for_check\n",
            "tests/test_setup.py": ONE_TEST.replace(
                "    def test_one", "    @classmethod\n    def setUpClass(cls):\n        raise RuntimeError\n\n"
                                    "    def test_one"),
        })
        for name in ("tests/test_empty.py", "tests/test_skipped.py", "tests/test_broken.py", "tests/test_setup.py"):
            with self.subTest(name=name):
                self.assertHas(p.open_rejected(self.picking(SHOP, name)), name, "沒有真的測到")


if __name__ == "__main__":
    unittest.main()
