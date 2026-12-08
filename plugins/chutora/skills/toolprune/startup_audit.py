#!/usr/bin/env python3
"""開場盤點：每個新對話開場就送進 context 的各個來源各佔多少 token、最後一次被用到是什麼時候。

資料來源（只讀，不改任何設定）：
- 開場注入的原文：取一份主對話紀錄（預設是目前專案最近一份有 skill 清單的），讀它的 attachment：
  skill_listing（skill 清單）、mcp_instructions_delta（MCP 說明）、deferred_tools_delta（延後載入工具的名稱清單）、
  agent_listing_delta（agent 清單）、instructions（CLAUDE.md 等）、SessionStart 的 hook_success（hook 注入文字）。
  這是 Claude Code 未公開的紀錄格式，欄位不見了就略過該類，不丟例外。
- 使用紀錄：掃 ~/.claude/projects 底下所有對話（含子 agent），找 Skill／Agent／mcp__* 工具呼叫與 /指令。
- 第一次呼叫的實際 input（usage 加總）當總量參考：系統提示＋內建工具改不了，所以「可控」只算上面這幾類。

token 用估算：ASCII 字元 ÷4＋非 ASCII 字元 ×1（與 hooks/usage.py 的 est_tokens 同一個公式）。
用法：python3 startup_audit.py [--transcript PATH] [--project DIR] [--days 30] [--json]
"""
import argparse
import glob
import json
import os
import re
import sys
import time
from datetime import datetime

ROOT = os.path.expanduser("~/.claude/projects")
CMD = re.compile(r"<command-name>/?([^<\s]+)</command-name>")


def est_tokens(text):
    a = sum(1 for c in text if ord(c) < 128)
    return int(a / 4 + (len(text) - a))


def ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def project_dir_name(path):
    return re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(path))


def pick_transcript(project, root):
    d = os.path.join(root, project_dir_name(project))
    files = sorted(glob.glob(os.path.join(d, "*.jsonl")), key=os.path.getmtime, reverse=True)
    for f in files:
        try:
            with open(f, "rb") as fh:
                head = fh.read(4 << 20)
        except OSError:
            continue
        if b'"skill_listing"' in head:
            return f
    return None


