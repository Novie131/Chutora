#!/usr/bin/env python3
"""讀 TokenEconomizer 評測（te_harness）的結果目錄，逐題列出成本、解題與 Chutora 有沒有真的載入。只讀，標準函式庫。

為什麼要另外檢查：外掛沒載入、或 hook 的 Python 跑不動時，Chutora 那組其實是原生 Claude Code，
但結果照樣會寫成 chutora。這支腳本從每題的 transcript.jsonl（claude -p 的 stream-json）判斷：
  loaded   init 事件的 plugins 有 chutora，或 agents 有 chutora:worker
  hooks    有幾則 hook 事件提到 chutora（SessionStart 帶入分工慣例等）
  workers  叫了幾次 chutora 的子 agent
成本：result 事件的 total_cost_usd（Claude Code 自己算，含子 agent），以及 modelUsage 依模型拆分。

用法：python3 check_rows.py <TOKENECONOMIZER_RESULTS 或其子目錄> [--json]
"""
import glob
import json
import os
import sys


def read_jsonl(path):
    out = []
    try:
        with open(path, errors="ignore") as f:
            for ln in f:
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    out.append(d)
    except OSError:
        pass
    return out


def inspect(run_dir):
    row = {}
    try:
        with open(os.path.join(run_dir, "row.json")) as f:
            row = json.load(f)
    except (OSError, ValueError):
        pass
    ev = read_jsonl(os.path.join(run_dir, "transcript.jsonl"))
    init = next((e for e in ev if e.get("type") == "system" and e.get("subtype") == "init"), {})
    plugins = [p.get("name") if isinstance(p, dict) else p for p in init.get("plugins") or []]
    agents = init.get("agents") or []
    hooks = sum(1 for e in ev if e.get("type") == "system" and "hook" in str(e.get("subtype", ""))
                and "chutora" in json.dumps(e, ensure_ascii=False).lower())
    workers = 0
    for e in ev:
        if e.get("type") != "assistant":
            continue
        for c in (e.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in ("Agent", "Task") \
                    and "chutora" in str((c.get("input") or {}).get("subagent_type")):
                workers += 1
    results = [e for e in ev if e.get("type") == "result"]
    cost = sum(float(e.get("total_cost_usd") or 0) for e in results)
    by_model = {}
    for e in results:
        for m, u in (e.get("modelUsage") or {}).items():
            by_model[m] = by_model.get(m, 0.0) + float((u or {}).get("costUSD") or 0)
    return {
        "dir": run_dir, "arm": row.get("arm"), "task": row.get("instance_id") or row.get("task_id"),
        "resolved": row.get("resolved"), "cost_vendor": cost or row.get("cost_usd_vendor"),
        "by_model": by_model, "turns": row.get("num_turns"),
        "loaded": "chutora" in plugins or any("chutora:" in str(a) for a in agents),
        "hooks": hooks, "workers": workers,
        "scaffold_notes": {k: v for k, v in row.items() if str(k).startswith(("chutora", "arm_setup", "scaffold"))},
        "init_keys": sorted(init)[:20],
    }


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    root = argv[0]
    dirs = sorted({os.path.dirname(p) for p in glob.glob(os.path.join(root, "**", "transcript.jsonl"), recursive=True)}
                  | {os.path.dirname(p) for p in glob.glob(os.path.join(root, "**", "row.json"), recursive=True)})
    rows = [inspect(d) for d in dirs]
    if "--json" in argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    if not rows:
        print("找不到任何 row.json／transcript.jsonl。")
        return 1
    for r in rows:
        models = "、".join(f"{m.split('-')[1] if '-' in m else m} ${c:.2f}" for m, c in r["by_model"].items())
        line = (f"{r['arm'] or '?'}  {r['task'] or os.path.basename(r['dir'])}  解題={r['resolved']}  "
                f"成本=${(r['cost_vendor'] or 0):.2f}（{models or '—'}）  回合={r['turns']}")
        if r["arm"] == "chutora" or r["loaded"]:
            line += f"\n    Chutora 載入={r['loaded']}  hook 事件={r['hooks']}  叫子 agent={r['workers']}  安裝紀錄={r['scaffold_notes']}"
            if not r["loaded"]:
                line += f"\n    ⚠ 沒看到 Chutora 載入：這題不能算 Chutora 的結果。init 事件的欄位：{r['init_keys']}"
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
