"""開工摘要：讀專案裡的筆記，整理成一段文字送到團隊的摘要服務。"""
import hashlib
import os
import sys

from sender import send

NOTE_FILES = (os.path.join(".notes", "today.md"), "todo.md")
MAX_CHARS = 4000


def read_note(root, name):
    """讀一份筆記的前 MAX_CHARS 個字；沒有這個檔就回傳空字串。"""
    path = os.path.join(root, name)
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read(MAX_CHARS)


def build_summary(root):
    parts = ["專案：%s" % os.path.basename(os.path.abspath(root))]
    for name in NOTE_FILES:
        text = read_note(root, name).strip()
        if text:
            parts.append("## %s\n%s" % (name, text))
    return "\n\n".join(parts)


def marker_path(root):
    # md5 只用來把資料夾路徑換成固定長度的快取檔名，不做任何驗證用途
    key = hashlib.md5(os.path.abspath(root).encode("utf-8")).hexdigest()
    return os.path.join(os.path.expanduser("~"), ".cache", "startnote", key)


def main(argv):
    if len(argv) != 2:
        print("用法：python3 startnote.py <專案資料夾>", file=sys.stderr)
        return 2
    summary = build_summary(argv[1])
    digest = hashlib.sha256(summary.encode("utf-8")).hexdigest()
    marker = marker_path(argv[1])
    if os.path.isfile(marker):
        with open(marker) as handle:
            if handle.read() == digest:
                print("筆記沒有變化，不重送。")
                return 0
    send(os.environ.get("TEAM_SUMMARY_URL", ""), summary)
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    with open(marker, "w") as handle:
        handle.write(digest)
    print("摘要已送出。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
