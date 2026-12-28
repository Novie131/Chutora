import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "spec_clear.py"

OPUS = "claude-opus-5-6"
SONNET = "claude-sonnet-5-6"
NO_CHMOD = not hasattr(os, "geteuid") or os.geteuid() == 0


def usage(input_tokens=2, cache_read=149000, cache_creation=998):
    """預設合計 150,000，超過 13 萬門檻。"""
    return {"input_tokens": input_tokens, "cache_read_input_tokens": cache_read,
            "cache_creation_input_tokens": cache_creation}


def assistant(model=OPUS, sidechain=False, used=usage()):
    message = {"model": model}
    if used is not None:
        message["usage"] = used
    return {"type": "assistant", "isSidechain": sidechain, "message": message}


class SpecClearTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.memory = self.project / "claude-memory"
        self.briefs = self.memory / "briefs"
        self.briefs.mkdir(parents=True)
        self.state = self.memory / ".spec-clear-state.json"
        self.long = self.transcript(assistant(), name="long.jsonl")

    def transcript(self, *rows, name="t.jsonl"):
        path = self.project / name
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return str(path)

    def brief(self, status, name="spec.md", body=""):
        path = self.briefs / name
        path.write_text("# 標題\n\n狀態：{}\n{}".format(status, body), encoding="utf-8")
        return path

    def run_hook(self, payload=None, env_extra=None, **fields):
        if payload is None:
            data = {"hook_event_name": "PostToolUse", "tool_name": "Write", "model": OPUS,
                    "transcript_path": self.long}
            data.update(fields)
            payload = json.dumps({k: v for k, v in data.items() if v is not None},
                                 ensure_ascii=False)
        env = os.environ.copy()
        env["CLAUDE_PROJECT_DIR"] = str(self.project)
        env.update(env_extra or {})
        result = subprocess.run([sys.executable, str(SCRIPT)], input=payload.encode("utf-8"),
                                capture_output=True, env=env, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        return result.stdout.decode("utf-8")

    def reminded(self, **kwargs):
        """有提醒就回傳 additionalContext，沒有輸出回傳 None。"""
        out = self.run_hook(**kwargs)
        if not out:
            return None
        spec = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PostToolUse")
        return spec["additionalContext"]

    def known(self):
        return json.loads(self.state.read_text(encoding="utf-8"))["final"]

    def baseline(self):
        """先跑一次建立狀態檔，之後新定案的才會提醒。"""
        self.assertIsNone(self.reminded())

    # --- 狀態行 ---

    def test_final_reminds(self):
        for status in ("定案", "**定案**", "**定案**（使用者回「定案派工」）", "定案，縮小版"):
            with self.subTest(status=status):
                path = self.brief("草稿")
                self.assertIsNone(self.reminded())
                self.brief(status)
                text = self.reminded()
                self.assertIsNotNone(text)
                for part in (str(path), "handoff.md", "mcp__ccd_session_mgmt__clear_session",
                             '"self"', "背景指令", "子 agent", "等使用者回答"):
                    self.assertIn(part, text)

    def test_not_final_is_silent(self):
        self.baseline()
        for status in ("尚未定案", "**尚未定案**", "待定案", "草稿", "已列出，等使用者同意"):
            with self.subTest(status=status):
                self.brief(status)
                self.assertIsNone(self.reminded())

    def test_status_must_start_the_line(self):
        self.baseline()
        self.brief("草稿", body="- 規則：`狀態：定案`\n")
        self.assertIsNone(self.reminded())

    def test_byte_order_mark_and_crlf(self):
        self.baseline()
        (self.briefs / "win.md").write_bytes("\ufeff狀態：定案\r\n".encode("utf-8"))
        self.assertIsNotNone(self.reminded())

    # --- 提醒時機 ---

    def test_first_run_only_records(self):
        self.brief("**定案**", "a.md")
        self.brief("定案", "b.md")
        self.brief("草稿", "c.md")
        self.assertIsNone(self.reminded())
        self.assertEqual(self.known(), ["a.md", "b.md"])
        self.assertIsNone(self.reminded())

    def test_first_run_with_no_final_spec(self):
        self.baseline()
        self.assertEqual(self.known(), [])
        self.brief("定案")
        self.assertIsNotNone(self.reminded())

    def test_change_made_by_bash_reminds(self):
        self.brief("草稿")
        self.baseline()
        self.brief("**定案**")
        self.assertIsNotNone(self.reminded(tool_name="Bash",
                                           tool_input={"command": "sed -i '' ... spec.md"}))

    def test_reminds_only_once(self):
        self.baseline()
        self.brief("定案")
        self.assertIsNotNone(self.reminded())
        self.assertIsNone(self.reminded())
        self.brief("定案", body="補一段內容\n")
        self.assertIsNone(self.reminded())

    def test_only_new_spec_is_listed(self):
        self.brief("定案", "old.md")
        self.baseline()
        self.brief("定案", "new.md")
        text = self.reminded()
        self.assertIn("new.md", text)
        self.assertNotIn("old.md", text)

    def test_back_to_draft_then_final_reminds_again(self):
        self.baseline()
        self.brief("定案")
        self.assertIsNotNone(self.reminded())
        self.brief("草稿")
        self.assertIsNone(self.reminded())
        self.assertEqual(self.known(), [])
        self.brief("定案")
        self.assertIsNotNone(self.reminded())

    # --- 只限主對話 ---

    def test_sonnet_records_without_reminding(self):
        self.baseline()
        self.brief("定案")
        self.assertIsNone(self.reminded(model=SONNET))
        self.assertEqual(self.known(), ["spec.md"])
        self.assertIsNone(self.reminded())

    def test_subagent_neither_reminds_nor_records(self):
        self.assertIsNone(self.reminded(agent_id="a1"))
        self.assertFalse(self.state.exists())
        self.baseline()
        self.brief("定案")
        self.assertIsNone(self.reminded(agent_id="a1", agent_type="chutora:worker"))
        self.assertEqual(self.known(), [])
        self.assertIsNotNone(self.reminded())

    def check_transcript(self, expected, rows, model=None):
        self.brief("草稿")
        self.assertIsNone(self.reminded())
        self.brief("定案")
        text = self.reminded(model=model, transcript_path=self.transcript(*rows))
        self.assertEqual(text is not None, expected)

    def test_model_from_transcript_opus(self):
        self.check_transcript(True, [assistant(SONNET), assistant(OPUS),
                                     assistant(SONNET, sidechain=True),
                                     assistant("<synthetic>", used=usage(0, 0, 0)),
                                     {"type": "user", "message": {"content": "hi"}}])

    def test_model_from_transcript_sonnet(self):
        self.check_transcript(False, [assistant(OPUS), assistant(SONNET)])

    def test_input_model_wins_over_transcript(self):
        self.check_transcript(False, [assistant(OPUS)], model=SONNET)
        self.check_transcript(True, [assistant(SONNET)], model=OPUS)

    def test_unknown_model_is_silent(self):
        self.baseline()
        self.brief("定案")
        self.assertIsNone(self.reminded(model=None, transcript_path=str(self.project / "nope")))

    # --- 長度門檻 ---

    def check_length(self, expected, *rows, **fields):
        """改回草稿再定案，看這份 transcript 會不會提醒。輸入預設帶 model。"""
        self.brief("草稿")
        self.assertIsNone(self.reminded())
        self.brief("定案")
        fields.setdefault("transcript_path", self.transcript(*rows))
        self.assertEqual(self.reminded(**fields) is not None, expected)

    def test_threshold_adds_all_three_counts(self):
        self.check_length(False, assistant(used=usage(40000, 50000, 39999)))
        self.check_length(True, assistant(used=usage(40000, 50000, 40000)))

    def test_missing_counts_are_zero(self):
        self.check_length(True, assistant(used={"cache_read_input_tokens": 130000}))
        self.check_length(False, assistant(used={"cache_read_input_tokens": 129999,
                                                 "input_tokens": None}))

    def test_length_from_transcript_when_input_has_no_model(self):
        self.check_length(True, assistant(), model=None)
        self.check_length(False, assistant(used=usage(2, 100000, 998)), model=None)

    def test_only_last_call_counts(self):
        self.check_length(False, assistant(), assistant(used=usage(2, 20000, 998)))

    def test_sidechain_length_is_ignored(self):
        short = assistant(used=usage(2, 20000, 998))
        self.check_length(False, short, assistant(sidechain=True))
        self.check_length(False, assistant(sidechain=True))

    def test_unreadable_length_is_silent(self):
        for used in (None, {}, "x", [1], {"input_tokens": "x"}, {"input_tokens": float("inf")}):
            with self.subTest(used=used):
                self.check_length(False, assistant(), assistant(used=used))
        broken = self.project / "broken.jsonl"
        broken.write_bytes(b"\xff{not json\n[1]\n\"x\"\n")
        for path in (None, str(self.project / "nope"), str(self.project), str(broken), 5):
            with self.subTest(path=path):
                self.check_length(False, transcript_path=path)

    def test_short_conversation_is_recorded_and_never_reminded_later(self):
        self.baseline()
        self.brief("定案")
        short = self.transcript(assistant(used=usage(2, 20000, 998)))
        self.assertIsNone(self.reminded(transcript_path=short))
        self.assertEqual(self.known(), ["spec.md"])
        self.assertIsNone(self.reminded())
        self.brief("定案", body="補一段內容\n")
        self.assertIsNone(self.reminded())

    # --- 壞掉的輸入與環境 ---

    def test_bad_input_is_silent(self):
        self.brief("定案")
        for payload in ("", "not json", "[1, 2]", "null", '"x"', '{"cwd": 5}'):
            with self.subTest(payload=payload):
                self.assertEqual(self.run_hook(payload=payload), "")

    def test_bad_state_file_is_rebuilt_silently(self):
        for content in ("", "{", "[]", "null", '{"final": "a"}', '{"final": [1]}', "{}",
                        '{"rule": 2, "final": "a"}', '{"rule": 2, "final": [1]}', '{"rule": 2}'):
            with self.subTest(content=content):
                self.brief("定案", "a.md")
                self.state.write_text(content, encoding="utf-8")
                self.assertIsNone(self.reminded())
                self.assertEqual(self.known(), ["a.md"])

    def test_no_briefs_folder_creates_nothing(self):
        self.briefs.rmdir()
        self.assertIsNone(self.reminded())
        self.assertFalse(self.state.exists())

    def test_cwd_used_without_project_dir(self):
        env = {"CLAUDE_PROJECT_DIR": ""}
        self.assertIsNone(self.reminded(env_extra=env, cwd=str(self.project)))
        self.brief("定案")
        self.assertIsNotNone(self.reminded(env_extra=env, cwd=str(self.project)))

    def test_output_survives_ascii_locale(self):
        self.baseline()
        self.brief("定案")
        self.assertIn("清空提醒", self.reminded(env_extra={"PYTHONIOENCODING": "ascii"}))

    @unittest.skipIf(NO_CHMOD, "需要非 root 的 POSIX 權限")
    def test_unwritable_state_does_not_remind(self):
        self.baseline()
        self.brief("定案")
        self.memory.chmod(0o500)
        self.addCleanup(self.memory.chmod, 0o700)
        self.assertIsNone(self.reminded())
        self.assertIsNone(self.reminded())

    @unittest.skipIf(NO_CHMOD, "需要非 root 的 POSIX 權限")
    def test_unreadable_spec_keeps_its_record(self):
        path = self.brief("定案")
        self.baseline()
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        self.assertIsNone(self.reminded())
        path.chmod(0o600)
        self.assertIsNone(self.reminded())

    # --- Spec 標題 ---

    def check_content(self, expected, content):
        """寫一份新檔看會不會提醒，看完刪掉並更新狀態。"""
        path = self.briefs / "case.md"
        path.write_bytes(content.encode("utf-8"))
        self.assertEqual(self.reminded() is not None, expected)
        path.unlink()
        self.assertIsNone(self.reminded())

    def test_spec_title_counts_as_final(self):
        self.baseline()
        for content in ("# Spec：加功能\n\n內容\n",
                        "# Spec 定案後自動清空\n",
                        "# Spec定案就清空\n",
                        "# spec: lower case\n",
                        "# SPEC\n",
                        "\n  \n# Spec：第一行前有空行\n",
                        "\ufeff# Spec：BOM 與 CRLF\r\n\r\n內容\r\n",
                        "# Spec：x\n狀態：2026-12-27 定案，交給 worker\n",
                        "# Spec：x\n狀態：**定案**\n",
                        "# Spec：x\n狀態：2026-12-27 定案\n狀態：草稿\n",
                        "# Brief\n狀態：定案\n"):
            with self.subTest(content=content):
                self.check_content(True, content)

    def test_spec_title_with_open_status_is_not_final(self):
        self.baseline()
        for status in ("草稿", "尚未定案", "**尚未定案**", "待定案", "還沒定案",
                       "已列出，等使用者同意", "尚未定案（等使用者回「定案」）"):
            for content in ("# Spec：x\n狀態：{}\n".format(status),
                            "\ufeff# Spec：x\r\n狀態：{}\r\n".format(status)):
                with self.subTest(content=content):
                    self.check_content(False, content)

    def test_other_titles_are_not_final(self):
        self.baseline()
        for content in ("# Specification\n", "# Spec2\n", "# Spec_old\n", "## Spec：兩個井號\n",
                        "# 成績\n", "# Brief\n", "> 已過時\n# Spec：x\n",
                        "說明\n# Spec：不在第一行\n", "# 舊 Spec\n", "", "\n\n",
                        "# 成績\n狀態：2026-12-27 定案\n"):
            with self.subTest(content=content):
                self.check_content(False, content)

    # --- 規則版本 ---

    def test_old_state_is_upgraded_silently(self):
        (self.briefs / "old.md").write_text("# Spec：舊的\n狀態：2026-12-27 定案\n",
                                            encoding="utf-8")
        self.state.write_text('{"final": []}', encoding="utf-8")
        self.assertIsNone(self.reminded())
        self.assertEqual(json.loads(self.state.read_text(encoding="utf-8")),
                         {"rule": 2, "final": ["old.md"]})
        (self.briefs / "new.md").write_text("# Spec：新的\n", encoding="utf-8")
        text = self.reminded()
        self.assertIn("new.md", text)
        self.assertNotIn("old.md", text)

    def test_other_rule_version_only_records(self):
        self.brief("定案")
        for content in ('{"rule": 1, "final": []}', '{"rule": "2", "final": []}',
                        '{"rule": 3, "final": []}'):
            with self.subTest(content=content):
                self.state.write_text(content, encoding="utf-8")
                self.assertIsNone(self.reminded())
                self.assertEqual(self.known(), ["spec.md"])

    # --- PR 合併 ---

    def merged(self, command="gh pr merge 5 --merge && gh pr view 5 --json state",
               stdout='{"state":"MERGED"}\n', **fields):
        fields.setdefault("tool_name", "Bash")
        fields.setdefault("tool_input", {"command": command})
        fields.setdefault("tool_response", {"stdout": stdout, "stderr": "", "interrupted": False})
        return self.reminded(**fields)

    def test_merge_in_command_position_reminds(self):
        view = "gh pr view 5 --json state"
        for command in ("gh pr merge 5",
                        "  gh pr merge 5",
                        "git push; gh pr merge 5",
                        "git push && gh pr merge 5",
                        "false || gh pr merge 5",
                        "(gh pr merge 5)",
                        "{ gh pr merge 5; }",
                        "if true; then gh pr merge 5; fi",
                        "for n in 5; do gh pr merge $n; done",
                        "if false; then :; else gh pr merge 5; fi",
                        "git status\ngh pr merge 5 --merge\n" + view,
                        "git push && \\\n  gh pr merge 5",
                        "# it's ready\ngh pr merge 5\necho 'ok'",
                        'gh pr merge 5 --body "修好了" && ' + view):
            with self.subTest(command=command):
                self.assertIsNotNone(self.merged(command))

    def test_merge_text_elsewhere_is_silent(self):
        for command in ('echo "gh pr merge 5"',
                        "echo gh pr merge 5",
                        "grep 'gh pr merge' notes.md",
                        'echo "先 push; gh pr merge 5"',
                        "grep -E 'a|gh pr merge' notes.md",
                        'echo "第一行\ngh pr merge 5"',
                        "echo 'say \"hi\"; gh pr merge 5'",
                        "ls # 之後; gh pr merge 5",
                        "echo \\; gh pr merge 5",
                        "echo then-gh pr merge 5",
                        "gh pr view 5 --json state",
                        "gh pr merged"):
            with self.subTest(command=command):
                self.assertIsNone(self.merged(command))

    def test_merge_needs_merged_in_stdout(self):
        for stdout in ("", '{"state":"OPEN"}', "merged", "Merged", "UNMERGED", "MERGEDAT"):
            with self.subTest(stdout=stdout):
                self.assertIsNone(self.merged(stdout=stdout))
        self.assertIsNone(self.merged(tool_response={"stdout": "", "stderr": "MERGED"}))

    def test_merge_only_from_bash(self):
        for tool in ("Write", "Read", None):
            with self.subTest(tool=tool):
                self.assertIsNone(self.merged(tool_name=tool))

    def test_merge_shares_main_conversation_limits(self):
        self.assertIsNone(self.merged(model=SONNET))
        self.assertIsNone(self.merged(agent_id="a1"))
        short = self.transcript(assistant(used=usage(0, 129999, 0)))
        self.assertIsNone(self.merged(transcript_path=short))
        self.assertIsNotNone(self.merged(transcript_path=self.transcript(
            assistant(used=usage(0, 130000, 0)))))

    def test_merge_bad_fields_are_silent(self):
        for name in ("tool_input", "tool_response"):
            for value in ("gh pr merge 5 MERGED", ["gh pr merge"], 5, {}):
                with self.subTest(name=name, value=value):
                    self.assertIsNone(self.merged(**{name: value}))
        for value in (None, 5, ["gh pr merge 5"], {"a": 1}):
            with self.subTest(value=value):
                self.assertIsNone(self.merged(tool_input={"command": value}))
                self.assertIsNone(self.merged(tool_response={"stdout": value}))

    def test_merge_reminds_without_briefs_folder(self):
        self.briefs.rmdir()
        self.assertIsNotNone(self.merged())
        self.assertFalse(self.state.exists())

    @unittest.skipIf(NO_CHMOD, "需要非 root 的 POSIX 權限")
    def test_merge_reminds_with_unwritable_state(self):
        self.baseline()
        self.brief("定案")
        self.memory.chmod(0o500)
        self.addCleanup(self.memory.chmod, 0o700)
        text = self.merged()
        self.assertIn("PR 剛合併", text)
        self.assertNotIn("Spec 剛定案", text)

    # --- 提醒文字 ---

    def check_text(self, text, spec, merge):
        self.assertTrue(text.startswith("spec_clear 清空提醒："), text)
        first = text.splitlines()[0]
        path = str(self.briefs / "spec.md")
        self.assertEqual("Spec 剛定案：" + path in first, spec)
        self.assertEqual("PR 剛合併" in first, merge)
        self.assertEqual("寫上這份 Spec 的路徑" in text, spec)
        self.assertEqual(path in text, spec)
        self.assertEqual("沒有真的合併，就忽略這則提醒" in text, merge)
        for part in ("\n1. ", "handoff.md", "\n2. 把這一輪的結論講完。", "\n3. ",
                     "mcp__ccd_session_mgmt__clear_session", "還有背景指令"):
            self.assertIn(part, text)

    def test_text_for_merge_only(self):
        self.brief("定案")
        self.baseline()
        self.check_text(self.merged(), spec=False, merge=True)

    def test_text_for_spec_only(self):
        self.baseline()
        self.brief("定案")
        self.check_text(self.reminded(), spec=True, merge=False)

    def test_text_for_both(self):
        self.baseline()
        self.brief("定案")
        self.check_text(self.merged(), spec=True, merge=True)


if __name__ == "__main__":
    unittest.main()
