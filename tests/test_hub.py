"""/chutora 入口腳本：狀態、doctor、模式、語言。一律用假 HOME。"""
import json
import os

# 效果實驗（ab.py）預設會把一半的動作分到對照組；這裡測的是機制本身，固定關掉。分組另外在 test_ab.py 測
os.environ["CHUTORA_AB"] = "0"
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUB = ROOT / "plugins" / "chutora" / "skills" / "chutora" / "chutora.py"


class HubTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        self.data = self.tmp / "data"
        self.data.mkdir()

    def run_hub(self, *args, lang="zh", **kw):
        env = {k: v for k, v in os.environ.items() if k not in ("LC_ALL", "LC_MESSAGES", "LANG", "LOOP_GUARD_REPEAT",
                                                                  "CHUTORA_OBSERVE_PRIVACY", "CLAUDE_CODE_ENTRYPOINT",
                                                                  "CLAUDE_CODE_PLUGIN_DIRS")}
        env.update({"HOME": str(self.home), "CLAUDE_PROJECT_DIR": str(self.proj),
                    "CLAUDE_PLUGIN_DATA": str(self.data), "CHUTORA_LANG": lang})
        env.update(kw)
        return subprocess.run([sys.executable, str(HUB), *args], capture_output=True, text=True,
                              env=env, cwd=self.proj, timeout=30)

    def conf(self, name):
        p = self.home / ".claude" / "chutora" / name
        return p.read_text().strip() if p.exists() else None

    def test_status_menu_zh(self):
        out = self.run_hub().stdout
        self.assertIn("Chutora 狀態", out)
        self.assertIn("模式：平衡", out)
        self.assertIn("/chutora:chutora doctor", out)
        self.assertIn("/chutora:chutora trim on|off", out)
        self.assertIn("噪音輸出瘦身：開啟", out)

    def test_status_menu_en(self):
        out = self.run_hub(lang="en").stdout
        self.assertIn("Chutora status", out)
        self.assertIn("Noisy-output trimming: on", out)

    def test_status_reads_context_and_loop_guard(self):
        enc = re.sub(r"[^A-Za-z0-9]", "-", str(self.proj))
        d = self.home / ".claude" / "projects" / enc
        d.mkdir(parents=True)
        (d / "sess1.jsonl").write_text(json.dumps({"type": "assistant", "message": {
            "id": "m", "usage": {"input_tokens": 42000}}}) + "\n")
        (self.data / ".loop-guard-state.json").write_text(json.dumps(
            {"_order": ["sess1"], "sess1": {"sigs": {"Bash::error x": 4, "Bash::other": 1}, "nudged": {}}}))
        out = self.run_hub().stdout
        self.assertIn("約 42k", out)
        self.assertIn("1 種錯誤重複出現（最多 4 次）", out)

    def test_mode_switch(self):
        r = self.run_hub("mode", "economy")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.conf("mode"), "economy")
        self.assertIn("模式：省錢", self.run_hub().stdout)
        self.assertEqual(self.run_hub("模式", "品質").returncode, 0)
        self.assertEqual(self.conf("mode"), "quality")

    def test_mode_invalid(self):
        r = self.run_hub("mode", "turbo")
        self.assertEqual(r.returncode, 2)
        self.assertIsNone(self.conf("mode"))

    def test_lang_switch_and_auto(self):
        self.assertEqual(self.run_hub("lang", "en").returncode, 0)
        self.assertEqual(self.conf("lang"), "en")
        self.assertEqual(self.run_hub("lang", "auto").returncode, 0)
        self.assertIsNone(self.conf("lang"))

    def test_doctor_clean(self):
        r = self.run_hub("doctor")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("沒有要修的項目", r.stdout)
        self.assertIn("[選用] 狀態列", r.stdout)

    def test_doctor_legacy_and_disabled_plugin(self):
        (self.home / ".claude" / "hooks" / "smart-agent-route").mkdir(parents=True)
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"enabledPlugins": {"chutora@chutora": False}, "autoCompactWindow": 153000}))
        r = self.run_hub("doctor", lang="en")
        self.assertEqual(r.returncode, 1)
        self.assertIn("[FIX] old smart-agent-route", r.stdout)
        self.assertIn("[FIX] hooks: the plugin is installed but disabled", r.stdout)
        self.assertIn("[OK] autoCompactWindow: 153000", r.stdout)

    def test_doctor_dead_plugin_dirs(self):
        alive = self.tmp / "alive-mod"
        alive.mkdir()
        dead = self.tmp / "gone" / "agent-board"
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": f"{alive}:{dead}"}}))
        r = self.run_hub("doctor")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("[要修] CLAUDE_CODE_PLUGIN_DIRS：指到不存在的資料夾：", r.stdout)
        self.assertIn(f"{dead}（settings.json env）", r.stdout)
        self.assertNotIn(str(alive) + "（", r.stdout)
        # 只在目前環境變數裡的也抓；同一路徑兩邊都有時各列一次來源
        (self.home / ".claude" / "settings.json").write_text("{}")
        r = self.run_hub("doctor", lang="en", CLAUDE_CODE_PLUGIN_DIRS=str(dead))
        self.assertIn(f"{dead} (current environment)", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_doctor_plugin_dirs_ok_or_unset(self):
        alive = self.tmp / "alive-mod"
        alive.mkdir()
        (self.home / ".claude" / "settings.json").write_text(json.dumps(
            {"env": {"CLAUDE_CODE_PLUGIN_DIRS": str(alive)}}))
        r = self.run_hub("doctor")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("CLAUDE_CODE_PLUGIN_DIRS", r.stdout)
        # Cowork 不檢查（沒有 mod 層）
        r = self.run_hub("doctor", CLAUDE_CODE_ENTRYPOINT="remote_cowork", CLAUDE_CODE_PLUGIN_DIRS="/nope/x")
        self.assertNotIn("CLAUDE_CODE_PLUGIN_DIRS", r.stdout)

    def test_doctor_is_read_only(self):
        before = sorted(str(p) for p in self.home.rglob("*"))
        self.run_hub("doctor")
        self.assertEqual(before, sorted(str(p) for p in self.home.rglob("*")))

    def test_unknown_command(self):
        self.assertEqual(self.run_hub("fly").returncode, 2)


    def test_trim_switch_and_stats(self):
        r = self.run_hub("trim", "off")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.conf("trim"), "off")
        self.assertIn("噪音輸出瘦身：關閉", self.run_hub().stdout)
        r = self.run_hub("trim", "on")
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(self.conf("trim"))
        (self.home / ".claude" / "chutora" / "trim-stats.json").write_text(json.dumps({"total_chars": 40000}))
        out = self.run_hub("trim").stdout
        self.assertIn("10,000 token", out)
        self.assertIn("關閉", self.run_hub(CHUTORA_TRIM="0").stdout)
        self.assertEqual(self.run_hub("trim", "maybe").returncode, 2)

    def test_mode_changes_trim_threshold(self):
        self.run_hub("mode", "economy")
        self.assertIn("3000 字元", self.run_hub().stdout)

    def test_guard_and_observe_status_and_switches(self):
        out = self.run_hub().stdout
        self.assertIn("危險守門（實驗中）：開啟", out)
        self.assertIn("觀察紀錄（實驗中）：開啟", out)
        self.assertIn("/chutora:chutora guard on|off|rules", out)
        self.assertEqual(self.run_hub("guard", "off").returncode, 0)
        self.assertEqual(self.conf("guard"), "off")
        self.assertEqual(self.run_hub("observe", "off").returncode, 0)
        out = self.run_hub().stdout
        self.assertIn("危險守門（實驗中）：關閉（/chutora:chutora guard off）", out)
        self.assertIn("觀察紀錄（實驗中）：關閉", out)
        self.run_hub("guard", "on")
        self.assertIsNone(self.conf("guard"))
        self.assertIn("關閉（CHUTORA_OBSERVE=0）", self.run_hub(CHUTORA_OBSERVE="0").stdout)
        r = self.run_hub("guard", "rules", lang="en")
        self.assertIn("rm-catastrophe [deny]", r.stdout)

    def test_observe_privacy_switch(self):
        self.assertIn("隱私：一般", self.run_hub().stdout)
        r = self.run_hub("observe", "privacy", "strict")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.conf("observe-privacy"), "strict")
        self.assertIn("隱私：嚴格", self.run_hub().stdout)
        self.assertIn("嚴格", self.run_hub("observe", "privacy").stdout)
        self.assertIn("privacy: strict", self.run_hub(lang="en").stdout)
        self.assertEqual(self.run_hub("observe", "privacy", "normal").returncode, 0)
        self.assertIsNone(self.conf("observe-privacy"))
        self.assertIn("CHUTORA_OBSERVE_PRIVACY=strict", self.run_hub(CHUTORA_OBSERVE_PRIVACY="strict").stdout)
        self.assertEqual(self.run_hub("observe", "privacy", "loose").returncode, 2)
        self.assertIn("隱私", self.run_hub("doctor").stdout)

    def test_mcp_trim_exclude_include_text(self):
        self.assertIn("純文字／Markdown 不動", self.run_hub().stdout)
        self.assertEqual(self.run_hub("mcp-trim", "exclude", "Claude_Docs").returncode, 0)
        self.assertEqual(self.conf("mcp-trim-exclude"), "Claude_Docs")
        self.assertIn("mcp__Claude_Docs__", self.run_hub().stdout)
        self.run_hub("mcp-trim", "exclude", "slack")
        self.assertTrue((self.home / ".claude" / "chutora" / "mcp-trim-exclude.bak").exists())
        self.assertEqual(self.run_hub("mcp-trim", "include", "mcp__Claude_Docs__").returncode, 0)
        self.assertEqual(self.conf("mcp-trim-exclude"), "slack")
        self.assertEqual(self.run_hub("mcp-trim", "exclude", "bad name;rm").returncode, 2)
        self.run_hub("mcp-trim", "text", "on")
        self.assertEqual(self.conf("mcp-trim-text"), "on")
        self.run_hub("mcp-trim", "text", "off")
        self.assertIsNone(self.conf("mcp-trim-text"))

    def test_doctor_flags_bad_guard_rules(self):
        c = self.home / ".claude" / "chutora"
        c.mkdir(parents=True)
        (c / "always-ask").write_text("([broken\n\\bnpm publish\\b\n")
        r = self.run_hub("doctor")
        self.assertEqual(r.returncode, 1)
        self.assertIn("[要修] 危險守門", r.stdout)
        self.assertIn("([broken", r.stdout)


