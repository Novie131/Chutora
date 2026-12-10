"""效果實驗報告（plugins/chutora/hooks/abreport.py）：量測、判斷與舊格式相容。一律用暫存 HOME。"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

os.environ["CHUTORA_LANG"] = "zh"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "chutora" / "hooks"))
import abreport  # noqa: E402


def usage(cr, out=0):
    return {"input_tokens": 0, "cache_read_input_tokens": cr, "output_tokens": out,
            "cache_creation": {"ephemeral_1h_input_tokens": 0}}


class Home:
    def __init__(self, root):
        self.root = Path(root)
        self.proj = self.root / ".claude" / "projects" / "p"
        self.proj.mkdir(parents=True)
        self.obs = []

    def session(self, sid, rows, subs=None):
        (self.proj / f"{sid}.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
        for name, srows in (subs or {}).items():
            d = self.proj / sid / "subagents"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in srows))

    def write_obs(self):
        d = self.root / ".claude" / "chutora" / "projects" / "x"
        d.mkdir(parents=True, exist_ok=True)
        (d / "observations.jsonl").write_text("\n".join(json.dumps(r) for r in self.obs))


def prompt(ts, text="做", uuid=None):
    return {"type": "user", "uuid": uuid or ts, "timestamp": ts, "message": {"content": text}}


def asst(ts, mid, cr, tools=(), model="claude-opus-5-5"):
    return {"type": "assistant", "timestamp": ts, "message": {
        "id": mid, "model": model, "usage": usage(cr),
        "content": [dict(type="tool_use", **t) for t in tools]}}


class MeasureTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.h = Home(self._tmp.name)

    def run_report(self, **kw):
        buf = io.StringIO()
        with redirect_stdout(buf):
            an = abreport.run(str(self.h.root), kw.get("since", ""))
        return an, buf.getvalue()

    def test_delegate_turn_cost_worker_and_correction(self):
        # on：觸發後叫 worker，主對話再 1 次；off：主對話再 5 次。觸發那次本身不算。
        for sid, arm, extra, worker in (("s1", "on", 1, True), ("s2", "off", 5, False)):
            rows = [prompt("2026-12-11T00:00:00Z"),
                    asst("2026-12-11T00:00:01Z", "trig", 100000, [{"id": "tu", "name": "Edit", "input": {}}])]
            for i in range(extra):
                tools = [{"id": f"a{i}", "name": "Agent", "input": {"subagent_type": "chutora:worker"}}] if worker else []
                rows.append(asst(f"2026-12-11T00:00:0{2 + i}Z", f"m{i}", 100000, tools))
            rows.append(prompt("2026-12-11T00:01:00Z", "好"))
            subs = {"w": [asst("2026-12-11T00:00:30Z", "w1", 30000, model="claude-sonnet-5-5")]} if worker else None
            self.h.session(sid, rows, subs)
            self.h.obs += [{"ts": "2026-12-11T00:00:01Z", "session": sid, "signal": "ab", "feature": "delegate",
                            "arm": arm, "unit": "u", "tool_use_id": "tu"},
                           {"ts": "2026-12-11T00:01:00Z", "session": sid,
                            "signal": "user_correction" if arm == "off" else "user_prompt"}]
        self.h.write_obs()
        an, text = self.run_report()
        a = an["delegate"]
        self.assertAlmostEqual(a["cost_on"], 0.05 + 0.009)      # 1 次 Opus 讀 10 萬 + Sonnet worker 讀 3 萬
        self.assertAlmostEqual(a["cost_off"], 0.25)
        self.assertEqual((a["prox_on"], a["prox_off"]), (1.0, 0.0))
        self.assertEqual((a["corr_on"], a["corr_off"]), (0.0, 1.0))
        self.assertEqual(a["verdict"][0], "data")
        self.assertIn("交接提醒", text)

    def test_legacy_delegate_nudge_records_are_read(self):
        self.h.session("s", [prompt("2026-12-11T00:00:00Z"),
                             asst("2026-12-11T00:00:01Z", "t", 100000, [{"id": "tu", "name": "Edit", "input": {}}])])
        self.h.obs = [{"ts": "2026-12-11T00:00:01Z", "session": "s", "signal": "delegate_nudge", "arm": "control",
                       "turn": "k", "tool_use_id": "tu"}]
        self.h.write_obs()
        an, _ = self.run_report()
        self.assertEqual((an["delegate"]["n_on"], an["delegate"]["n_off"]), (0, 1))

    def test_trim_refetch_and_direct_saving(self):
        rows = [prompt("2026-12-11T00:00:00Z"),
                asst("2026-12-11T00:00:01Z", "t1", 50000, [{"id": "b1", "name": "Bash", "input": {"command": "npm i"}}]),
                asst("2026-12-11T00:00:02Z", "t2", 50000, [{"id": "b2", "name": "Bash", "input": {"command": "npm i"}}]),
                asst("2026-12-11T00:00:03Z", "t3", 50000, [{"id": "r", "name": "Read",
                                                            "input": {"file_path": "/h/.claude/chutora/raw/b2.log"}}])]
        self.h.session("s", rows)
        self.h.obs = [{"ts": "2026-12-11T00:00:01Z", "session": "s", "signal": "ab", "feature": "trim", "arm": "off",
                       "unit": "b1", "tool_use_id": "b1", "saved_chars": 40000},
                      {"ts": "2026-12-11T00:00:02Z", "session": "s", "signal": "ab", "feature": "trim", "arm": "on",
                       "unit": "b2", "tool_use_id": "b2", "saved_chars": 40000}]
        self.h.write_obs()
        an, _ = self.run_report()
        t = an["trim"]
        self.assertEqual((t["prox_off"], t["prox_on"]), (1.0, 1.0))   # b1 之後重跑同指令；b2 之後讀原文檔
        # 1 萬 token ×（寫入 2 倍＋之後 2 次重讀 ×0.1）× Opus $5
        self.assertAlmostEqual(t["direct_off"], 10000 * 2.2 * 5 / 1e6)

    def test_prompt_level_feature_located_by_time(self):
        rows = [prompt("2026-12-11T00:00:05Z", "我不太清楚"),
                asst("2026-12-11T00:00:06Z", "a", 20000, [{"id": "q", "name": "AskUserQuestion", "input": {}}]),
                prompt("2026-12-11T00:01:00Z", "選 A")]
        self.h.session("s", rows)
        self.h.obs = [{"ts": "2026-12-11T00:00:04Z", "session": "s", "signal": "ab", "feature": "ask", "arm": "on",
                       "unit": "p1"}]
        self.h.write_obs()
        an, _ = self.run_report()
        self.assertEqual(an["ask"]["prox_on"], 1.0)
        self.assertAlmostEqual(an["ask"]["cost_on"], 20000 * 0.1 * 5 / 1e6)

    def test_empty_home(self):
        an, text = self.run_report()
        self.assertEqual(an, {})
        self.assertIn("還沒有實驗紀錄", text)


class VerdictTest(unittest.TestCase):
    def results(self, feature, n, on_cost, off_cost, on_prox, off_prox, jitter=0.02):
        key, prox = abreport.FEATURES[feature][0], abreport.FEATURES[feature][1]
        out = []
        for i in range(n):
            j = (i % 5 - 2) * jitter
            out.append({"feature": feature, "arm": "on", key: on_cost + j, prox: on_prox(i), "corr": False})
            out.append({"feature": feature, "arm": "off", key: off_cost + j, prox: off_prox(i), "corr": False})
        return out

    def test_verdicts(self):
        cases = [
            ("delegate", 5, 0.3, 0.6, lambda i: 1, lambda i: 0, "data"),
            ("delegate", 30, 0.6, 0.6, lambda i: 0, lambda i: 0, "drop"),
            ("delegate", 30, 0.3, 0.6, lambda i: 1, lambda i: 0, "win"),
            ("delegate", 30, 0.9, 0.6, lambda i: 1, lambda i: 0, "lose"),
            ("trim", 30, 0.6, 0.6, lambda i: 1, lambda i: 0, "tune"),
            ("trim", 30, 0.6, 0.6, lambda i: 0, lambda i: 0, "null"),
        ]
        for f, n, on, off, pon, poff, want in cases:
            an = abreport.analyze(self.results(f, n, on, off, pon, poff))
            self.assertEqual(an[f]["verdict"][0], want, (f, n, on, off, want, an[f]))

    def test_wait_when_noisy_and_small(self):
        rs = []
        for i in range(12):
            c = [0.05, 3.0][i % 2]
            rs += [{"feature": "remind", "arm": "on", "session": c, "prompts_after": 1, "corr": None},
                   {"feature": "remind", "arm": "off", "session": c * 1.1, "prompts_after": 2, "corr": None}]
        self.assertEqual(abreport.analyze(rs)["remind"]["verdict"][0], "wait")


if __name__ == "__main__":
    unittest.main()
