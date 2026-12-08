"""toolprune/startup_audit.py：開場注入的各來源 token 與最後使用日期。一律用暫存目錄與假 HOME。"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "chutora" / "skills" / "toolprune" / "startup_audit.py"


def load():
    spec = importlib.util.spec_from_file_location("startup_audit", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def att(a, t):
    return {"type": "attachment", "attachment": a, "timestamp": iso(t)}


def tool(name, t, **inp):
    return {"type": "assistant", "timestamp": iso(t),
            "message": {"id": f"m{t}{name}", "content": [{"type": "tool_use", "name": name, "input": inp}]}}


class AuditTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.project = self.tmp / "proj"
        (self.project / ".claude" / "skills" / "mine").mkdir(parents=True)
        (self.project / ".claude" / "skills" / "mine" / "SKILL.md").write_text("x")
        (self.project / ".mcp.json").write_text(json.dumps({"mcpServers": {"figma": {}}}))
        self.home.mkdir()
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.root = self.tmp / "projects"
        self.m = load()
        self.pdir = self.root / self.m.project_dir_name(str(self.project))
        self.pdir.mkdir(parents=True)
        self.now = time.time()

    def tearDown(self):
        if self._home is not None:
            os.environ["HOME"] = self._home
        self._tmp.cleanup()

    def write(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")

    def startup(self):
        t = self.now - 100
        return [
            att({"type": "skill_listing", "content": "- plug:alpha: 第一個\n  續行說明\n- plug:beta: b\n- mine: 我的\n- init: 內建"}, t),
            att({"type": "mcp_instructions_delta", "addedNames": ["figma", "gone", "1a59c906-04da-521d-bda7-7f71b9f9e01c"],
                 "addedBlocks": ["## figma\nFigma 說明", "## gone\nx", "## 1a59c906-04da-521d-bda7-7f71b9f9e01c\nClaude Docs: living"],
                 "removedNames": []}, t),
            att({"type": "mcp_instructions_delta", "addedNames": [], "addedBlocks": [], "removedNames": ["gone"]}, t),
            att({"type": "deferred_tools_delta", "addedLines": ["mcp__figma__a", "mcp__figma__b", "mcp__ccd_pr__x", "Cron"],
                 "removedNames": []}, t),
            att({"type": "agent_listing_delta", "addedTypes": ["plug:worker", "Plan"],
                 "addedLines": ["- plug:worker: w", "- Plan: p"], "builtInTypes": ["Plan"]}, t),
            att({"type": "instructions", "files": [{"path": "/x/CLAUDE.md", "content": "規則" * 10}]}, t),
            att({"type": "hook_success", "hookEvent": "SessionStart", "content": "# 分工慣例\n內容"}, t),
            att({"type": "hook_success", "hookEvent": "PreToolUse", "content": "不算"}, t),
            {"type": "assistant", "timestamp": iso(t), "message": {"id": "a1", "usage": {
                "input_tokens": 10, "cache_creation_input_tokens": 30000, "cache_read_input_tokens": 5000}}},
        ]

    def test_items_usage_and_classification(self):
        tp = self.pdir / "s1.jsonl"
        self.write(tp, self.startup() + [
            tool("Skill", self.now - 3600, skill="plug:alpha"),
            tool("mcp__figma__a", self.now - 40.5 * 86400),  # 超過 30 天：有最後使用、近期 0 次（離整天邊界遠，避免時間戳來回轉換的浮點誤差）
        ])
        self.write(self.pdir / "s2" / "subagents" / "agent-x.jsonl", [tool("Agent", self.now - 60, subagent_type="plug:worker")])
        self.write(self.pdir / "s3.jsonl", [{"type": "user", "timestamp": iso(self.now - 10),
                                              "message": {"content": "<command-name>/mine</command-name>"}}])

        self.assertEqual(self.m.pick_transcript(str(self.project), str(self.root)), str(tp))
        r = self.m.audit(str(tp), str(self.root), 30, now=self.now, project=str(self.project))
        by = {i["name"]: i for i in r["items"]}
        self.assertEqual(r["first_call"], 35010)

        plug = by["plug"]  # 外掛的 skill 與 agent 併成一列
        self.assertEqual((plug["kind"], plug["parts"], plug["count"], plug["unused"]), ("plugin", 3, 2, False))
        self.assertNotIn("plug:alpha", by)
        self.assertEqual(by["mine"]["source"], "user")
        self.assertEqual(by["mine"]["count"], 1)
        self.assertEqual(by["init"]["source"], "builtin")
        self.assertEqual(by["Plan"]["source"], "builtin")

        fig = by["figma"]
        self.assertEqual((fig["source"], fig["tools"], fig["count"], fig["unused"]), ("config", 2, 0, True))
        self.assertGreater(fig["last"], 0)
        self.assertNotIn("gone", by)
        self.assertEqual(by["ccd_pr"]["source"], "app")
        self.assertIn("1a59c906…（Claude Docs）", by)
        self.assertEqual(by["1a59c906…（Claude Docs）"]["source"], "connector")
        self.assertEqual(by["內建延後工具名稱"]["tools"], 1)
        self.assertEqual(by["/x/CLAUDE.md"]["source"], "file")
        hooks = [i for i in r["items"] if i["kind"] == "hook"]
        self.assertEqual([h["name"] for h in hooks], ["SessionStart：分工慣例"])

        text = self.m.report(r, now=self.now)
        self.assertIn("第一次呼叫實際 input：35,010", text)
        self.assertRegex(text, r"設定檔\s+MCP figma（2 個工具名） ← 沒在用")
        self.assertIn("40 天前", text)
        self.assertIn("內建、關不掉", text)
        self.assertNotIn("ccd_pr", text)  # 關不掉的只算總數，不逐條列

    def test_no_transcript(self):
        self.assertIsNone(self.m.pick_transcript(str(self.project), str(self.root)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self.m.main(["--project", str(self.project), "--root", str(self.root)]), 1)
        self.assertIn("找不到", buf.getvalue())

    def test_broken_lines_are_skipped(self):
        tp = self.pdir / "s1.jsonl"
        self.write(tp, self.startup())
        with open(tp, "a") as f:
            f.write('{"attachment": broken\n[1,2]\n{"type":"attachment","attachment":{"type":"skill_listing","content":5}}\n')
        r = self.m.audit(str(tp), str(self.root), 30, now=self.now, project=str(self.project))
        self.assertTrue(any(i["name"] == "plug" for i in r["items"]))


if __name__ == "__main__":
    unittest.main()
