"""訊息語言（zh／en）：依設定、使用者提示的自動偵測、系統語系決定。"""
import os
import re

from core.paths import conf_dir

DETECT_MIN_CJK = 4      # 中文至少要有這麼多個漢字才採信（太短不更新）
DETECT_MIN_LATIN = 20   # 英文至少要有這麼多個拉丁字母才採信
DETECT_ZH_RATIO = 0.3   # 漢字占「字母類字元」的比例達到這個值記為 zh
_URL = re.compile(r"https?://\S+|www\.\S+")
_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)


def detect_lang(text):
    """從一段提示文字猜語言：回傳 "zh"、"en" 或 None（資訊不足）。純本地、不輸出。
    先去掉網址與程式碼區塊；漢字占字母類字元 >= 30%（且至少 4 字）→ zh；
    否則拉丁字母 >= 20 個 → en；其餘不判斷。"""
    if not isinstance(text, str):
        return None
    t = _CODE.sub(" ", _URL.sub(" ", text))
    cjk = latin = other = 0
    for ch in t:
        if "\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf":
            cjk += 1
        elif ch.isalpha():
            if ch.isascii() or "\u00c0" <= ch <= "\u024f":
                latin += 1
            else:
                other += 1
    total = cjk + latin + other
    if cjk >= DETECT_MIN_CJK and cjk / total >= DETECT_ZH_RATIO:
        return "zh"
    if latin >= DETECT_MIN_LATIN:
        return "en"
    return None


def detected_path():
    return os.path.join(conf_dir(), "lang-detected")


def _write_atomic(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f:
        f.write(text)
    os.replace(p + ".tmp", p)


def _read_strip(p):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return None


def note_prompt_lang(text):
    """UserPromptSubmit 時呼叫：偵測得出來就更新 ~/.claude/chutora/lang-detected（zh／en），回傳目前記錄的值。
    第一次偵測直接寫入；已有值時要「連續兩則」都是另一種語言才切換（候選先記在 lang-detected.pending），
    避免一則英文罐頭提示（例如 App 的 commit 按鈕送出的「Commit the working tree changes…」）
    或偶爾貼上的英文就把全機的語言翻掉。同語言的提示會清掉候選。
    不輸出任何東西，任何錯誤都安靜結束。"""
    try:
        got = detect_lang(text)
        if not got:
            return None
        p = detected_path()
        pend = p + ".pending"
        cur = _read_strip(p)
        if cur == got:
            if os.path.exists(pend):
                os.remove(pend)
            return got
        if cur in ("zh", "en") and _read_strip(pend) != got:
            _write_atomic(pend, got + "\n")
            return cur
        _write_atomic(p, got + "\n")
        if os.path.exists(pend):
            os.remove(pend)
        return got
    except Exception:
        return None


def lang():
    """訊息語言：zh 或 en。

    依序：環境變數 CHUTORA_LANG → ~/.claude/chutora/lang（/chutora lang 寫入）→
    ~/.claude/chutora/lang-detected（UserPromptSubmit 時依使用者提示自動偵測）→
    LC_ALL / LC_MESSAGES / LANG 第一個有值的（zh 開頭為中文）→ 英文。
    """
    def pick(v):
        v = (v or "").strip().lower()
        return "zh" if v.startswith("zh") else "en" if v.startswith("en") else None
    got = pick(os.environ.get("CHUTORA_LANG"))
    if got:
        return got
    try:
        with open(os.path.join(conf_dir(), "lang")) as f:
            got = pick(f.read())
        if got:
            return got
    except OSError:
        pass
    try:
        with open(detected_path()) as f:
            got = pick(f.read())
        if got:
            return got
    except OSError:
        pass
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(k)
        if v:
            return "zh" if v.strip().lower().startswith("zh") else "en"
    return "en"