def _lines(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for ln in f:
                yield ln
    except OSError:
        return


def startup_items(path):
    """回傳 (items, first_call)。items: [{"kind","name","tokens","key"}]；key 用來對使用紀錄。"""
    skills, mcp, deferred, agents, files, hooks = {}, {}, {}, {}, {}, {}
    builtin_agents = set()
    first_call = None
    for ln in _lines(path):
        if '"attachment"' not in ln and '"usage"' not in ln:
            continue
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if first_call is None and d.get("type") == "assistant" and not d.get("isSidechain"):
            u = (d.get("message") or {}).get("usage")
            if isinstance(u, dict):
                first_call = sum(int(u.get(k) or 0) for k in
                                 ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        a = d.get("attachment")
        if not isinstance(a, dict):
            continue
        t = a.get("type")
        try:
            if t == "skill_listing":
                cur = None
                for line in str(a.get("content") or "").splitlines():
                    m = re.match(r"- (\S+?): ", line) or re.match(r"- (\S+?):$", line)
                    if m:
                        cur = m.group(1)
                        skills[cur] = line
                    elif cur:
                        skills[cur] += "\n" + line
            elif t == "mcp_instructions_delta":
                for n, b in zip(a.get("addedNames") or [], a.get("addedBlocks") or []):
                    mcp[n] = b
                for n in a.get("removedNames") or []:
                    mcp.pop(n, None)
            elif t == "deferred_tools_delta":
                for n in a.get("addedLines") or a.get("addedNames") or []:
                    deferred[n] = n
                for n in a.get("removedNames") or []:
                    deferred.pop(n, None)
            elif t == "agent_listing_delta":
                for n, line in zip(a.get("addedTypes") or [], a.get("addedLines") or []):
                    agents[n] = line
                for n in a.get("removedTypes") or []:
                    agents.pop(n, None)
                builtin_agents.update(a.get("builtInTypes") or [])
            elif t == "instructions":
                for f in a.get("files") or []:
                    if isinstance(f, dict) and f.get("path"):
                        files[f["path"]] = str(f.get("content") or "")
            elif t == "hook_success" and a.get("hookEvent") == "SessionStart":
                text = str(a.get("content") or a.get("stdout") or "")
                if text.strip():
                    first = next((x.strip("# ").strip() for x in text.splitlines() if x.strip()), "hook")
                    label = "SessionStart：" + first[:40]
                    hooks[label] = hooks.get(label, "") + text
        except (TypeError, AttributeError):
            continue

    items = []
    for n, text in skills.items():
        items.append({"kind": "skill", "name": n, "tokens": est_tokens(text), "key": ("skill", n)})
    by_server = {}
    for n in deferred:
        m = re.match(r"mcp__(.+?)__", n)
        by_server.setdefault(m.group(1) if m else "", []).append(n)
    for n, block in mcp.items():
        names = by_server.pop(n, [])
        label = n
        if re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", n):  # 連接器名稱是 UUID 時附上說明開頭
            body = block.split("\n", 1)[1] if "\n" in block else block
            label = f"{n[:8]}…（{body.strip().split(':')[0][:30]}）"
        items.append({"kind": "mcp", "name": label, "tokens": est_tokens(block) + est_tokens("\n".join(names)),
                      "key": ("mcp", n), "tools": len(names)})
    for server, names in by_server.items():
        if server:
            items.append({"kind": "mcp", "name": server, "tokens": est_tokens("\n".join(names)),
                          "key": ("mcp", server), "tools": len(names)})
        else:
            items.append({"kind": "builtin", "name": "內建延後工具名稱", "tokens": est_tokens("\n".join(names)),
                          "key": None, "tools": len(names)})
    for n, line in agents.items():
        items.append({"kind": "agent", "name": n, "tokens": est_tokens(line), "key": ("agent", n),
                      "builtin": n in builtin_agents})
    for p, text in files.items():
        items.append({"kind": "file", "name": p.replace(os.path.expanduser("~"), "~"), "tokens": est_tokens(text),
                      "key": None})
    for label, text in hooks.items():
        items.append({"kind": "hook", "name": label, "tokens": est_tokens(text), "key": None})
    return items, first_call


def usage_index(root, days, now=None):
    """{(kind, name): {"last": epoch, "count": 近 days 天次數, "sessions": 近 days 天對話數}}"""
    now = time.time() if now is None else now
    since = now - days * 86400
    idx = {}

    def hit(key, t, sid):
        e = idx.setdefault(key, {"last": 0, "count": 0, "_s": set()})
        e["last"] = max(e["last"], t)
        if t >= since:
            e["count"] += 1
            e["_s"].add(sid)

    for f in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) < since - 365 * 86400:
                continue
        except OSError:
            continue
        sid = os.path.basename(os.path.dirname(os.path.dirname(f))) if "/subagents/" in f else os.path.basename(f)
        for ln in _lines(f):
            if '"tool_use"' not in ln and "command-name" not in ln:
                continue
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            t = ts(d.get("timestamp"))
            content = (d.get("message") or {}).get("content")
            if t is None:
                continue
            if isinstance(content, str):
                for m in CMD.finditer(content):
                    hit(("skill", m.group(1)), t, sid)
                continue
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    for m in CMD.finditer(str(b.get("text") or "")):
                        hit(("skill", m.group(1)), t, sid)
                if b.get("type") != "tool_use":
                    continue
                name, inp = str(b.get("name") or ""), b.get("input") or {}
                if name == "Skill" and isinstance(inp, dict) and inp.get("skill"):
                    hit(("skill", str(inp["skill"]).lstrip("/")), t, sid)
                elif name in ("Agent", "Task") and isinstance(inp, dict):
                    hit(("agent", str(inp.get("subagent_type") or "general-purpose")), t, sid)
                else:
                    m = re.match(r"mcp__(.+?)__", name)
                    if m:
                        hit(("mcp", m.group(1)), t, sid)
    for e in idx.values():
        e["sessions"] = len(e.pop("_s"))
    return idx


def configured_mcp(project):
    """使用者設定檔裡的 MCP server 名稱（~/.claude.json 全域與該專案、專案 .mcp.json）。"""
    names = set()
    try:
        with open(os.path.expanduser("~/.claude.json"), encoding="utf-8") as f:
            d = json.load(f)
        names.update((d.get("mcpServers") or {}).keys())
        names.update((((d.get("projects") or {}).get(os.path.abspath(project)) or {}).get("mcpServers") or {}).keys())
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(os.path.join(project, ".mcp.json"), encoding="utf-8") as f:
            names.update((json.load(f).get("mcpServers") or {}).keys())
    except (OSError, ValueError, AttributeError):
        pass
    return names


def user_skill_dirs(project):
    return [os.path.expanduser("~/.claude/skills"), os.path.join(project, ".claude", "skills")]


def classify(it, project, mcp_conf):
    """source：plugin:<名>／user（自己的 skill／agent）／config（設定檔 MCP）／connector（App 或 claude.ai 提供）／
    app（桌面 App 內建，關不掉）／builtin（Claude Code 內建）／file／hook。"""
    k, n = it["kind"], it["name"]
    if k in ("file", "hook"):
        return k
    if k == "builtin":
        return "builtin"
    if k in ("skill", "agent") and ":" in n:
        return "plugin:" + n.split(":", 1)[0]
    if k == "skill":
        for d in user_skill_dirs(project):
            if os.path.isfile(os.path.join(d, n, "SKILL.md")):
                return "user"
        return "builtin"
    if k == "agent":
        return "builtin" if it.get("builtin") else "user"
    if k == "mcp":
        if n in mcp_conf:
            return "config"
        return "app" if n.startswith(("ccd_", "Claude_")) else "connector"
    return "builtin"


def audit(transcript, root, days, now=None, project=None):
    project = project or os.getcwd()
    items, first_call = startup_items(transcript)
    idx = usage_index(root, days, now)
    for it in items:
        u = idx.get(it["key"]) if it["key"] else None
        it["last"] = u["last"] if u else None
        it["count"] = u["count"] if u else 0
        it["sessions"] = u["sessions"] if u else 0
        # 沒在用：能對到使用紀錄的類別（skill／mcp／agent），近 days 天一次都沒用到
        it["unused"] = bool(it["key"]) and it["count"] == 0
    mcp_conf = configured_mcp(project)
    for it in items:
        it["source"] = classify(it, project, mcp_conf)
    # 外掛只能整個停用：把同一個外掛的 skill／agent 併成一列
    plugins = {}
    for it in items:
        if it["source"].startswith("plugin:"):
            p = plugins.setdefault(it["source"][7:], {"kind": "plugin", "name": it["source"][7:], "tokens": 0,
                                                       "last": None, "count": 0, "sessions": 0, "parts": 0,
                                                       "key": ("plugin",), "source": it["source"]})
            p["tokens"] += it["tokens"]
            p["count"] += it["count"]
            p["sessions"] += it["sessions"]
            p["parts"] += 1
            if it["last"] and (not p["last"] or it["last"] > p["last"]):
                p["last"] = it["last"]
    for p in plugins.values():
        p["unused"] = p["count"] == 0
    items = [i for i in items if not i["source"].startswith("plugin:")] + list(plugins.values())
    items.sort(key=lambda x: -x["tokens"])
    return {"transcript": transcript, "first_call": first_call, "days": days, "items": items,
            "total": sum(i["tokens"] for i in items),
            "unused_total": sum(i["tokens"] for i in items if i["unused"] and i["source"] not in FIXED),
            "fixed_total": sum(i["tokens"] for i in items if i["source"] in FIXED)}


FIXED = ("builtin", "app")  # 使用者關不掉的


def fmt_last(t, now):
    if not t:
        return "沒用過"
    d = int((now - t) // 86400)
    return "今天" if d == 0 else f"{d} 天前"


SOURCE = {"user": "自己的", "config": "設定檔", "connector": "App／連接器", "file": "檔案", "hook": "hook"}


def report(r, now=None, top=40):
    now = time.time() if now is None else now
    out = [f"開場盤點（對話紀錄：{os.path.basename(r['transcript'])}；使用期間：近 {r['days']} 天）"]
    if r["first_call"]:
        out.append(f"第一次呼叫實際 input：{r['first_call']:,} tokens（含改不了的系統提示與內建工具）")
    out.append(f"可盤點的注入合計 ≈{r['total']:,}：可處理 ≈{r['total'] - r['fixed_total']:,}"
               f"（其中近 {r['days']} 天沒用到 ≈{r['unused_total']:,}），內建關不掉 ≈{r['fixed_total']:,}")
    out.append("")
    out.append(f"{'≈tokens':>8}  {'近期次數':>6}  {'最後使用':<8}  {'來源':<10}名稱")
    act = [i for i in r["items"] if i["source"] not in FIXED]
    for it in act[:top]:
        src = "外掛" if it["kind"] == "plugin" else SOURCE.get(it["source"], it["source"])
        kind = {"skill": "skill ", "mcp": "MCP ", "agent": "agent ", "plugin": ""}.get(it["kind"], "")
        extra = f"（{it['tools']} 個工具名）" if it.get("tools") else f"（{it['parts']} 項）" if it.get("parts") else ""
        last = fmt_last(it["last"], now) if it["key"] else "-"
        cnt = str(it["count"]) if it["key"] else "-"
        mark = " ← 沒在用" if it["unused"] else ""
        out.append(f"{it['tokens']:>8,}  {cnt:>6}  {last:<8}  {src:<10}{kind}{it['name']}{extra}{mark}")
    if len(act) > top:
        rest = act[top:]
        out.append(f"……另有 {len(rest)} 項，合計 ≈{sum(i['tokens'] for i in rest):,}（--top 調整）")
    fixed = [i for i in r["items"] if i["source"] in FIXED]
    if fixed:
        out.append("")
        out.append(f"內建、關不掉（Claude Code 內建 skill／agent、桌面 App 的 ccd_* 等）：{len(fixed)} 項 ≈{r['fixed_total']:,}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--transcript")
    ap.add_argument("--project", default=os.getcwd())
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    tp = a.transcript or pick_transcript(a.project, a.root)
    if not tp or not os.path.isfile(tp):
        print("找不到含開場注入紀錄的對話（這個專案還沒有 Claude Code 對話紀錄，或紀錄格式改了）。")
        return 1
    r = audit(tp, a.root, a.days, project=a.project)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2, default=list))
    else:
        print(report(r, top=a.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
