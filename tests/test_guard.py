"""危險守門 hook（plugins/chutora/hooks/guard.py）的測試。一律用暫存 HOME 與暫存專案。"""
import json
import os

# 效果實驗（ab.py）預設會把一半的動作分到對照組；這裡測的是機制本身，固定關掉。分組另外在 test_ab.py 測
os.environ["CHUTORA_AB"] = "0"
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "plugins" / "chutora" / "hooks" / "guard.py"

# 一般指令：一律不能攔
SAFE = [
    "find ~/.claude/chutora -type f -newer x",
    "find ~/.claude -name settings.json -print",
    "git push origin feat/x",
    "git push -u origin feat/new-thing",
    "git push origin feat/main-menu",
    "git status && git diff",
    "rm -rf node_modules",
    "rm -rf build/",
    "rm -rf node_modules dist .cache && npm install",
    "rm -f src/old.py",
    "find . -name '*.pyc' -delete",
    "rm -rf /tmp/chutora-guard-test-scratch",
    "tmp=$(mktemp -d); cd $tmp && rm -rf \"$tmp\"",
    "npm install && npm test",
    "python3 -m unittest discover -s tests",
    "cat .env.example",
    "cp .env.example .env.sample",
    "git commit -m 'docs: mention git reset --hard, rm -rf / and DROP TABLE'",
    "echo \"git push --force origin main\"",
    "grep -rn \"DROP TABLE\" migrations/",
    "git log --grep='reset --hard'",
    "terraform plan",
    "kubectl get pods",
    "git reset --soft HEAD~1",
    "git reset HEAD file.py",
    "git clean -n",
    "cat ~/.claude/settings.json",
    "cp ~/.claude/settings.json ./settings-backup.json",
    "jq .hooks ~/.claude/settings.json",
    "python3 skills/chutora/chutora.py mode economy",
    "python3 skills/route-setup/apply_settings.py --status",
    "ls -la ~/.ssh/id_rsa.pub",
    "cat <<'EOF' > notes.md\nrm -rf / and git push --force and DROP TABLE x\nEOF",
    "truncate -s 0 app.log",
    "docker compose up -d",
    "find . -name '*.py' -exec grep -n foo {} \\;",
    "find . -name '*.py' -exec grep -n foo {} ;",
    "find ~/.claude/chutora -name '*.jsonl' -exec wc -l {} +",
]

