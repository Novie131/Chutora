"""發佈規則。每條規則收一個路徑，有問題回傳說明文字，沒問題回傳 None。"""
import os
import re

MAX_BYTES = 200000
EXTENSIONS = (".py", ".md", ".txt", ".json")
SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    # 名稱 = 值：引號可有可無
    re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd)['\"]?[ \t]*[=:][ \t]*"
               r"(?:'[^'\n]{12,}'|\"[^\"\n]{12,}\"|[^\s'\"(),.;\[\]{}]{12,})"),
)


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def size_rule(path):
    if os.path.getsize(path) > MAX_BYTES:
        return "檔案超過 %d bytes" % MAX_BYTES


def extension_rule(path):
    if not path.endswith(EXTENSIONS):
        return "不接受這種副檔名"


def secret_rule(path):
    text = read_text(path)
    if any(pattern.search(text) for pattern in SECRET_PATTERNS):
        return "內容像是含有金鑰或密碼"


def encoding_rule(path):
    if read_text(path).startswith("\ufeff"):
        return "請存成不含 BOM 的 UTF-8"


RULES = (size_rule, extension_rule, secret_rule, encoding_rule)
