#!/usr/bin/env python3
"""Spec 剛定案或 PR 剛合併就提醒主對話清空自己（PostToolUse hook）。

Spec：比對 claude-memory/briefs/*.md 哪些算定案和上次記下的有沒有不同，不看是哪個工具
改的（AI 常用 Bash 改檔）。PR：看 Bash 指令有沒有執行 gh pr merge，且輸出有 MERGED。
只提醒 context 到 MIN_CONTEXT 以上的 Opus 主對話；任何錯誤都安靜結束、exit 0。
規格：claude-memory/briefs/2026-12-27-auto-clear.md、2026-12-28-auto-clear-triggers.md
"""
import json
import os
import re
import sys
import tempfile

FINAL = re.compile(r"^狀態：\**定案", re.M)
SPEC_TITLE = re.compile(r"\s*#[ \t]+spec(?![A-Za-z0-9_])", re.I)  # 只比對第一個非空行
STATUS = re.compile(r"^狀態：.*", re.M)
RULE = 2  # 定案的認法一改就加一，舊紀錄作廢重記，免得一次跳出一堆提醒
# 引號、跳脫字元、註解裡的文字不是指令
NOT_COMMAND = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|(?<![^\s;&|()])#[^\n]*""", re.S)
MERGE_COMMAND = re.compile(
    r"(?:^|[;&|({]|(?<![^\s;&|(){}])(?:then|do|else)(?=\s))"
    r"[ \t]*gh[ \t]+pr[ \t]+merge(?![\w-])", re.M)
MERGED = re.compile(r"(?<![A-Za-z0-9_])MERGED(?![A-Za-z0-9_])")
STATE_NAME = ".spec-clear-state.json"
TAIL_BYTES = 256 << 10
MIN_CONTEXT = 130000  # 比這短就清空，省不到一次自動壓縮，反而多花
USAGE_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def is_final(text):
    if FINAL.search(text):
        return True
    if not SPEC_TITLE.match(text):
        return False
    status = STATUS.search(text)
    if not status:
        return True
    line = status.group()
    at = line.find("定案")  # 行首是「狀態：」，找到時 at 一定大於 0
    return at > 0 and line[at - 1] not in "未待沒"


def final_specs(briefs, known):
    """目前定案的檔名。暫時讀不到的檔案沿用上次的紀錄，免得下次被當成新定案。"""
    final = set()
    for name in os.listdir(briefs):
        if name.startswith(".") or not name.endswith(".md"):
            continue
        try:
            with open(os.path.join(briefs, name), encoding="utf-8-sig", errors="replace") as f:
                if is_final(f.read()):
                    final.add(name)
        except OSError:
            if name in known:
                final.add(name)
    return final


def load_known(path):
    """上次記下的定案檔名；沒有狀態檔、規則版本不同或內容壞掉回傳 None。"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data["rule"] != RULE:
            return None
        names = data["final"]
        if isinstance(names, list) and all(isinstance(n, str) for n in names):
            return set(names)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def save_known(path, names):
    """先寫暫存檔再換名，同資料夾的別的對話不會讀到寫一半的狀態。"""
    fd, tmp = tempfile.mkstemp(prefix=STATE_NAME, dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"rule": RULE, "final": sorted(names)}, f)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def last_call(path):
    """transcript 最後一次主對話呼叫的 (模型名稱小寫, context token 數)；讀不到的是 "" 或 0。"""
    if not isinstance(path, str):
        return "", 0
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            lines = f.read().split(b"\n")
    except (OSError, ValueError):
        return "", 0
    for line in reversed(lines):
        try:
            entry = json.loads(line.decode("utf-8", "replace"))
            if entry.get("type") != "assistant" or entry.get("isSidechain"):
                continue
            message = entry["message"]
            model = message["model"]
        except (ValueError, AttributeError, KeyError, TypeError):
            continue
        if not isinstance(model, str) or not model or model.startswith("<"):
            continue
        try:
            context = sum(int(message["usage"].get(key) or 0) for key in USAGE_KEYS)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            context = 0
        return model.lower(), context
    return "", 0


def newly_final(project):
    """這次新定案的檔名；順便更新狀態檔。"""
    briefs = os.path.join(project, "claude-memory", "briefs")
    if not os.path.isdir(briefs):
        return set()
    state = os.path.join(project, "claude-memory", STATE_NAME)
    known = load_known(state)
    final = final_specs(briefs, known or set())
    if final == known:
        return set()
    save_known(state, final)  # 先存再提醒：存不了就不提醒，否則每次呼叫都會重複
    return set() if known is None else final - known  # 第一次執行只記錄


def pr_merged(data):
    """這次 Bash 呼叫是否合併了 PR。合併失敗 hook 也會收到，所以指令和輸出都要看。"""
    if data.get("tool_name") != "Bash":
        return False
    try:
        command = data["tool_input"]["command"]
        stdout = data["tool_response"]["stdout"]
    except (KeyError, TypeError):
        return False
    if not isinstance(command, str) or not isinstance(stdout, str) or not MERGED.search(stdout):
        return False
    code = NOT_COMMAND.sub(lambda m: " " if m.group() == "\\\n" else "_", command)
    return bool(MERGE_COMMAND.search(code))


def reminder(project, names, merged):
    reasons = []
    step = "把 claude-memory/handoff.md 改寫成現況"
    if names:
        briefs = os.path.join(project, "claude-memory", "briefs")
        paths = "、".join(os.path.join(briefs, n) for n in sorted(names))
        reasons.append("Spec 剛定案：" + paths)
        step += "，並寫上這份 Spec 的路徑"
    note = ""
    if merged:
        reasons.append("PR 剛合併")
        note = "這次其實沒有真的合併，就忽略這則提醒。\n"
    return (
        "spec_clear 清空提醒：{}\n"
        "{}"
        "1. {}。\n"
        "2. 把這一輪的結論講完。\n"
        '3. 最後呼叫 mcp__ccd_session_mgmt__clear_session（session_id 填 "self"）。\n'
        "還有背景指令或子 agent 在跑，或有問題在等使用者回答時，先不要清空，並說明原因。"
    ).format("；".join(reasons), note, step)


def run():
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    if data.get("agent_id"):  # 子 agent：不提醒，也不動狀態
        return
    project = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd")
    if not project:
        return
    try:
        new = newly_final(project)
    except Exception:  # Spec 這邊出錯不能擋掉 PR 合併的提醒
        new = set()
    merged = pr_merged(data)
    if not new and not merged:
        return
    model, context = last_call(data.get("transcript_path"))
    given = data.get("model")
    if isinstance(given, str) and given:  # 輸入的 model 優先；長度一律看 transcript
        model = given.lower()
    if "opus" in model and context >= MIN_CONTEXT:
        # json.dumps 預設只輸出 ASCII，終端機語系不是 UTF-8 也印得出來
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": reminder(project, new, merged)}}))


if __name__ == "__main__":
    try:
        run()
    except Exception:
        pass
    sys.exit(0)
