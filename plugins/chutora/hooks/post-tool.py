#!/usr/bin/env python3
"""PostToolUse／PostToolUseFailure hook：做三件事，任何錯誤都安靜結束，絕不中斷工作。

1) failure-loop intervention（loop guard）：同一個錯誤在這個 session 重複出現到門檻，
   就在 context 注入一句導正，提醒換個方向——只提醒，永遠不中斷、不幫使用者停。
   主對話（不是子 agent）用的是 Sonnet 時，再附一句：卡住就請使用者在這個對話直接 /model opus。
   中途換模型會用 Opus 價重寫整段快取，但實測平均只要 $0.14、最多 $0.55（2026-12-11，16 次），
   開新對話則要重新交代背景、可能漏掉試過的做法。context ≥ CHUTORA_SWITCH_NEWCHAT_CTX（預設 15 萬）
   才改建議「寫交接 → 開新對話 → /model opus」：那時重寫快取變貴，長 context 本來也該換新對話。
   什麼算錯誤：失敗的工具呼叫走 PostToolUseFailure（讀它的 error）；PostToolUse 是成功的呼叫，只有回傳
   帶結構化失敗旗標才算。成功輸出裡的 error、failed 等字眼不算（讀原始碼、echo 都會出現）。
2) 工具用量記錄：記下每個工具被用過（給 toolprune 判斷哪些工具長期沒用到）。
3) 交接提醒（delegate nudge）：主對話是 Opus、context ≥ 6 萬、同一則提示裡已經第 3 次親手改檔或跑會寫入的指令，
   而且這一輪還沒叫過子 agent 時，提醒一次：方向已定的實作交給 chutora:worker。每則提示最多一次，只提醒不擋。
   依據（2026-11-09～12-09 實測）：Opus 主對話親手動手占總成本 57%，每次約 $0.109（context 中位數 11 萬）；
   Sonnet worker 每次約 $0.053。門檻：CHUTORA_DELEGATE_CTX（預設 60000）、CHUTORA_DELEGATE_EDITS（預設 3）；
   關閉：CHUTORA_DELEGATE=0 或 /chutora delegate off。
   效果實驗（ab.py，預設開）：每則提示隨機分到 on（提醒）或 off（不提醒、只記錄），/chutora ab report 比較兩組。
   CHUTORA_DELEGATE_AB=0 或 CHUTORA_AB_SKIP=delegate 改成每次都提醒。

2、3 只在 PostToolUse 做。

設計取自 microsoft/TokenEconomizer：只透過 agent 本來就會讀的 context 作用、
保護任務成功（只在真的卡住才介入）、每個動作可逆（純提醒）。
"""
import hashlib
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.lang import lang  # noqa: E402
from entry import hub  # noqa: E402

THRESHOLD = int(os.environ.get("LOOP_GUARD_REPEAT") or 3)   # 同一錯誤重複幾次才提醒
SESS_CAP = 200          # 用量記錄最多留幾個 session id
LG_SESS_CAP = 40        # loop guard 狀態最多留幾個 session
SIG_CAP = 60            # 每個 session 最多追蹤幾種錯誤簽章

STATE_DIR = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.expanduser("~/.claude/hooks")
USAGE_PATH = os.path.join(STATE_DIR, ".tool-usage.json")
LOOP_PATH = os.path.join(STATE_DIR, ".loop-guard-state.json")
DELEGATE_PATH = os.path.join(STATE_DIR, ".delegate-nudge-state.json")

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
AGENT_TOOLS = {"Agent", "Task"}
TAIL_BYTES = 1 << 20    # 交接提醒只讀 transcript 檔尾 1MB

