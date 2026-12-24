#!/usr/bin/env python3
"""效果實驗報告（/chutora ab report）：比較每個機制 on（照常動作）與 off（對照組）兩組。唯讀，標準函式庫。

資料：ab.py 寫在 ~/.claude/chutora/projects/*/observations.jsonl（含 archive/）的 signal=ab 紀錄；
      0.16.0-beta.15 的 delegate_nudge（nudge／control）也一併讀。
對每個實驗單位，回到該 session 的對話紀錄，從「機制動作（或本來會動作）」那一刻往後量：
  turn      觸發後到這一輪結束（下一則使用者提示）的成本，含這段時間的子 agent（API 等值美元）
  session   觸發後到這個對話結束的成本（context 提醒用）
  近端指標  delegate：有沒有叫 worker；ask：有沒有用 AskUserQuestion；loop：之後同一輪還失敗幾次；
            trim／mcp-trim／dedup：同一輪有沒有回頭補看（讀原文檔或重跑同一個呼叫）；remind：之後還有幾則提示
  corr      下一則提示被判成糾正（關鍵字規則，樣本外召回約 31%，只當參考）
瘦身、去重另外估「直接省下」：省下的字元÷4 當 token，乘上之後還會被重讀幾次（每次呼叫讀快取 0.1 倍價）。

判斷（每週看一次也不會假陽性太多：成本用 99% 區間）：
  - 兩組都不到 10 筆：資料不足。
  - 近端指標提早判斷（每組 ≥ 25）：提醒類（delegate、ask）採納率差距的 95% 上限 < 10 個百分點 → 幾乎沒人照做，建議關掉；
    瘦身類回頭補看率差距的 95% 下限 > 5 個百分點 → 砍太多，建議調整。
  - 成本：差（on−off）的 99% 區間整段 < 0 → 省；整段 > 0 → 更貴；否則看樣本是否已達「看出省 30% 所需」。
用法：abreport.py [--since YYYY-MM-DD] [--home DIR] [--json]
"""
import argparse
import glob
import json
import os
import random
import statistics
import sys

PRICE = {"opus": 5.0, "sonnet": 3.0, "haiku": 1.0}   # 每百萬 input token；output 5 倍
FEATURES = {   # 機制 → (成本指標, 近端指標, 近端指標說明, 近端指標越大越好？)
    "delegate": ("turn", "worker", ("叫 worker", "called worker"), True),
    "ask": ("turn", "asked", ("有反問", "asked"), True),
    "remind": ("session", "prompts_after", ("之後提示數", "prompts after"), None),
    "loop": ("turn", "fails_after", ("之後失敗數", "failures after"), False),
    "trim": ("turn", "refetch", ("回頭補看", "re-fetched"), False),
    "mcp-trim": ("turn", "refetch", ("回頭補看", "re-fetched"), False),
    "dedup": ("turn", "refetch", ("回頭補看", "re-fetched"), False),
}
MIN_N, EARLY_N = 10, 25


def en():
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from core.lang import lang
        return lang() == "en"
    except Exception:
        return False


def T(zh, eng):
    return eng if en() else zh


# ---------- 成本與紀錄 ----------

def price(model):
    m = (model or "").lower()
    return next((v for k, v in PRICE.items() if k in m), None)


def call_cost(model, u):
    p = price(model)
    if p is None or not isinstance(u, dict):
        return 0.0
    cc = u.get("cache_creation") or {}
    w5, w1 = int(cc.get("ephemeral_5m_input_tokens") or 0), int(cc.get("ephemeral_1h_input_tokens") or 0)
    if w5 + w1 == 0:
        w1 = int(u.get("cache_creation_input_tokens") or 0)
    tok = (int(u.get("input_tokens") or 0) + 1.25 * w5 + 2 * w1
           + 0.1 * int(u.get("cache_read_input_tokens") or 0) + 5 * int(u.get("output_tokens") or 0))
    return tok * p / 1e6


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


