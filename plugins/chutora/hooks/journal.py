"""觀察紀錄（observations.jsonl）的開關、隱私設定與寫入，給各個 hook 用。欄位說明見 observe.py。"""
import json
import os
import time

from core.paths import conf_dir
from entry import hub

KEEP_ARCHIVES = 5


def enabled():
    if os.environ.get("CHUTORA_OBSERVE", "").strip() == "0":
        return False
    try:
        with open(os.path.join(conf_dir(), "observe")) as f:
            return f.read().strip().lower() != "off"
    except OSError:
        return True


def privacy():
    """回傳 ("strict"|"normal", 來源)。環境變數優先，其次 ~/.claude/chutora/observe-privacy。"""
    v = os.environ.get("CHUTORA_OBSERVE_PRIVACY", "").strip().lower()
    if v in ("strict", "normal"):
        return v, "CHUTORA_OBSERVE_PRIVACY=" + v
    try:
        with open(os.path.join(conf_dir(), "observe-privacy")) as f:
            if f.read().strip().lower() == "strict":
                return "strict", hub("observe privacy strict")
    except OSError:
        pass
    return "normal", ""


def strict():
    return privacy()[0] == "strict"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def agent_of(data):
    t = data.get("agent_type")
    return str(t).split(":")[-1] if t else "main"


def rotate(path):
    try:
        limit = float(os.environ.get("CHUTORA_OBSERVE_MAX_MB") or 5) * 1024 * 1024
    except ValueError:
        limit = 5 * 1024 * 1024
    try:
        if os.path.getsize(path) <= limit:
            return
    except OSError:
        return
    arch = os.path.join(os.path.dirname(path), "archive")
    os.makedirs(arch, exist_ok=True)
    dst = os.path.join(arch, "observations-" + time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}.jsonl")
    os.replace(path, dst)
    olds = sorted(os.path.join(arch, x) for x in os.listdir(arch) if x.startswith("observations-"))
    for old in olds[:-KEEP_ARCHIVES]:
        try:
            os.remove(old)
        except OSError:
            pass


def append(rec, cwd=None):
    """寫入一筆紀錄（已關閉時不寫）。observe.py、guard.py 與 note() 都走這裡。"""
    if not enabled():
        return
    from projectid import project_data_dir
    ddir = project_data_dir(cwd)
    rec = {k: v for k, v in rec.items() if v not in (None, "")}
    path = os.path.join(ddir, "observations.jsonl")
    rotate(path)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def where(path, cwd=None):
    """檔案路徑在觀察紀錄裡的寫法：專案內 → 相對路徑；專案外 → {"file_hash": sha256 前 12 字元}。"""
    import hashlib
    from projectid import project_info
    try:
        root = project_info(cwd)["root"]
    except Exception:
        root = None
    p = os.path.abspath(str(path or ""))
    if root and (p == root or p.startswith(root.rstrip("/") + "/")):
        return {"file": os.path.relpath(p, root)}
    return {"file_hash": hashlib.sha256(p.encode("utf-8", "replace")).hexdigest()[:12]}


def note(data, signal, **fields):
    """給 trim.py／mcptrim.py／dedup.py 用：寫一筆訊號，任何錯誤都吞掉（不影響工具結果、不輸出）。"""
    try:
        append(dict({"ts": now(), "session": data.get("session_id"), "agent": agent_of(data), "signal": signal,
                     "tool": data.get("tool_name")}, **fields), data.get("cwd"))
    except Exception:
        pass