ERROR_MARKERS = (
    "error", "exception", "traceback", "failed", "failure", "cannot",
    "not found", "no such file", "permission denied", "command not found",
    "fatal:", "refused", "timed out", "timeout", "undefined", "unresolved",
    "錯誤", "失敗", "找不到", "無法",
)
EXIT_LINE = re.compile(r"exit code -?\d+$", re.I)     # Bash 失敗訊息的第一行，不代表錯誤內容
BANNER_LINE = re.compile(r"\s*[=_-]{3,}")             # pytest／unittest 的分隔線


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def response_text(resp):
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = []
        for k in ("stderr", "error", "message", "content", "returnDisplay", "stdout"):
            v = resp.get(k)
            if isinstance(v, str) and v.strip():
                parts.append(v.strip())
        if parts:
            return "\n".join(parts)
    try:
        return json.dumps(resp, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(resp)


def flagged_failure(resp):
    """PostToolUse 的回傳是否帶結構化的失敗旗標。不看文字內容。"""
    if not isinstance(resp, dict):
        return False
    if resp.get("is_error") or resp.get("isError") or resp.get("error"):
        return True
    code = resp.get("exit_code", resp.get("returncode"))
    return isinstance(code, int) and code != 0


def error_line(text):
    """失敗訊息裡最能代表這個錯誤的一行，回傳 (行, 認不認得出是錯誤)。"""
    lines = [ln for ln in text.splitlines()
             if ln.strip() and not EXIT_LINE.match(ln.strip()) and not BANNER_LINE.match(ln)]
    # Python traceback 的標頭每次都一樣，錯誤本身是後面第一行沒縮排的
    for i, ln in enumerate(lines):
        if ln.startswith("Traceback (most recent call last)"):
            for after in lines[i + 1:]:
                if not after[0].isspace():
                    return after.strip(), True
            break
    for ln in lines:
        if any(m in ln.lower() for m in ERROR_MARKERS):
            return ln.strip(), True
    return (lines[0].strip() if lines else ""), False


def signature(tool_name, text, tool_input=None):
    """代表錯誤的那一行，正規化成穩定簽章（去數字、路徑、空白）。
    認不出錯誤行時（例如只有 Exit code 1）加上這次呼叫的雜湊，不同指令的失敗才不會併成一種。"""
    line, known = error_line(text)
    line = re.sub(r"0x[0-9a-fA-F]+|\d+", "#", line)      # 數字、位址 → #
    line = re.sub(r"[/\\][^\s]*", "/…", line)            # 路徑 → /…
    line = re.sub(r"\s+", " ", line).strip().lower()[:100]
    if not known and tool_input:
        call = tool_input.get("command") if isinstance(tool_input, dict) else None
        if not call:
            call = json.dumps(tool_input, ensure_ascii=False, sort_keys=True)
        line += " @" + hashlib.sha1(str(call).encode("utf-8", "replace")).hexdigest()[:8]
    return (tool_name or "") + "::" + line


def record_usage(tool_name, session_id):
    st = load(USAGE_PATH)
    tools = st.setdefault("tools", {})
    sessions = st.setdefault("sessions", [])
    today = date.today().isoformat()
    if session_id and session_id not in sessions:
        sessions.append(session_id)
        del sessions[:-SESS_CAP]
    t = tools.setdefault(tool_name, {"count": 0, "sessions": 0, "last": today})
    t["count"] = t.get("count", 0) + 1
    t["last"] = today
    t["last_session"] = session_id
    # 以不同 session 數粗估「用過幾次 session」
    seen = t.setdefault("seen_sessions", [])
    if session_id and session_id not in seen:
        seen.append(session_id)
        del seen[:-20]
    t["sessions"] = len(seen)
    save(USAGE_PATH, st)


def main_model(transcript_path):
    """主對話最後一次呼叫的模型名稱（小寫）；讀不到回傳空字串。只讀檔尾 256KB。"""
    return main_model_ctx(transcript_path)[0]


def main_model_ctx(transcript_path):
    """(主對話最後一次呼叫的模型名稱小寫, 那次的 context token 數)；讀不到回傳 ("", 0)。只讀檔尾 256KB。"""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - (256 << 10)))
            lines = f.read().split(b"\n")
    except (OSError, TypeError):
        return "", 0
    for ln in reversed(lines):
        if b'"assistant"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("type") == "assistant" and not d.get("isSidechain"):
            m = (d.get("message") or {}).get("model")
            if isinstance(m, str) and m and not m.startswith("<"):
                u = (d.get("message") or {}).get("usage") or {}
                ctx = sum(int(u.get(k) or 0) for k in
                          ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                return m.lower(), ctx
    return "", 0


def opus_hint(level, en, ctx=0):
    """主對話是 Sonnet 時附在 loop guard 提醒後面的一句。level 2（提醒過仍打轉）語氣較強。
    ctx 未達 CHUTORA_SWITCH_NEWCHAT_CTX：在這個對話直接 /model opus（不用重講背景）；達到才建議開新對話。"""
    newchat = ctx >= _int_env("CHUTORA_SWITCH_NEWCHAT_CTX", 150000)
    if en:
        lead = ("Since the main conversation runs on Sonnet, now suggest switching to Opus: "
                if level == 2 else
                "The main conversation runs on Sonnet; if it is still stuck after changing direction, suggest Opus: ")
        if newchat:
            return (" " + lead + f"the context is already long (about {ctx // 1000}k tokens), so first update "
                    "handoff.md with where it is stuck and what has been tried, then ask the user to start a new "
                    "conversation (or /clear) and type /model opus at its start.")
        return (" " + lead + "ask the user to type /model opus right here in this conversation, so nothing has to be "
                "re-explained. Switching rewrites the cache once at Opus prices (measured: about $0.14 on average, "
                "$0.55 at most); no need to start a new conversation.")
    lead = "主對話是 Sonnet，現在就建議使用者換 Opus：" if level == 2 else "主對話是 Sonnet；換方向後仍卡住，就建議使用者換 Opus："
    if newchat:
        return (lead + f"context 已經很長（約 {ctx // 10000} 萬 token），先更新 handoff.md（卡在哪、已試過哪些做法），"
                "再請使用者開新對話（或 /clear），在新對話一開始輸入 /model opus。")
    return (lead + "請使用者直接在這個對話輸入 /model opus，不用開新對話、也不用重講背景。"
            "中途換模型會用 Opus 價格重寫一次快取，實測平均約 $0.14、最多約 $0.55。")


def check_loop(sig, session_id, sonnet_main=False, data=None, ctx=0):
    """記一次失敗（sig 見 signature()），到門檻回傳要注入的提醒，否則 None。"""
    st = load(LOOP_PATH)
    order = st.setdefault("_order", [])
    sess = st.setdefault(session_id or "_none", {"sigs": {}, "nudged": {}})
    if session_id and session_id in order:
        order.remove(session_id)
    order.append(session_id or "_none")
    for old in order[:-LG_SESS_CAP]:
        st.pop(old, None)
    st["_order"] = order[-LG_SESS_CAP:]

    sigs = sess.setdefault("sigs", {})
    nudged = sess.setdefault("nudged", {})
    sigs[sig] = sigs.get(sig, 0) + 1
    if len(sigs) > SIG_CAP:
        # 丟掉次數最少的，保留反覆出現的
        for k in sorted(sigs, key=sigs.get)[: len(sigs) - SIG_CAP]:
            sigs.pop(k, None)
            nudged.pop(k, None)
    count = sigs[sig]
    level = nudged.get(sig, 0)
    msg = None
    en = lang() == "en"
    if count >= THRESHOLD * 2 and level < 2:
        nudged[sig] = 2
        msg = (
            f"The same error has now appeared {count} times and the earlier nudge didn't break the loop. "
            "Strongly consider stopping the retries: step back and re-understand the problem, switch to a "
            "completely different approach, or report the situation and what has been tried to the user and "
            "let them decide. Don't retry in a similar way again."
        ) if en else (
            f"同一個錯誤已經出現 {count} 次，之前的提醒後仍在原地打轉。"
            "強烈建議停止重試：退回去重新理解問題、換一條完全不同的路，"
            "或把目前情況、已試過的做法回報給使用者讓他決定。不要再用類似方式重試。"
        )
    elif count >= THRESHOLD and level < 1:
        nudged[sig] = 1
        snippet = re.sub(r" @[0-9a-f]{8}$", "", sig.split("::", 1)[-1]).strip()[:80]
        snippet = snippet or ("no error output" if en else "沒有錯誤訊息")
        msg = (
            f"The same error has repeated {count} times ({snippet}). This usually means being stuck on one path. "
            "Change direction: step back and re-understand the problem, try a different approach, or report "
            "to the user, instead of retrying the same way."
        ) if en else (
            f"偵測到同一個錯誤重複出現 {count} 次（{snippet}）。"
            "這通常代表卡在同一條路上。建議換個方向：退一步重新理解問題、"
            "換一種做法，或把情況回報給使用者，而不是再用同樣方式重試。"
        )
    if msg and data is not None:
        try:  # 效果實驗：以「這個 session 的這種錯誤」為單位，兩段提醒同一組
            import ab
            if not ab.gate("loop", data, sig, level=nudged[sig], count=count):
                msg = None
        except Exception:
            pass
    if msg and sonnet_main:
        msg += opus_hint(nudged[sig], en, ctx)
    save(LOOP_PATH, st)
    return msg


def _int_env(name, default):
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def delegate_enabled():
    if os.environ.get("CHUTORA_DELEGATE", "").strip() == "0":
        return False
    try:
        from trim import cfg_file
        return cfg_file("delegate") != "off"
    except Exception:
        return True


def is_real_prompt(d):
    """使用者自己打的提示（不是工具結果、不是系統注入）。"""
    if d.get("type") != "user" or d.get("isSidechain") or d.get("isMeta"):
        return False
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return bool(c.strip())
    if isinstance(c, list):
        kinds = {x.get("type") for x in c if isinstance(x, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False


def is_write_call(name, inp):
    if name in EDIT_TOOLS:
        return True
    if name != "Bash":
        return False
    cmd = (inp or {}).get("command") if isinstance(inp, dict) else None
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    try:
        from core.shell import is_read_only_command
        return not is_read_only_command(cmd)
    except Exception:
        return True


def turn_stats(transcript_path):
    """讀主對話這一輪（最後一則使用者提示之後）的狀況：
    (模型, context token 數, 寫入類工具呼叫次數, 有沒有叫子 agent, 這則提示的鍵)。讀不到回傳 None。"""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            raw = f.read().split(b"\n")
    except (OSError, TypeError):
        return None
    if size > TAIL_BYTES:
        raw = raw[1:]   # 第一行可能被切斷
    rows = []
    for ln in raw:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if isinstance(d, dict) and not d.get("isSidechain"):
            rows.append(d)
    start, key = 0, "tail"
    for i in range(len(rows) - 1, -1, -1):
        if is_real_prompt(rows[i]):
            start, key = i + 1, str(rows[i].get("uuid") or rows[i].get("timestamp") or i)
            break
    model, ctx, writes, delegated, seen = "", 0, 0, False, set()
    for d in rows[start:]:
        if d.get("type") != "assistant":
            continue
        m = d.get("message") or {}
        mo = m.get("model")
        if isinstance(mo, str) and mo and not mo.startswith("<"):
            model = mo.lower()
        u = m.get("usage") or {}
        c = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        if c:
            ctx = c
        for x in m.get("content") or []:
            if not isinstance(x, dict) or x.get("type") != "tool_use" or x.get("id") in seen:
                continue
            seen.add(x.get("id"))
            if x.get("name") in AGENT_TOOLS:
                delegated = True
            elif is_write_call(x.get("name"), x.get("input")):
                writes += 1
    return model, ctx, writes, delegated, key


def delegate_message(ctx, writes, en):
    k = max(1, round(ctx / 10000))
    if en:
        return (f"[Chutora] This turn the main conversation (Opus, context ~{k * 10}k tokens) has now made "
                f"{writes} edits or write commands itself. If what remains is implementation whose direction is settled (several "
                "files, tests, running until they pass), write a short brief and hand it to the chutora:worker agent "
                "(Sonnet with a fresh, short context; each step costs about half). Keep judging and reviewing here. "
                "If only one or two small edits remain, just finish them: a hand-off would cost more. "
                f"(Shown once per prompt; turn off with {hub('delegate off')}.)")
    return (f"[Chutora] 這一輪主對話（Opus，context 約 {k} 萬）已經第 {writes} 次親手改檔或跑會寫入的指令。"
            "如果剩下的是方向已定的實作（改好幾個檔、補測試、跑到測試過），寫一份精簡交接交給 chutora:worker"
            "（Sonnet、從短 context 開始，每一步約便宜一半），主對話留著做判斷與驗收。"
            "只剩一兩個小改動就直接做完，交接反而比較貴。"
            f"（每則提示只提醒一次；關閉：{hub('delegate off')}）")


def check_delegate(data, tool_name):
    if tool_name not in EDIT_TOOLS and tool_name != "Bash":
        return None
    if data.get("agent_id") or not delegate_enabled():
        return None
    if not is_write_call(tool_name, data.get("tool_input")):
        return None
    st = turn_stats(data.get("transcript_path"))
    if not st:
        return None
    model, ctx, writes, delegated, key = st
    if "opus" not in model or delegated:
        return None
    if ctx < _int_env("CHUTORA_DELEGATE_CTX", 60000) or writes < _int_env("CHUTORA_DELEGATE_EDITS", 3):
        return None
    session_id = data.get("session_id") or data.get("sessionId") or "_none"
    state = load(DELEGATE_PATH)
    order = [s for s in state.get("_order", []) if s != session_id] + [session_id]
    if state.get(session_id) == key:
        return None
    state[session_id] = key
    for old in order[:-LG_SESS_CAP]:
        state.pop(old, None)
    state["_order"] = order[-LG_SESS_CAP:]
    save(DELEGATE_PATH, state)
    try:  # 效果實驗：以提示為單位，一半提醒、一半只記錄（ab.py）
        import ab
        if not ab.gate("delegate", data, key, tool=tool_name, ctx=ctx, count=writes, turn=key, model=model):
            return None
    except Exception:
        pass
    return delegate_message(ctx, writes, lang() == "en")


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        return
    tool_name = data.get("tool_name") or data.get("toolName") or ""
    session_id = data.get("session_id") or data.get("sessionId") or ""
    if not tool_name:
        return
    event = data.get("hook_event_name") or "PostToolUse"
    failure = None      # 失敗訊息；None＝這次沒有要算進 loop guard 的失敗

    if event == "PostToolUseFailure":
        if not data.get("is_interrupt"):    # 使用者中止的，不是卡住
            failure = response_text(data.get("error") or "")
    else:
        try:
            record_usage(tool_name, session_id)
        except Exception:
            pass
        resp = data.get("tool_response", data.get("toolResponse"))
        if flagged_failure(resp):
            failure = response_text(resp)

    msg = None
    if failure is not None:
        try:
            # 子 agent 的工具呼叫帶 agent_id：子 agent 卡住走 worker → worker-hard 升級鏈，不建議使用者換主對話模型
            sonnet_main, ctx = False, 0
            if not data.get("agent_id"):
                model, ctx = main_model_ctx(data.get("transcript_path"))
                sonnet_main = "sonnet" in model
            sig = signature(tool_name, failure, data.get("tool_input"))
            msg = check_loop(sig, session_id, sonnet_main, data, ctx)
        except Exception:
            msg = None

    nudge = None
    if event != "PostToolUseFailure":
        try:
            nudge = check_delegate(data, tool_name)
        except Exception:
            nudge = None
    if nudge:
        msg = (msg + "\n\n" + nudge) if msg else nudge

    if msg:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": event,
            "additionalContext": msg,
        }}, ensure_ascii=False))


if __name__ == "__main__":
    main()
