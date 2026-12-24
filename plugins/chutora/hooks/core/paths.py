"""使用者層級的設定與資料目錄。"""
import os


def conf_dir():
    return os.path.join(os.path.expanduser("~"), ".claude", "chutora")
