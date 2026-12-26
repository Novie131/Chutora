#!/usr/bin/env python3
"""PreCompact／SessionEnd hook：純腳本寫「自動交接快照」，不用模型、不輸出任何東西給模型、永遠 exit 0。

這裡只負責讀 Claude Code 的對話紀錄與決定寫到哪；筆記長什麼樣子、去重、截斷、遮罩在 core/handoff.py。
寫到哪：專案有 claude-memory/ → claude-memory/handoff-auto.md；否則 ~/.claude/chutora/handoff/<專案id>-<本機id>.md。
不動 handoff.md（那是模型／使用者寫的）。第一行是 `<!-- time: YYYY-MM-DD HH:MM -->`，SessionStart 靠它帶一行指標。
內容：時間、分支與最近 3 個 commit、最近 5 則使用者提示（各截 200 字）、使用者糾正過、試過但失敗、碰過的檔案、最新待辦。
沒有任何使用者提示（空對話）時不寫，免得蓋掉上一份有用的快照。

`snapshot.py --path`：只印目前專案既有快照的路徑（沒有就不印）。session-start.sh 在沒有 claude-memory/ 時用。
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import handoff  # noqa: E402
from core.lang import lang  # noqa: E402
from core.paths import conf_dir, ignore_generated, memory_dir, private_dir  # noqa: E402

EDIT_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def project_dir(data):
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


def snapshot_path(data, create=False):
    """快照要放的路徑。"""
    import projectid
    pd = project_dir(data)
    mem = memory_dir(pd)
    if mem:
        return os.path.join(mem, "handoff-auto.md")
    d = os.path.join(conf_dir(), "handoff")
    if create:
        private_dir(d)
    # 同一個遠端的不同 clone 有相同的專案 id，再加本機 id 才不會互相覆蓋
    return os.path.join(d, "%s-%s.md" % (projectid.project_id(pd), projectid.local_id(pd)))


def _result_text(c):
    """tool_result 的 content 可能是字串或 text 區塊 list，取出純文字。"""
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(str(b.get("text", "")) for b in c if isinstance(b, dict))
    return ""


def read_transcript(tp, root=""):
    """讀 Claude Code 的對話紀錄（JSONL），回傳 handoff.Facts。子 agent 的內容不算。"""
    import observe, usage
    facts = handoff.Facts()
    pending = {}  # tool_use id -> 工具摘要
    with open(tp, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            if usage.is_real_prompt(d):
                t = usage.prompt_text(d).strip()
                if t and not t.startswith("<"):  # <command-name>／<local-command-…> 這類系統包裝不算
                    facts.prompt(t)
                continue
            m = d.get("message")
            if d.get("isSidechain") or not isinstance(m, dict) or not isinstance(m.get("content"), list):
                continue
            for b in m["content"]:
                if not isinstance(b, dict):
                    continue
                if d.get("type") == "user" and b.get("type") == "tool_result" and b.get("is_error"):
                    what, output = pending.get(b.get("tool_use_id")), _result_text(b.get("content"))
                    if what and "has not been read yet" not in output:  # 例行錯誤，不算
                        facts.failed(what, output)
                elif d.get("type") == "assistant" and b.get("type") == "tool_use":
                    name, inp = b.get("name"), b.get("input") if isinstance(b.get("input"), dict) else {}
                    if b.get("id"):
                        s = observe.tool_summary(name, inp, root)
                        pending[b["id"]] = (name or "") + (": " + s if s else "")
                    if name in EDIT_TOOLS:
                        p = inp.get("file_path") or inp.get("notebook_path")
                        if isinstance(p, str) and p:
                            facts.touched(p)
                    elif name == "TodoWrite" and isinstance(inp.get("todos"), list):
                        facts.todos = [t for t in inp["todos"] if isinstance(t, dict)]
    return facts


def write(data, now=None):
    """寫出快照並回傳路徑；沒有使用者提示就不寫，回傳 None。"""
    tp = data.get("transcript_path")
    if not tp or not os.path.isfile(tp):
        return None
    root = project_dir(data)
    facts = read_transcript(tp, root)
    if not facts.prompts:
        return None
    p = snapshot_path(data, create=True)
    mem = memory_dir(root)
    if mem:
        ignore_generated(mem)
    handoff.write(p, handoff.render(facts, root, lang(), now))
    return p


def main():
    try:
        if "--path" in sys.argv[1:]:
            p = snapshot_path({})
            if os.path.isfile(p) and not os.path.islink(p):
                print(p)
            return
        data = json.load(sys.stdin)
        if isinstance(data, dict):
            write(data)
    except BaseException:  # 任何錯誤都安靜結束（含 SystemExit 以外的所有例外）
        pass


if __name__ == "__main__":
    main()
    sys.exit(0)