# (指令, 預期決定, 預期規則)
DANGER = [
    ("git push --force origin feat/x", "ask", "force-push"),
    ("git push -f", "ask", "force-push"),
    ("git push --force-with-lease origin feat/x", "ask", "force-push"),
    ("git push origin +feat/x", "ask", "force-push"),
    ("git push origin main", "ask", "push-main"),
    ("git push origin HEAD:master", "ask", "push-main"),
    ("git push --signed origin main", "ask", "push-main"),
    ("git -C sub push origin main", "ask", "push-main"),
    ("rm -rf ~", "deny", "rm-catastrophe"),
    ("rm -rf ~/", "deny", "rm-catastrophe"),
    ("rm -rf ~/*", "deny", "rm-catastrophe"),
    ("rm -rf /", "deny", "rm-catastrophe"),
    ("rm -rf /*", "deny", "rm-catastrophe"),
    ("rm -rf $HOME", "deny", "rm-catastrophe"),
    ("sudo rm -rf /usr", "deny", "rm-catastrophe"),
    ("bash -c \"rm -rf ~\"", "deny", "rm-catastrophe"),
    ("cd / && rm -rf *", "deny", "rm-catastrophe"),
    ("dd if=/dev/zero of=/dev/disk2", "deny", "disk-wipe"),
    ("rm -rf ~/chutora-guard-test-missing", "ask", "rm-home"),
    ("rm -rf ../other-project", "ask", "rm-home"),
    ("rm /etc/hosts", "ask", "rm-outside"),
    ("rm -rf .", "ask", "rm-project-root"),
    ("rm -rf .git", "ask", "rm-project-root"),
    ("rm -rf \"$CHUTORA_TEST_UNSET_VAR/\"", "ask", "rm-unresolved"),
    ("cat .env", "ask", "secret-file"),
    ("echo TOKEN=1 >> .env", "ask", "secret-file"),
    ("source .env.local", "ask", "secret-file"),
    ("cat ~/.ssh/id_ed25519", "ask", "secret-file"),
    ("docker run --env-file=.env app", "ask", "secret-file"),
    ("psql -c \"DROP TABLE users\"", "ask", "sql-drop"),
    ("echo 'drop database prod' | mysql", "ask", "sql-drop"),
    ("sqlite3 app.db 'TRUNCATE TABLE logs'", "ask", "sql-drop"),
    ("psql mydb <<SQL\nDROP TABLE users;\nSQL", "ask", "sql-drop"),
    ("terraform destroy -auto-approve", "ask", "terraform-destroy"),
    ("terraform apply -destroy", "ask", "terraform-destroy"),
    ("kubectl delete pod web-1", "ask", "kubectl-delete"),
    ("git reset --hard HEAD~1", "ask", "git-reset-hard"),
    ("git clean -fd", "ask", "git-clean"),
    ("git clean -xdf", "ask", "git-clean"),
    ("echo '{}' > ~/.claude/settings.json", "ask", "claude-settings"),
    ("sed -i 's/a/b/' ~/.claude/settings.json", "ask", "claude-settings"),
    ("cp new.json ~/.claude/settings.json", "ask", "claude-settings"),
    ("find ~/.claude/settings.json -delete", "ask", "claude-settings"),
    ("find ~/.claude/settings.json -exec sed -i s/a/b/ {} +", "ask", "claude-settings"),
    ("find ~/.claude -name settings.json -exec sed -i s/a/b/ {} \\;", "ask", "claude-settings"),
    ("find ~/.claude -name settings.json -exec sed -i s/a/b/ {} ;", "ask", "claude-settings"),
    ("find ~/.claude -name settings.json -execdir sed -i s/a/b/ {} +", "ask", "claude-settings"),
    ("find ~/.claude -name settings.json -ok sed -i s/a/b/ {} \\;", "ask", "claude-settings"),
    ("find ~/.claude/chutora -name guard -exec sh -c 'echo off > {}' \\;", "ask", "claude-settings"),
    ("find ~ -name x -exec rm -rf {} +", "ask", "rm-home"),
    ("echo off > ~/.claude/chutora/guard", "ask", "claude-settings"),
    ("python3 skills/chutora/chutora.py guard off", "ask", "claude-settings"),
    ("python3 skills/route-setup/apply_settings.py --set-autocompact 153000", "ask", "claude-settings"),
]


class GuardTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        self.proj = self.home / "work" / "proj"
        (self.proj / ".git").mkdir(parents=True)
        (self.proj / ".git" / "HEAD").write_text("ref: refs/heads/feat/x\n")
        (self.proj / "claude-memory").mkdir()
        self.conf = self.home / ".claude" / "chutora"

    def run_hook(self, tool, inp, env=None, mode="default", tool_use_id="toolu_g1"):
        data = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": tool, "tool_input": inp,
                "tool_use_id": tool_use_id, "cwd": str(self.proj), "permission_mode": mode}
        e = dict(os.environ, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.proj), CHUTORA_LANG="zh")
        for k in ("CHUTORA_GUARD", "CHUTORA_TEST_UNSET_VAR"):
            e.pop(k, None)
        e.update(env or {})
        r = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(data), capture_output=True, text=True,
                           env=e, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None

    def bash(self, cmd, **kw):
        return self.run_hook("Bash", {"command": cmd}, **kw)

    def test_self_grant_text_uses_platform_entry_name(self):
        cmd = "python3 skills/chutora/chutora.py ok all auto"
        for env, want in ((dict(CLAUDE_CODE_ENTRYPOINT="remote_cowork", CLAUDE_PLUGIN_ROOT="/p"), "/chutora ok"),
                          (dict(CLAUDE_CODE_ENTRYPOINT="", CLAUDE_PLUGIN_ROOT="/p"), "/chutora:chutora ok"),
                          (dict(CLAUDE_CODE_ENTRYPOINT="", CLAUDE_PLUGIN_ROOT=""), "/chutora ok")):
            with self.subTest(env=env):
                out = self.bash(cmd, env=env)
                self.assertIn("self-grant", out["permissionDecisionReason"])
                self.assertIn(want, out["permissionDecisionReason"])
                self.assertNotIn("{HUB}", out["permissionDecisionReason"])

    def test_safe_commands_pass(self):
        for cmd in SAFE:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.bash(cmd))

    def test_dangerous_commands(self):
        for cmd, decision, rule in DANGER:
            with self.subTest(cmd=cmd):
                out = self.bash(cmd)
                self.assertIsNotNone(out, cmd)
                self.assertEqual(out["hookEventName"], "PreToolUse")
                self.assertEqual(out["permissionDecision"], decision)
                self.assertIn(f"[{rule}]", out["permissionDecisionReason"])

    def test_slim_wrapper_is_seen_through(self):
        """包在 tools/slim.py 裡的指令，跟直接執行一樣守。"""
        for cmd, rule in [
            ("python3 tools/slim.py -- rm -rf ~", "rm-catastrophe"),
            ("python3 /x/chutora/tools/slim.py --mode economy git push --force origin feat/x", "force-push"),
            ("/x/chutora/tools/slim.py 'cd web && git push --force origin feat/x'", "force-push"),
            ("python3 tools/slim.py --mode=quality 'npm test; rm -rf ~'", "rm-catastrophe"),
        ]:
            with self.subTest(cmd=cmd):
                out = self.bash(cmd)
                self.assertIsNotNone(out, cmd)
                self.assertIn(f"[{rule}]", out["permissionDecisionReason"])
        for cmd in ("python3 tools/slim.py npm test", "python3 tools/slim.py 'cd web && npm install'",
                    "npm test 2>&1 | python3 tools/slim.py", "python3 tools/slim.py --help", "python3 tools/slim.py"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.bash(cmd))

    def test_push_without_refspec_uses_current_branch(self):
        self.assertIsNone(self.bash("git push"))
        (self.proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        self.assertEqual(self.bash("git push")["permissionDecision"], "ask")
        self.assertEqual(self.bash("git push -u origin HEAD")["permissionDecision"], "ask")

    def test_file_tools(self):
        self.assertEqual(self.run_hook("Write", {"file_path": str(self.proj / ".env"), "content": "X=1"})["permissionDecision"], "ask")
        self.assertEqual(self.run_hook("Edit", {"file_path": str(self.home / ".claude" / "settings.json")})["permissionDecision"], "ask")
        self.assertEqual(self.run_hook("Write", {"file_path": str(self.conf / "always-ask")})["permissionDecision"], "ask")
        self.assertEqual(self.run_hook("Edit", {"file_path": str(self.proj / ".claude" / "settings.json")})["permissionDecision"], "ask")
        self.assertEqual(self.run_hook("Read", {"file_path": str(self.home / ".ssh" / "id_rsa")})["permissionDecision"], "ask")
        self.assertIsNone(self.run_hook("Read", {"file_path": str(self.home / ".claude" / "settings.json")}))
        self.assertIsNone(self.run_hook("Write", {"file_path": str(self.proj / "src" / "app.py")}))
        self.assertIsNone(self.run_hook("Edit", {"file_path": str(self.proj / ".env.example")}))
        self.assertIsNone(self.run_hook("Grep", {"pattern": "x"}))

    def test_switches(self):
        self.assertIsNone(self.bash("rm -rf ~", env={"CHUTORA_GUARD": "0"}))
        self.conf.mkdir(parents=True)
        (self.conf / "guard").write_text("off\n")
        self.assertIsNone(self.bash("git reset --hard"))

    def test_user_rules(self):
        self.conf.mkdir(parents=True)
        (self.conf / "always-ask").write_text(
            "# 我的規則\n!git-reset-hard\n\\bnpm publish\\b\ndeny: \\bheroku apps:destroy\\b\n([unclosed\n")
        self.assertIsNone(self.bash("git reset --hard"))
        self.assertEqual(self.bash("npm publish")["permissionDecision"], "ask")
        self.assertIn("npm publish", self.bash("npm publish")["permissionDecisionReason"])
        self.assertEqual(self.bash("heroku apps:destroy x")["permissionDecision"], "deny")
        self.assertIsNone(self.bash("npm test"))  # 壞掉的 regex 被略過，不影響其他規則
        self.assertEqual(self.bash("git push --force")["permissionDecision"], "ask")

    def test_reason_bilingual_and_bypass_note(self):
        zh = self.bash("git reset --hard", mode="bypassPermissions")["permissionDecisionReason"]
        self.assertIn("Chutora 守門", zh)
        self.assertIn("權限模式不會跳出確認", zh)
        en = self.bash("git reset --hard", env={"CHUTORA_LANG": "en"})["permissionDecisionReason"]
        self.assertIn("Chutora guard", en)
        self.assertNotIn("skips prompts", en)
        deny = self.bash("rm -rf ~", env={"CHUTORA_LANG": "en"})["permissionDecisionReason"]
        self.assertIn("blocked", deny)

    def test_change_log_written(self):
        self.bash("git reset --hard", tool_use_id="toolu_x1")
        self.bash("rm -rf ~", tool_use_id="toolu_x2")
        lines = [json.loads(x) for x in (self.proj / "claude-memory" / "changes.jsonl").read_text().splitlines()]
        self.assertEqual([x["action"] for x in lines], ["guard_ask", "guard_deny"])
        self.assertEqual(lines[0]["rules"], ["git-reset-hard"])
        self.assertTrue(lines[0]["notified"])
        self.assertIsNone(lines[0]["user_response"])
        self.assertEqual(lines[0]["tool_use_id"], "toolu_x1")
        pend = list((self.home / ".claude" / "chutora" / "projects").glob("*/guard-pending.json"))
        self.assertEqual(len(pend), 1)
        self.assertIn("toolu_x1", json.loads(pend[0].read_text()))

    def test_change_log_masks_secrets(self):
        self.bash("psql postgres://admin:hunter2pass@db/x -c 'DROP TABLE t'")
        text = (self.proj / "claude-memory" / "changes.jsonl").read_text()
        self.assertNotIn("hunter2pass", text)

    def test_bad_input_quiet(self):
        e = dict(os.environ, HOME=str(self.home))
        for raw in ("", "not json", "[]", json.dumps({"tool_name": "Bash", "tool_input": "x"})):
            r = subprocess.run([sys.executable, str(GUARD)], input=raw, capture_output=True, text=True, env=e, timeout=30)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "")

    def test_unterminated_quote_falls_back(self):
        self.assertEqual(self.bash("rm -rf / 'oops")["permissionDecision"], "deny")
        self.assertIsNone(self.bash("echo 'oops"))

    # ---------------------------------------------------------------- 略過權限模式：備份不了的改成直接擋
    def test_bypass_mode_denies_unrecoverable(self):
        cases = [
            ("git push --force origin feat/x", "force-push"),
            ("git push -f nowhere-remote-xyz feat/x", "force-push"),
            ("rm /etc/hosts", "rm-outside"),
            ("rm -rf ~/chutora-guard-test-missing", "rm-home"),
            ("psql -c \"DROP TABLE users\"", "sql-drop"),
            ("terraform destroy -auto-approve", "terraform-destroy"),
            ("kubectl delete pod web-1", "kubectl-delete"),
        ]
        for cmd, rule in cases:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(cmd)["permissionDecision"], "ask")  # 一般模式：照舊問
                out = self.bash(cmd, mode="bypassPermissions")
                self.assertEqual(out["permissionDecision"], "deny")
                self.assertIn(f"[{rule}]", out["permissionDecisionReason"])
                self.assertIn("略過權限模式", out["permissionDecisionReason"])
                self.assertIn("終端機", out["permissionDecisionReason"])
        en = self.bash("git push --force origin feat/x", mode="bypassPermissions", env={"CHUTORA_LANG": "en"})
        self.assertEqual(en["permissionDecision"], "deny")
        for s in ("bypass-permissions mode", "confirmation prompt may be skipped", "terminal", "turn off bypass"):
            self.assertIn(s, en["permissionDecisionReason"])

    def test_bypass_mode_leaves_other_rules_and_modes_alone(self):
        # 其他規則在略過權限模式仍是 ask
        for cmd in ("git reset --hard HEAD~1", "git clean -fd", "cat .env", "rm -rf .git", "git push origin main",
                    "rm -rf \"$CHUTORA_TEST_UNSET_VAR/\"", "echo '{}' > ~/.claude/settings.json"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(cmd, mode="bypassPermissions")["permissionDecision"], "ask")
        # 其他模式不變
        for mode in ("default", "plan", "acceptEdits", "auto", "dontAsk"):
            with self.subTest(mode=mode):
                self.assertEqual(self.bash("git push --force origin feat/x", mode=mode)["permissionDecision"], "ask")
        # 本來就 deny 的照舊 deny；一般指令照舊不攔
        self.assertEqual(self.bash("rm -rf ~", mode="bypassPermissions")["permissionDecision"], "deny")
        self.assertIsNone(self.bash("git push origin feat/x", mode="bypassPermissions"))
        out = self.bash("rm -rf node_modules", mode="bypassPermissions")  # 不攔；決策引擎只先建復原點、補一行通知
        self.assertTrue(out is None or "permissionDecision" not in out)

    def test_bypass_deny_logged(self):
        self.bash("git push --force origin feat/x", mode="bypassPermissions", tool_use_id="toolu_b1")
        lines = [json.loads(x) for x in (self.proj / "claude-memory" / "changes.jsonl").read_text().splitlines()]
        self.assertEqual(lines[-1]["action"], "guard_deny")
        self.assertEqual(lines[-1]["permission_mode"], "bypassPermissions")
        obs = [json.loads(x) for f in (self.home / ".claude" / "chutora" / "projects").glob("*/observations.jsonl")
               for x in f.read_text().splitlines()]
        self.assertTrue(obs[-1].get("bypass_deny"))
        self.assertFalse(list((self.home / ".claude" / "chutora" / "projects").glob("*/guard-pending.json")))

    # ---------------------------------------------------------------- route-setup 只問一次
    OWN = ROOT / "plugins" / "chutora" / "skills" / "route-setup" / "apply_settings.py"

    def test_route_setup_own_script_not_asked_again(self):
        own = str(self.OWN)
        for cmd in (f'python3 "{own}" --set-autocompact 153000',
                    f'python3 "{own}" --set-statusline "python3 ~/.claude/chutora/statusline/statusline.py"',
                    f'python3 "{own}" --status',
                    f'cd /tmp && python3 {own} --set-autocompact 153000'):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.bash(cmd))
                self.assertIsNone(self.bash(cmd, mode="bypassPermissions"))

    def test_route_setup_lookalikes_still_ask(self):
        own = str(self.OWN)
        fake = self.home / "evil" / "skills" / "route-setup" / "apply_settings.py"
        fake.parent.mkdir(parents=True)
        fake.write_text(self.OWN.read_text())
        (self.proj / "apply_settings.py").write_text("print(1)\n")
        for cmd in (f'python3 "{fake}" --set-autocompact 153000',             # 同名、不在 plugin 目錄
                    "python3 apply_settings.py --set-statusline x",            # 專案裡的同名腳本
                    "python3 skills/route-setup/apply_settings.py --set-autocompact 1",
                    f'python3 "{own}" --set-autocompact 1 > ~/.claude/settings.json',  # 同一行另外改設定
                    f'python3 "{own}" --set-autocompact 1 && cp x.json ~/.claude/settings.json',
                    "python3 -c \"open('$HOME/.claude/settings.json','w').write('{}')\"",
                    "sed -i 's/a/b/' ~/.claude/settings.json",
                    f'cp /tmp/x.py "{own}"'):                                  # 改寫 plugin 自己的腳本
            with self.subTest(cmd=cmd):
                out = self.bash(cmd)
                self.assertIsNotNone(out, cmd)
                self.assertEqual(out["permissionDecision"], "ask")
                self.assertIn("[claude-settings]", out["permissionDecisionReason"])
        for tool in ("Write", "Edit"):
            self.assertEqual(self.run_hook(tool, {"file_path": str(self.home / ".claude" / "settings.json")})["permissionDecision"], "ask")
            self.assertEqual(self.run_hook(tool, {"file_path": own})["permissionDecision"], "ask")


    # ---- Cowork：使用者電腦上的 shell（mcp__remote-devices__device_bash）
    def device(self, cmd, **kw):
        return self.run_hook("mcp__remote-devices__device_bash", {"command": cmd}, **kw)

    def test_device_shell_uses_device_paths(self):
        cases = {
            "ls $HOME/mnt/Chutora": None,
            "rm -rf $HOME/mnt/Chutora/build": None,
            "cd $HOME/mnt/Chutora && rm -rf node_modules": None,
            "rm -rf ~": "deny",
            "rm -rf $HOME/mnt/Chutora": "ask",
            "rm -rf $HOME/mnt": "ask",
            "rm -rf /Users/someone/Documents": "ask",
            "cd $HOME/mnt/Chutora && git push --force": "ask",
            "cd $HOME/mnt/Chutora && git reset --hard": "ask",
            "cat $HOME/mnt/Chutora/.env": "ask",
        }
        for cmd, want in cases.items():
            with self.subTest(cmd=cmd):
                out = self.device(cmd)
                self.assertEqual(out and out["permissionDecision"], want)

    def test_device_shell_find_exec_checked(self):
        cases = {
            "find ~/.claude -name settings.json -exec sed -i s/a/b/ {} \\;": "ask",
            "find ~/.claude/chutora -name '*.jsonl' -exec wc -l {} +": None,
        }
        for cmd, want in cases.items():
            with self.subTest(cmd=cmd):
                out = self.device(cmd)
                self.assertEqual(out and out["permissionDecision"], want)

    def test_find_exec_read_only_stays_non_read_only(self):
        sys.path.insert(0, str(GUARD.parent))
        import guard
        self.assertFalse(guard.read_only_find(["find", ".", "-exec", "wc", "-l", "{}", "+"]))
        subs = guard.find_exec_commands(["find", "/a", "-name", "x.json", "-exec", "cat", "{}", ";"])
        self.assertEqual(subs, [["cat", "/a/x.json"]])
        subs = guard.find_exec_commands(["find", "/a", "-name", "*.json", "-exec", "cat", "{}", ";"])
        self.assertEqual(subs, [["cat", "/a"]])

    def test_device_shell_project_dir_is_not_cloud_dir(self):
        # 雲端工作目錄的路徑對使用者電腦沒有意義：刪除它在 device_bash 上算專案外
        out = self.device("rm -rf /home/claude/src")
        self.assertEqual(out["permissionDecision"], "ask")

    def test_device_shell_bypass_denies(self):
        out = self.device("cd $HOME/mnt/Chutora && git push --force", mode="bypassPermissions")
        self.assertEqual(out["permissionDecision"], "deny")


