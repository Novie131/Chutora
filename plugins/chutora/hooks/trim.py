#!/usr/bin/env python3
"""PostToolUse（Bash）hook：噪音輸出瘦身。

又長又雜的指令輸出（安裝、建置、測試 log）在進入 context 之前先瘦身：
去色碼、收斂進度列與重複行，保留開頭、結尾、錯誤與摘要行；原文一定另存一份，
需要時 Claude 可以用 Read 讀回來。原則是寧可少砍：讀檔類指令、git diff/show、
已經自己用 head/tail/grep 過濾過的指令、結構化或 JSON 輸出都不動。
怎麼砍的規則在 core/slim.py；這裡只管 hook 收發、開關、另存原文與統計。

透過標準 PostToolUse hook 的 hookSpecificOutput.updatedToolOutput 替換 Claude 看到的
結果（Bash 的結果物件是 {stdout, stderr, interrupted, ...}，只改 stdout／stderr，其餘欄位照抄）。
失敗的指令走 PostToolUseFailure，不經過這裡，所以錯誤輸出一律完整保留。

開關：CHUTORA_TRIM=0 關閉；/chutora trim on|off 寫入 ~/.claude/chutora/trim。
門檻依模式（~/.claude/chutora/mode）：economy 較積極、quality 較保守。
真的瘦身時在觀察紀錄寫一筆 trimmed（工具、原長度、省下多少；見 observe.py）。
任何例外都安靜放行（不輸出），絕不擋住工具結果。
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from core.lang import lang  # noqa: E402
from core.paths import conf_dir  # noqa: E402
from core.slim import THRESHOLDS, classify, describe, new_totals, shrink, structured  # noqa: E402
from entry import hub  # noqa: E402

KEEP_RAW = 50


def cfg_file(name):
    try:
        with open(os.path.join(conf_dir(), name)) as f:
            return f.read().strip().lower()
    except OSError:
        return ""


def enabled():
    if os.environ.get("CHUTORA_TRIM", "").strip() == "0":
        return False
    return cfg_file("trim") != "off"


def mode():
    m = (os.environ.get("CHUTORA_MODE") or cfg_file("mode") or "balanced").strip().lower()
    return m if m in THRESHOLDS else "balanced"


def save_raw_text(tool_use_id, header, body):
    """原文另存到 ~/.claude/chutora/raw/<tool_use_id>.log（保留最近 KEEP_RAW 份），回傳路徑。"""
    d = os.path.join(conf_dir(), "raw")
    os.makedirs(d, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(tool_use_id or "unknown"))[:80] or "unknown"
    path = os.path.join(d, safe + ".log")
    with open(path, "w", encoding="utf-8", errors="replace") as f:
        f.write(header + "\n\n" + body + "\n")
    logs = sorted((os.path.join(d, x) for x in os.listdir(d) if x.endswith(".log")),
                  key=lambda q: os.path.getmtime(q))
    for old in logs[:-KEEP_RAW]:
        try:
            os.remove(old)
        except OSError:
            pass
    return path


def add_stats(saved_chars, kind="bash", session_id=None):
    """累計擋在 context 外的字元數。total_chars 是所有來源的合計；kinds 分開記 bash／dedup／mcp。
    有 session_id 時另記到這個 session 的 activity 檔，給狀態列與駕駛艙顯示「本次瘦身省≈」。"""
    if session_id:
        try:
            import deck
            deck.add_saved(session_id, saved_chars, kind)
        except Exception:
            pass
    p = os.path.join(conf_dir(), "trim-stats.json")
    try:
        with open(p) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    day = datetime.date.today().isoformat()
    days = st.get("days") or {}
    days[day] = int(days.get(day, 0)) + int(saved_chars)
    for k in sorted(days)[:-60]:  # 只留最近 60 天
        del days[k]
    kinds = st.get("kinds") or {}
    kinds[kind] = int(kinds.get(kind, 0)) + int(saved_chars)
    st.update(days=days, kinds=kinds, total_chars=int(st.get("total_chars", 0)) + int(saved_chars),
              count=int(st.get("count", 0)) + 1)
    tmp = p + ".tmp"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, p)


def ab_gate(feature, data, unit, **fields):
    """效果實驗（ab.py）：True＝照常動作；False＝這次分到對照組，不動作只記錄。ab.py 壞掉一律照常動作。"""
    try:
        import ab
        return ab.gate(feature, data, unit, **fields)
    except Exception:
        return True


def drop_raw(path):
    try:
        os.remove(path)
    except (OSError, TypeError):
        pass


def observe_trimmed(data, orig_chars, saved_chars, kind):
    """觀察紀錄：這次真的瘦身了（只寫檔、不輸出，不增加 token）。"""
    try:
        import journal
        journal.note(data, "trimmed", kind=kind, orig_chars=int(orig_chars), saved_chars=int(saved_chars))
    except Exception:
        pass


def note(stats, path):
    if lang() == "en":
        return (f"[Chutora trim: {describe(stats)} Full original: {path} "
                f"(read it with the Read tool if you need anything omitted). Turn off with CHUTORA_TRIM=0 or {hub('trim off')}.]")
    return (f"[Chutora 瘦身：{describe(stats)}"
            f"完整原文：{path}（需要被略過的內容時用 Read 讀取）。可用 CHUTORA_TRIM=0 或 {hub('trim off')} 關閉。]")


def process(data):
    """回傳要印出的 hook JSON（dict），或 None 表示不動。"""
    if data.get("tool_name") != "Bash" or not enabled():
        return None
    resp = data.get("tool_response")
    if not isinstance(resp, dict):
        return None
    if resp.get("isImage") or resp.get("backgroundTaskId") or resp.get("structuredContent") \
            or resp.get("persistedOutputPath") or resp.get("stdoutHoldsOutputEnd") or resp.get("interrupted"):
        return None
    cmd = (data.get("tool_input") or {}).get("command", "")
    kind = classify(cmd)
    if kind == "skip":
        return None
    stdout, stderr = resp.get("stdout") or "", resp.get("stderr") or ""
    if not isinstance(stdout, str) or not isinstance(stderr, str):
        return None
    if structured(stdout):
        return None
    md = mode()
    r_out, r_err = shrink(stdout, kind, md), shrink(stderr, kind, md)
    if not r_out and not r_err:
        return None
    path = save_raw_text(data.get("tool_use_id"), "$ " + cmd,
                         "--- stdout ---\n" + stdout + "\n\n--- stderr ---\n" + stderr)
    new = dict(resp)
    total = new_totals()
    for key, r in (("stdout", r_out), ("stderr", r_err)):
        if r:
            new[key] = r[0]
            for k in total:
                total[k] += r[1].get(k, 0)
    tag = note(total, path)
    if r_out:
        new["stdout"] = new["stdout"] + "\n" + tag
    else:
        new["stderr"] = new["stderr"] + "\n" + tag
    saved = len(stdout) + len(stderr) - len(new["stdout"]) - len(new["stderr"])
    if saved <= 0:
        return None
    if not ab_gate("trim", data, data.get("tool_use_id") or cmd, saved_chars=saved,
                   orig_chars=len(stdout) + len(stderr), kind="bash"):
        drop_raw(path)
        return None
    add_stats(saved, session_id=data.get("session_id"))
    observe_trimmed(data, len(stdout) + len(stderr), saved, "bash")
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": new}}


def main():
    try:
        data = json.load(sys.stdin)
        out = process(data)
    except Exception:
        return
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