class HubPlatformTest(HubTest):
    """Cowork（CLAUDE_CODE_ENTRYPOINT=remote_cowork）依平台屏蔽；其他平台行為不變。"""
    COWORK = {"CLAUDE_CODE_ENTRYPOINT": "remote_cowork"}

    def test_cowork_menu_hides_cli_only_items(self):
        out = self.run_hub(**self.COWORK).stdout
        self.assertNotIn("route-setup", out)
        self.assertNotIn("toolprune", out)
        self.assertIn("只在這個 task 有效", out)
        self.assertIn("/chutora doctor", out)
        self.assertNotIn("/chutora-hub", out)
        self.assertNotIn("/chutora:chutora", out)
        self.assertIn("直接說「交接一下」", out)
        self.assertIn("直接說「看用量統計」", out)
        self.assertIn("直接說「調整 harness」", out)
        self.assertNotIn("/chutora:", out)
        self.assertIn("Cowork：每個 task 從新環境開始", out)
        # Cowork 沒有可畫 mod 面板的畫面（$.ui.open 回 no-surface），總覽不能說面板會顯示狀態
        self.assertNotIn("駕駛艙", out)
        self.assertNotIn("面板", out)

    def test_task_only_tag_merges_into_trailing_parenthesis(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("chutora_hub_mod", HUB)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.task_only("開關（實驗中）", "zh"), "開關（實驗中；只在這個 task 有效）")
        self.assertEqual(m.task_only("switch (experimental)", "en"), "switch (experimental; this task only)")
        self.assertEqual(m.task_only("切換語言", "zh"), "切換語言（只在這個 task 有效）")
        self.assertEqual(m.task_only("switch language", "en"), "switch language (this task only)")
        for lang in ("zh", "en"):  # 整份選單不會出現連續兩組括號
            out = self.run_hub(lang=lang, **self.COWORK).stdout
            self.assertNotRegex(out, r"[）)]\s*[（(][^）)]*(?:只在這個 task 有效|this task only)")
        out = self.run_hub(**self.COWORK).stdout
        self.assertIn("危險守門開關與規則清單（實驗中；只在這個 task 有效）", out)

    def test_cowork_menu_en(self):
        out = self.run_hub(lang="en", **self.COWORK).stdout
        self.assertIn("(this task only)", out)
        self.assertIn("just say “hand off”", out)
        self.assertNotIn("route-setup", out)
        self.assertNotIn("panel", out)

    def test_cowork_entrypoint_prefix_only(self):
        for ep in ("cli", "claude-vscode", "sdk-cli"):
            out = self.run_hub(CLAUDE_CODE_ENTRYPOINT=ep).stdout
            self.assertIn("route-setup", out, ep)
            self.assertIn("toolprune", out, ep)
            self.assertNotIn("只在這個 task 有效", out, ep)
            self.assertIn("/chutora:chutora doctor", out, ep)

    def test_cowork_toggle_messages(self):
        for args in (("mode", "economy"), ("lang", "en"), ("trim", "off"), ("dedup", "off"), ("guard", "off"),
                     ("observe", "privacy", "strict")):
            out = self.run_hub(*args, **self.COWORK).stdout
            self.assertIn("這個 task 接下來照新設定；開新 task 會回到預設", out, args)
            self.assertNotIn("新對話開始時生效", out, args)

    def test_cowork_doctor(self):
        r = self.run_hub("doctor", **self.COWORK)
        out = r.stdout
        for bad in ("狀態列", "autoCompactWindow", "Haiku Explore", "route-setup", "smart-agent-route", "status line"):
            self.assertNotIn(bad, out)
        self.assertIn("這個 task 剛開始還沒有紀錄", out)
        self.assertIn("device_list_dir", out)
        self.assertIn("需要 Claude 確認", out)
        self.assertEqual(r.returncode, 0, out)

    def test_cowork_ledger(self):
        r = self.run_hub("ledger", **self.COWORK)
        self.assertEqual(r.returncode, 0)
        self.assertIn("損益表請在 CLI 用", r.stdout)

    def test_cli_doctor_still_checks_statusline(self):
        out = self.run_hub("doctor", CLAUDE_CODE_ENTRYPOINT="cli").stdout
        for want in ("狀態列", "autoCompactWindow", "Haiku Explore", "route-setup"):
            self.assertIn(want, out)

    def test_install_sh_copy_uses_plain_name(self):
        import shutil
        dst = self.home / ".claude" / "skills" / "chutora"
        dst.mkdir(parents=True)
        shutil.copy(HUB, dst / "chutora.py")
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"}
        env.update({"HOME": str(self.home), "CLAUDE_PROJECT_DIR": str(self.proj), "CHUTORA_LANG": "zh"})
        out = subprocess.run([sys.executable, str(dst / "chutora.py")], capture_output=True, text=True, env=env,
                             cwd=self.proj, timeout=30).stdout
        self.assertIn("/chutora doctor", out)
        self.assertNotIn("/chutora:chutora", out)


if __name__ == "__main__":
    unittest.main()
