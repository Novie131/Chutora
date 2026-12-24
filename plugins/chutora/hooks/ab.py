#!/usr/bin/env python3
"""效果實驗（隨機分組）：讓 Chutora 的每個機制在使用者自己的日常使用裡證明有沒有用。只用標準函式庫。

做法：機制準備好要動作（瘦身、去重、提醒…）的那一刻，呼叫 gate(feature, data, unit, **欄位)：
  - 依「機制｜session｜單位」的雜湊分到 on（照常動作）或 off（不動作，只記下「本來會動作」）；
    同一個單位永遠同一組，可重現。
  - 兩組都寫一筆觀察紀錄 signal=ab（feature、arm、unit、tool_use_id 與機制自己的欄位，例如省下幾個字元）。
  - 回傳 True 才動作。
同一段時間、同樣的工作內容裡比較兩組，任務大小的差異互相抵銷；分析見 abreport.py（/chutora ab report）。

單位（UNITS）：每次工具呼叫（瘦身、去重）、每則提示（交接提醒、反問）、每個 session（context 提醒）、
每種錯誤（loop guard）。安全相關的（危險守門、決策引擎）與使用者明確要求的（「先問我」）不做實驗。

開關（預設開）：CHUTORA_AB=0／1，或 /chutora ab off|on（寫入 ~/.claude/chutora/ab）。
觀察紀錄關閉時不做實驗：沒有紀錄可分析，關掉一半功能只是白白損失。
只想讓某個機制不參加：CHUTORA_AB_SKIP=trim,dedup（逗號分隔）。舊的 CHUTORA_DELEGATE_AB=0 等同略過 delegate。
任何例外都當作 on（照常動作），絕不因為實驗壞掉而改變行為。
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.paths import conf_dir  # noqa: E402

UNITS = {
    "trim": "call", "mcp-trim": "call", "dedup": "call",
    "delegate": "turn", "ask": "prompt",
    "remind": "session", "loop": "episode",
}


def _conf(name):
    try:
        with open(os.path.join(conf_dir(), name)) as f:
            return f.read().strip().lower()
    except OSError:
        return ""


def enabled():
    v = (os.environ.get("CHUTORA_AB") or "").strip().lower()
    if v in ("0", "off", "false", "no"):
        return False
    if not v and _conf("ab") == "off":
        return False
    try:
        import journal
        return journal.enabled()
    except Exception:
        return False


def skipped(feature):
    if feature == "delegate" and (os.environ.get("CHUTORA_DELEGATE_AB") or "").strip() == "0":
        return True
    skip = {s.strip() for s in (os.environ.get("CHUTORA_AB_SKIP") or "").split(",") if s.strip()}
    return feature in skip


def arm(feature, session_id, unit):
    h = hashlib.sha256(f"{feature}|{session_id}|{unit}".encode("utf-8", "replace")).digest()
    return "on" if h[0] % 2 == 0 else "off"


def gate(feature, data, unit, **fields):
    """回傳 True＝照常動作。實驗開著時記一筆 ab 紀錄（兩組都記）。"""
    try:
        if feature not in UNITS or skipped(feature) or not enabled():
            return True
        sid = data.get("session_id") or data.get("sessionId") or ""
        a = arm(feature, sid, unit)
        import journal
        journal.note(data, "ab", feature=feature, arm=a, unit=str(unit)[:200], unit_kind=UNITS[feature],
                     tool_use_id=data.get("tool_use_id"), **fields)
        return a == "on"
    except Exception:
        return True


def prompt_unit(data):
    """UserPromptSubmit 沒有提示的 id：用 session＋提示內容＋時間的雜湊當單位。"""
    p = data.get("prompt") or ""
    import time
    return hashlib.sha256(f"{p}|{int(time.time())}".encode("utf-8", "replace")).hexdigest()[:16]
