"""「全套跑不完」那幾支測試的共用輔助；直接執行時是 check.py 的測試啟動器（檔名不是 test_ 開頭）。

「全套給了幾秒還沒跑完才算太慢」在正式程式是 30 秒，測試照著等的話一支檔會遠超過 30 秒，
所以啟動器先把這個常數調小，再跑真的 check.py。正式程式沒有任何參數或環境變數能改它。
"""
import runpy
import sys
from pathlib import Path

from check_support import ASK, CHECK, SMALL, SMALL_FORM, CheckCase, Project  # 也把 tools/ 放進搜尋路徑
import check_form

QUICK = 2  # 測試裡「給了這麼久還沒跑完就算太慢」的秒數
SHOP = "tests/test_shop.py"
NOTE = "tests/test_note.py"
SLOW_FORM = dict(SMALL_FORM, timeout=QUICK)
PICK = dict(SLOW_FORM, test_files=[SHOP])
ONE_TEST = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_one(self):\n        pass\n"
# 每跑一次全套就在專案外面記一筆，然後卡住
STUCK = ("import time\nimport unittest\n\n\nclass Stuck(unittest.TestCase):\n    def test_stuck(self):\n"
         "        with open({log!r}, 'a') as f:\n            f.write('x')\n        time.sleep(60)\n")


class SlowProject(Project):
    program = Path(__file__).resolve()

    def full_runs(self):
        """全套實際開跑過幾次。"""
        log = self.base / "full-runs"
        return len(log.read_text(encoding="utf-8")) if log.exists() else 0


class SlowCase(CheckCase):
    project_class = SlowProject

    def picking(self, *names):
        return dict(PICK, test_files=list(names))

    def slow(self, extra=None):
        """全套一定跑不完、但 test_shop.py 與 test_note.py 單獨跑很快的小專案，已送出需求。"""
        p = SlowProject(self)
        files = dict(SMALL, **{NOTE: ONE_TEST}, **(extra or {}))
        files["tests/test_stuck.py"] = STUCK.format(log=str(p.base / "full-runs"))
        for path, text in files.items():
            p.put(path, text)
        p.init()
        p.prompt(ASK)
        return p


if __name__ == "__main__":
    check_form.SLOW_AFTER = QUICK
    sys.argv[0] = str(CHECK)
    runpy.run_path(str(CHECK), run_name="__main__")