def is_real_prompt(d):
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return bool(c.strip())
    if isinstance(c, list):
        kinds = {x.get("type") for x in c if isinstance(x, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False


def load(home, since):
    """回傳 (實驗單位清單, 每個 session 的觀察紀錄)。同一單位只取第一筆。"""
    base = os.path.join(home, ".claude", "chutora", "projects")
    files = glob.glob(os.path.join(base, "*", "observations.jsonl")) + glob.glob(os.path.join(base, "*", "archive", "*"))
    units, obs = {}, {}
    for f in files:
        for r in read_jsonl(f):
            s = r.get("session")
            if not s:
                continue
            obs.setdefault(s, []).append(r)
            if (r.get("ts") or "") < since:
                continue
            if r.get("signal") == "delegate_nudge" and r.get("arm") in ("nudge", "control"):
                r = dict(r, signal="ab", feature="delegate", arm="on" if r["arm"] == "nudge" else "off",
                         unit=r.get("turn") or r.get("ts"))
            if r.get("signal") != "ab" or r.get("feature") not in FEATURES or r.get("arm") not in ("on", "off"):
                continue
            k = (r["feature"], s, str(r.get("unit")))
            if k not in units or (r.get("ts") or "") < (units[k].get("ts") or ""):
                units[k] = r
    for v in obs.values():
        v.sort(key=lambda r: r.get("ts") or "")
    return sorted(units.values(), key=lambda r: r.get("ts") or ""), obs


class Session:
    """一個 session 的主對話與子 agent 紀錄（快取起來，同一個 session 只讀一次）。"""
    _cache = {}

    @classmethod
    def get(cls, home, sid):
        if sid not in cls._cache:
            hits = glob.glob(os.path.join(home, ".claude", "projects", "*", f"{sid}.jsonl"))
            if not hits:
                cls._cache[sid] = None
            else:
                main = read_jsonl(hits[0])
                subs = {f: read_jsonl(f) for f in glob.glob(os.path.join(os.path.dirname(hits[0]), sid, "subagents", "*.jsonl"))}
                cls._cache[sid] = cls(main, subs)
        return cls._cache[sid]

    def __init__(self, main, subs):
        self.main = [d for d in main if not d.get("isSidechain")]
        self.subs = subs

    def locate(self, rec):
        """觸發點：(那條紀錄, 索引)。有 tool_use_id 就找含它的 assistant 列（主對話或子 agent），否則用時間找提示。"""
        tid = rec.get("tool_use_id")
        if tid:
            for rows in [self.main] + list(self.subs.values()):
                for i, d in enumerate(rows):
                    if d.get("type") == "assistant" and any(
                            isinstance(x, dict) and x.get("id") == tid
                            for x in (d.get("message") or {}).get("content") or []):
                        return rows, i
        ts = (rec.get("ts") or "")[:19]
        for i, d in enumerate(self.main):
            if is_real_prompt(d) and (d.get("timestamp") or "")[:19] >= ts:
                return self.main, i
        for i in range(len(self.main) - 1, -1, -1):   # hook 比提示列早寫：退回找最後一則不晚於它的
            if is_real_prompt(self.main[i]):
                return self.main, i
        return None, None

    def sub_cost(self, t0, t1):
        total = 0.0
        for rows in self.subs.values():
            seen = {}
            for d in rows:
                ts = d.get("timestamp") or ""
                m = d.get("message") or {}
                if d.get("type") == "assistant" and t0 < ts <= t1 and m.get("id"):
                    seen[m["id"]] = (m.get("model"), m.get("usage"))
            total += sum(call_cost(mo, u) for mo, u in seen.values())
        return total


def calls(rows):
    """依 message id 去重的 assistant 呼叫：[(索引, model, usage, content)]，取每個 id 最後一列的 usage。"""
    out, pos = [], {}
    for i, d in enumerate(rows):
        if d.get("type") != "assistant":
            continue
        m = d.get("message") or {}
        mid = m.get("id") or f"_{i}"
        if mid in pos:
            j = pos[mid]
            out[j] = (out[j][0], m.get("model") or out[j][1], m.get("usage") or out[j][2], out[j][3] + list(m.get("content") or []))
        else:
            pos[mid] = len(out)
            out.append((i, m.get("model"), m.get("usage"), list(m.get("content") or [])))
    return out


def tool_uses(content):
    return [x for x in content if isinstance(x, dict) and x.get("type") == "tool_use"]


def measure(home, rec, obs):
    s = Session.get(home, rec["session"])
    if not s:
        return None
    rows, idx = s.locate(rec)
    if rows is None:
        return None
    is_main = rows is s.main
    trig = rows[idx]
    trig_id = (trig.get("message") or {}).get("id")
    t0 = trig.get("timestamp") or rec.get("ts") or ""
    start = idx + 1
    end = next((i for i in range(start, len(rows)) if is_real_prompt(rows[i])), len(rows))
    t1 = rows[end].get("timestamp") if end < len(rows) else "9999"
    all_calls = [c for c in calls(rows) if c[0] >= idx]
    turn_calls = [c for c in all_calls if c[0] < end and (rows[c[0]].get("message") or {}).get("id") != trig_id]
    turn = sum(call_cost(mo, u) for _, mo, u, _ in turn_calls) + (s.sub_cost(t0, t1) if is_main else 0.0)
    m = {"feature": rec["feature"], "arm": rec["arm"], "turn": turn}
    later = [tu for _, _, _, c in turn_calls for tu in tool_uses(c)]
    f = rec["feature"]
    if f == "remind":
        sess_calls = [c for c in all_calls if (rows[c[0]].get("message") or {}).get("id") != trig_id]
        m["session"] = sum(call_cost(mo, u) for _, mo, u, _ in sess_calls) + s.sub_cost(t0, "9999")
        m["prompts_after"] = sum(1 for d in rows[start:] if is_real_prompt(d))
    if f == "delegate":
        m["worker"] = any(tu.get("name") in ("Agent", "Task") and "worker" in str((tu.get("input") or {}).get("subagent_type"))
                          for tu in later)
    if f == "ask":
        m["asked"] = any(tu.get("name") == "AskUserQuestion" for tu in later)
    if f == "loop":
        m["fails_after"] = sum(1 for d in rows[start:end] if d.get("type") == "user" and any(
            isinstance(x, dict) and x.get("type") == "tool_result" and x.get("is_error")
            for x in ((d.get("message") or {}).get("content") or [])
            if isinstance((d.get("message") or {}).get("content"), list)))
    if f in ("trim", "mcp-trim", "dedup"):
        first = next((tu for tu in tool_uses((trig.get("message") or {}).get("content") or [])
                      if tu.get("id") == rec.get("tool_use_id")), None)
        inp = json.dumps((first or {}).get("input"), sort_keys=True)
        tid = rec.get("tool_use_id") or "\0"
        m["refetch"] = any(json.dumps(tu.get("input"), sort_keys=True) == inp
                           or (tu.get("name") == "Read" and "chutora/raw" in str((tu.get("input") or {}).get("file_path"))
                               and tid in str((tu.get("input") or {}).get("file_path")))
                           for tu in later)
        p = price(trig.get("message", {}).get("model")) or 3.0
        rereads = len([c for c in all_calls if c[0] > idx])
        tok = int(rec.get("saved_chars") or 0) / 4
        m["direct"] = tok * (2 + 0.1 * rereads) * p / 1e6
    m["corr"] = None
    for r in obs.get(rec["session"], []):
        if (r.get("ts") or "") > (rec.get("ts") or "") and r.get("signal") in ("user_prompt", "user_correction", "user_choice"):
            m["corr"] = r["signal"] == "user_correction"
            break
    return m


# ---------- 統計 ----------

def mean(xs):
    return statistics.fmean(xs) if xs else None


def boot(a, b, level, n=3000, seed=7):
    if len(a) < 2 or len(b) < 2:
        return None
    rnd = random.Random(seed)
    ds = sorted(statistics.fmean(rnd.choices(a, k=len(a))) - statistics.fmean(rnd.choices(b, k=len(b)))
                for _ in range(n))
    lo = (1 - level) / 2
    return ds[int(lo * n)], ds[min(n - 1, int((1 - lo) * n))]


def need_n(off):
    """看出省 30% 需要每組幾筆（80% 檢定力、雙尾 5%）。"""
    if len(off) < 5:
        return None
    m, sd = statistics.fmean(off), statistics.pstdev(off)
    if m <= 0:
        return None
    return int(2 * (1.96 + 0.84) ** 2 * sd ** 2 / (0.3 * m) ** 2) + 1


def analyze(results):
    out = {}
    for f, (cost_key, prox_key, _, higher_good) in FEATURES.items():
        rs = [r for r in results if r["feature"] == f]
        if not rs:
            continue
        on = [r for r in rs if r["arm"] == "on"]
        off = [r for r in rs if r["arm"] == "off"]
        c_on = [r[cost_key] for r in on if cost_key in r]
        c_off = [r[cost_key] for r in off if cost_key in r]
        p_on = [float(r[prox_key]) for r in on if r.get(prox_key) is not None]
        p_off = [float(r[prox_key]) for r in off if r.get(prox_key) is not None]
        k_on = [float(r["corr"]) for r in on if r.get("corr") is not None]
        k_off = [float(r["corr"]) for r in off if r.get("corr") is not None]
        a = {"n_on": len(on), "n_off": len(off),
             "cost_on": mean(c_on), "cost_off": mean(c_off), "cost_diff": (mean(c_on) - mean(c_off)) if c_on and c_off else None,
             "cost_ci99": boot(c_on, c_off, 0.99), "need_n": need_n(c_off),
             "prox_on": mean(p_on), "prox_off": mean(p_off), "prox_ci95": boot(p_on, p_off, 0.95),
             "corr_on": mean(k_on), "corr_off": mean(k_off)}
        if f in ("trim", "mcp-trim", "dedup"):
            a["direct_off"] = mean([r["direct"] for r in off if "direct" in r])   # 對照組本來可以省多少
        a["verdict"] = verdict(f, a, higher_good)
        out[f] = a
    return out


def verdict(f, a, higher_good):
    n = min(a["n_on"], a["n_off"])
    if n < MIN_N:
        return ("data", T(f"資料不足（每組至少 {MIN_N} 筆）", f"not enough data (need {MIN_N} per arm)"))
    ci = a["prox_ci95"]
    if n >= EARLY_N and ci:
        if higher_good is True and ci[1] < 0.10:
            return ("drop", T("提早判斷：提醒後幾乎沒人照做（採納率差距上限 < 10 個百分點），建議關掉",
                              "early call: the reminder is barely followed (uptake difference < 10 points), turn it off"))
        if f in ("trim", "mcp-trim", "dedup") and ci[0] > 0.05:
            return ("tune", T("提早判斷：動作後常回頭補看（差距下限 > 5 個百分點），砍太多，建議調整",
                              "early call: often re-fetched afterwards (> 5 points), it cuts too much"))
    c = a["cost_ci99"]
    if c and c[1] < 0:
        return ("win", T("成本顯著較低（99% 區間整段 < 0）；再確認糾正率沒變高", "significantly cheaper (99% CI < 0); check corrections too"))
    if c and c[0] > 0:
        return ("lose", T("成本顯著較高，建議關掉或改條件", "significantly more expensive; turn off or change it"))
    if a["need_n"] and n >= a["need_n"]:
        return ("null", T("樣本已夠，看不出差別（省不到 30%）", "enough data, no detectable difference (< 30%)"))
    need = a["need_n"]
    return ("wait", T(f"還在收集（每組 {n}" + (f"／約需 {need}" if need else "") + " 筆）",
                      f"collecting ({n}" + (f" of ~{need}" if need else "") + " per arm)"))


# ---------- 輸出 ----------

NAMES = {"delegate": ("交接提醒", "Delegate nudge"), "ask": ("反問提醒", "Clarify reminder"),
         "remind": ("context 提醒", "Context reminder"), "loop": ("loop guard", "Loop guard"),
         "trim": ("輸出瘦身", "Output trimming"), "mcp-trim": ("MCP 瘦身", "MCP trimming"), "dedup": ("讀檔去重", "Read dedup")}


def money(x):
    return "—" if x is None else f"${x:.3f}"


def pct(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def report(an, total, measured):
    lines = [T("效果實驗報告（on＝照常動作，off＝對照組；成本為 API 等值）",
               "Effect experiments (on = normal, off = control; costs are API-equivalent)")]
    if not an:
        lines.append(T("  還沒有實驗紀錄。效果實驗要開著（/chutora ab on），觀察紀錄也要開著。",
                       "  No experiment records yet. Experiments (/chutora ab on) and the observation log must be on."))
    for f, a in an.items():
        cost_key, _, prox_name, _ = FEATURES[f]
        zh, eng = NAMES[f]
        lines.append(f"- {T(zh, eng)}：n={a['n_on']}/{a['n_off']}")
        span = T("觸發後本輪", "rest of turn") if cost_key == "turn" else T("觸發後整個對話", "rest of conversation")
        line = f"    {span} {money(a['cost_on'])} vs {money(a['cost_off'])}"
        if a["cost_ci99"]:
            line += T("，差 ", ", diff ") + f"{a['cost_diff']:+.3f}（99%: {a['cost_ci99'][0]:+.3f}～{a['cost_ci99'][1]:+.3f}）"
        lines.append(line)
        pv = (lambda x: "—" if x is None else f"{x:.1f}") if f in ("remind", "loop") else pct
        lines.append(f"    {T(*prox_name)} {pv(a['prox_on'])} vs {pv(a['prox_off'])}；"
                     f"{T('下一則是糾正', 'next prompt is a correction')} {pct(a['corr_on'])} vs {pct(a['corr_off'])}"
                     + T("（關鍵字，參考）", " (keywords, rough)"))
        if a.get("direct_off") is not None:
            lines.append(T(f"    每次動作估計直接省下約 {money(a['direct_off'])}（省下的字元之後被重讀的成本）",
                           f"    estimated direct saving per action ~{money(a['direct_off'])} (cost of re-reading the saved text)"))
        lines.append(f"    → {a['verdict'][1]}")
    lines.append(T(f"紀錄 {total} 個單位，找得到對話紀錄 {measured} 個。", f"{total} units recorded, {measured} matched to transcripts."))
    return "\n".join(lines)


def run(home, since, as_json=False):
    Session._cache.clear()
    recs, obs = load(home, since)
    results = [m for m in (measure(home, r, obs) for r in recs) if m]
    an = analyze(results)
    if as_json:
        print(json.dumps({"features": an, "units": len(recs), "measured": len(results)}, ensure_ascii=False, indent=1))
    else:
        print(report(an, len(recs), len(results)))
    return an


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="")
    ap.add_argument("--home", default=os.path.expanduser("~"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    run(a.home, a.since, a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