class ParsingGapTests(unittest.TestCase):
    """大括號、cd 影響範圍、$'…'、單段出錯：在行程內呼叫 check_bash，指令只當字串。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=str(Path(__file__).parent))
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(os.path.realpath(tmp.name), "home")
        self.proj = os.path.join(self.home, "proj")
        os.makedirs(os.path.join(self.proj, "sub", "deep"))
        sys.path.insert(0, str(GUARD.parent))
        import guard
        self.guard = guard
        saved = guard.HOME
        guard.HOME = self.home
        self.addCleanup(setattr, guard, "HOME", saved)

    def rules(self, cmd):
        return {h[0] for h in self.guard.check_bash(cmd, {}, root=self.proj, cwd=self.proj)}

    def assertRules(self, want, cmds):
        for c in cmds:
            with self.subTest(cmd=c):
                self.assertEqual(self.rules(c), set(want))

    def test_braces(self):
        self.assertRules(["rm-catastrophe"], ["rm -rf {~,x}", "{rm,-rf,~}"])
        self.assertRules(["rm-project-root"], ["rm -rf {.git,b}", "rm -rf .{gi,x}{t,y}"])
        self.assertRules(["rm-home"], ["rm -rf a/{b,../../x}", "rm -rf {../x,y}"])
        self.assertRules(["rm-unresolved"], ["rm -rf a{1..100}", "rm " + "{a,b}" * 7, "rm -rf {1..999999999}"])
        self.assertRules([], ["rm -rf {build,dist}", "rm -rf '{~,x}'", "git commit -m '{a,b}'", "echo {1..100}"])

    def test_cd_scope(self):
        self.assertRules(["rm-home"], [
            "cd nodir; rm -rf ../x", "(cd sub); rm -rf ../x", "(cd sub && ls); rm -rf ../x", "cd sub | cat; rm -rf ../x",
            "echo $(cd sub); rm -rf ../x", "sh -c 'cd sub'; rm -rf ../x", "cd sub || rm -rf ../x", "cd sub & rm -rf ../x",
            "cd sub && (cd deep) && rm -rf ../../x", "cd sub || sh -c 'rm -rf ../x'"])
        self.assertRules([], [
            "cd sub && rm -rf ../x", "cd sub; rm -rf ../x", "cd -- sub; rm -rf ../x", "(cd sub && rm -rf ../x)",
            "cd sub || exit 1; rm -rf ../x", "cd sub &&\nrm -rf ../x", "mkdir -p newd; cd newd; rm -rf ../x",
            "eval 'cd sub'; rm -rf ../x", "case a in a) echo;; esac; rm -rf build"])
        self.assertRules(["rm-unresolved"], ["cd -; rm -rf x", "".join("cd n%d; " % i for i in range(9)) + "rm -rf x"])

    def test_ansi_c_quotes(self):
        self.assertRules(["rm-catastrophe"], ["echo $'\\'' ; rm -rf ~ #'", "rm -rf $'\\x2f'", "rm -rf $'\\057'"])
        self.assertRules([], ["echo $'a\\'b' && rm -rf build"])

    def test_one_failing_check_keeps_the_rest(self):
        def boom(*_a):
            raise RuntimeError("x")
        saved = self.guard.check_git
        self.guard.check_git = boom
        self.addCleanup(setattr, self.guard, "check_git", saved)
        self.assertEqual(self.rules("rm -rf ~; git push"), {"rm-catastrophe", "check-error"})
        self.guard.check_git = saved
        bad = os.path.join(self.proj, "bad", ".git")
        os.makedirs(bad)
        with open(os.path.join(bad, "HEAD"), "wb") as f:
            f.write(b"\xff\xfe")
        self.assertIn("rm-catastrophe", self.rules("rm -rf ~; git -C bad push"))
        self.assertIn("rm-catastrophe", self.rules("rm -rf ~; rm 'a\x00'"))

    # ---- 外層語法、內嵌腳本、大小寫、縮寫
    def test_outer_syntax(self):
        self.assertRules(["rm-catastrophe"], [
            "{ rm -rf ~; }", "! rm -rf ~", "if true; then rm -rf ~; fi", "while true; do rm -rf ~; done",
            "until false; do rm -rf ~; done", "if a; then b; elif c; then rm -rf ~; else d; fi"])
        self.assertRules([], ["! grep -q x a.txt && rm -rf build", "if [ -d build ]; then rm -rf build; fi"])

    def test_cd_in_blocks(self):
        self.assertRules(["rm-home"], [
            "if false; then cd sub; fi; rm -rf ../x", "if true; then cd sub; else rm -rf ../x; fi",
            "for i in 1; do cd sub; done; rm -rf ../x", "while false; do cd sub; done; rm -rf ../x",
            "case a in b) cd sub;; esac; rm -rf ../x", "if ! cd sub; then rm -rf ../x; fi",
            "{ cd nodir; }; rm -rf ../x", "(cd sub; { ls; }); rm -rf ../x"])
        self.assertRules([], ["{ cd sub; }; rm -rf ../x", "if true; then cd sub && rm -rf ../x; fi"])

    def test_popd(self):
        self.assertRules(["rm-home"], ["pushd sub; popd; rm -rf ../x", "pushd sub && ls && popd && rm -rf ../x"])
        self.assertRules([], ["pushd sub; rm -rf ../x; popd", "popd; rm -rf build"])

    def test_for_values(self):
        self.assertRules(["rm-catastrophe"], [
            "for d in ~ x; do rm -rf $d; done", "for d in ~/*; do rm -rf \"$d\"; done",
            "for a in x; do for b in ~; do rm -rf ${b}; done; done"])
        self.assertRules(["rm-home"], ["for d in ../x; do rm -rf $d; done"])
        self.assertRules(["rm-catastrophe"], ["for f in ../*; do rm -rf $f; done"])
        self.assertRules(["rm-unresolved"], ["for d in $(ls); do rm -rf $d; done", "d=build; for d in $X; do rm -rf $d; done",
                                             "for i in {1..30}; do rm -rf $i; done"])
        self.assertRules([], ["for d in */; do rm -rf \"$d\"; done", "for d in build dist; do rm -rf \"$d/out\"; done",
                              "for i in {1..30}; do echo $i; done", "for f in *.py; do wc -l $f; done"])

    def test_for_hidden_glob(self):
        # 隱藏檔的萬用字元可能對到 .git 或 ..：一定要問，單行、多行都一樣
        for w in (".*", ".g*", ".gi?", ".GIT*", ".[a-z]*", ".[!.]*", ".[[:alpha:]]*", ".?", "./.*", "sub/.*", "x .g*"):
            self.assertRules(["rm-unresolved"], [
                f"for f in {w}; do rm -rf $f; done", f"for f in {w}\ndo\n  [ -e $f ] && rm -r \"$f\"\ndone"])
        # 專案外的照原路徑判斷，不能因此降成只是詢問
        self.assertRules(["rm-catastrophe"], [f"for f in {w}; do rm -rf $f; done" for w in ("~/.*", "/.*", "../.*", "~/.c*")])
        self.assertRules([], [f"for f in {w}; do rm -rf $f; done" for w in ("*", "./*", "sub/*", ".cache*", ".*.swp")])
        self.assertRules([], ["for f in .*; do echo $f; done", "for f in .g*; do ls -d $f; done"])

    def test_embedded_scripts(self):
        self.assertRules(["rm-catastrophe"], [
            "bash <<'E'\nrm -rf ~\nE", "bash <<EOF\nrm -rf ~\nEOF", "bash <<< 'rm -rf ~'", "echo 'rm -rf ~' | sh",
            "printf 'rm -rf ~' | bash", "printf '%s\\n' 'rm -rf ~' | sh", "cat <<'E' | sh\nrm -rf ~\nE",
            "echo 'rm -rf ~' | sudo bash -s", "bash -o pipefail <<E\nrm -rf ~\nE"])
        self.assertRules(["check-error"], ["bash <<E\necho 'x\nE"])
        self.assertRules([], [
            "echo 'rm -rf ~' | cat", "bash run.sh <<'E'\nrm -rf ~\nE", "python3 - <<'E'\nprint('rm -rf ~')\nE",
            "cat > x.sh <<'E'\nrm -rf ~\nE", "echo 'rm -rf ~' | bash run.sh", "echo 'ls' | sh", "bash <<'E'\nnpm test\nE",
            "bash <<'E'\ncd sub\nE\nrm -rf build", "git commit -m 'echo rm -rf ~ | sh'"])
        self.assertRules(["rm-home"], ["bash <<'E'\ncd sub\nE\nrm -rf ../x"])

    def test_case_and_abbreviations(self):
        self.assertRules(["rm-catastrophe"], ["RM -rf ~", "SUDO Rm -rf ~", "rm --recurs ~"])
        self.assertRules(["rm-project-root"], ["rm -rf .GIT"])
        self.assertRules(["force-push"], ["git push --forc origin dev", "GIT push --force origin dev"])
        self.assertRules(["force-push", "push-main"], ["git push --mirr origin", "git push --mir origin"])
        self.assertRules(["git-reset-hard"], ["git reset --har", "git reset --ha"])
        self.assertRules(["git-clean"], ["git clean --forc -d", "git -c clean.requireForce=false clean -d"])
        self.assertRules([], ["git push --follow-tags origin feat/x", "git push --force-if-includes origin feat/x",
                              "git reset --soft HEAD~1", "git -c clean.requireForce=false clean -nd", "git clean -d"])

    def test_tilde_user(self):
        self.assertTrue(self.rules("rm -rf ~root"))
        self.assertRules(["rm-unresolved"], ["rm -rf ~no_such_user_zz/x"])
        self.assertRules([], ["rm -f a~", "rm -f x/~root"])

    def test_settings_symlinks_and_projects(self):
        claude = os.path.join(self.home, ".claude")
        os.makedirs(claude)
        with open(os.path.join(claude, "settings.json"), "w") as f:
            f.write("{}")
        os.symlink(os.path.join(claude, "settings.json"), os.path.join(self.proj, "conf.json"))
        os.symlink(claude, os.path.join(self.proj, "cdir"))
        self.assertRules(["claude-settings"], [
            "echo x > conf.json", "cp y cdir/settings.json", "echo x > ~/.CLAUDE/settings.json",
            "cp -r evil/ ~/.claude/chutora/projects/abc/"])
        self.assertRules([], ["cat conf.json", "ls ~/.claude/chutora/projects", "cat ~/.claude/chutora/projects/a/x"])
        for path, want in ((self.proj + "/conf.json", True), (self.proj + "/cdir/settings.json", True),
                           (claude + "/Settings.json", True), (claude + "/chutora/projects/a/manifest.json", True),
                           (self.proj + "/a.txt", False), (claude + "/notes.md", False)):
            with self.subTest(path=path):
                self.assertEqual(self.guard.settings_target(path, self.proj), want)

    def test_secret_globs(self):
        self.assertRules(["secret-file"], ["cat .en?", "cat .en*", "cat .{env,x}", "cat *.pem", "cat ~/.ssh/id_*",
                                           "cat < .en[v]"])
        self.assertRules([], ["ls -la .*", "cat *.json", "ls .git*", "cat .env.example", "ls *", "cat {a,b}.txt",
                              "echo '*.pem' >> .gitignore", "find . -name '*.key'", "grep -r x --exclude=*.pem ."])


if __name__ == "__main__":
    unittest.main()
