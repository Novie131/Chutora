#!/usr/bin/env python3
"""收工檢查：AI 開工時填四格（舊值、原有測試、目標、驗不了的），收工時程式照單核對。

用法：python3 tools/check.py <hook|open|ignore|give-up|log>
  hook                                   讀 Claude Code hook 的 JSON（UserPromptSubmit、PostToolUse、Stop）
  open --session ID                      從標準輸入讀填單 JSON
  ignore --session ID 檔案:行號 --reason 理由   標記掃描列出的某行無關
  give-up --session ID                   放棄這件事，清掉起點
  log                                    看紀錄與去留門檻
狀態與紀錄放在 ~/.claude/chutora/check（可用 CHUTORA_CHECK_DIR 改）。

結束碼：0 正常；1 被退回或做不到（原因寫在 stderr）；2 用法錯誤。
hook 只有在要退回給 AI 時才回 2，檢查程式自己出錯一律回 0，不擋人。
只用標準庫，3.8 起可用。
"""
import contextlib
import json
import os
import re
import shlex
import sys
import time

import check_form
import check_olds
import check_stop
from check_form import NONE, covers, form_usage, mentioned_olds, parse
from check_run import (GREEN, NONE_FOUND, RED, UNKNOWN, Bad, Snapshot, detect, head, is_ignored, is_unittest_discover,
                       line_key, materialized, one_file, probe_tree, run_goal, run_tests, scan, short_list, start_folder,
                       toplevel, tree_files, tree_of, unfit)
from check_state import Store, new_case, records

INVOKE = "python3 " + shlex.quote(os.path.realpath(__file__))
USAGE = __doc__.split("\n\n")[1]
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# 這幾種開頭是 App 自己塞進來的通知，不是使用者打的字
SYNTHETIC = ("<task-notification", "<agent-message", "<side-sessions-event", "<cross-session-message",
             "<ci-monitor-event")
GIVE_UP = ("算了", "算了吧", "不做了", "算了不做了", "算了，不做了", "算了，不用了", "算了,不做了")


# ---- hook ----

def hook():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("不是 JSON 物件")
    except (OSError, ValueError):
        emit({"systemMessage": "無法確認｜chutora check：讀不懂 hook 傳來的資料"})
        return 0
    try:
        return handle(data)
    except Exception:  # 檢查程式自己出錯不能擋住使用者收工
        emit({"systemMessage": "無法確認｜chutora check：檢查程式自己出錯"})
        return 0


def emit(out):
    print(json.dumps(out, ensure_ascii=False))


def handle(data):
    session_id, event = data.get("session_id"), data.get("hook_event_name")
    if not isinstance(session_id, str) or not session_id:
        return 0
    store = Store(session_id)
    if event == "UserPromptSubmit":
        out = prompt_submitted(store, data)
        if out:
            emit(out)
    elif event == "PostToolUse":
        tool_used(store, data)
    elif event == "Stop":
        kind, text = check_stop.stop(store, data, INVOKE)
        if kind == "message":
            emit({"systemMessage": text})
        elif kind == "bounce":
            print(text, file=sys.stderr)
            return 2
    return 0


def prompt_submitted(store, data):
    session, broken = store.load()
    out = {}
    if broken:
        out["systemMessage"] = "無法確認｜chutora check：" + broken
    prompt = data.get("prompt")
    prompt = prompt if isinstance(prompt, str) else ""
    case = session["case"]
    unresolved = case is not None and (case["form"] is not None or case["failed"])
    if unresolved and prompt.strip().rstrip("。！!.~～ ") in GIVE_UP:
        try:
            return {"systemMessage": "chutora check：" + give_up(store)}
        except Bad as e:
            return {"systemMessage": "chutora check：{}".format(e)}

    typed = not prompt.lstrip().startswith(SYNTHETIC)
    if typed:
        session["turn"] += 1
    session["unavailable"] = None
    here, error = where(data.get("cwd"))
    kept = case is not None and (case["form"] is not None or case["failed"] or error or here == case["repo"])
    if not kept:
        case = None
        if error:
            session["unavailable"] = error
        else:
            try:
                case = started(session, here)
            except Bad as e:
                session["unavailable"] = str(e)
        store.clear_edited()
        session["case"] = case

    context = None
    if case is not None and typed:
        if prompt.strip():
            case["prompts"] = (case["prompts"] + [prompt])[-20:]
        quoted = shlex.quote(store.id)
        if session["told"]:
            context = "[chutora check] 要改檔先填單（純問答不用）：{} open --session {}".format(INVOKE, quoted)
        else:
            context = ("[chutora check] 收工時程式會照你的填單核對。要改檔之前先填單（純問答不用）：\n{}\n"
                       "填完把四格簡短列給使用者看，不用等回覆就動工。使用者說這件事不做了，執行 {} give-up --session {}"
                       ).format(form_usage(store.id, INVOKE), INVOKE, quoted)
        if case["failed"]:
            context += "\n上次收工結果是「未通過」，剩下：" + case["remaining"]
        elif case["form"] is not None:
            context += "\n有一張單還沒結案：同一件事就照舊做，換了事情就重新填單。"
        session["told"] = True
    try:
        store.save(session)
    except Bad as e:
        return {"systemMessage": "無法確認｜chutora check：{}".format(e)}
    if context:
        out["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit", "additionalContext": context}
    return out


def where(cwd):
    """回傳 (git 專案根目錄, None) 或 (None, 原因)。"""
    try:
        return toplevel(cwd if isinstance(cwd, str) else ""), None
    except Bad as e:
        return None, str(e)


def started(session, repo):
    """記起點：之後的改動都跟這棵 tree 比。"""
    case = new_case(session)
    case.update(repo=repo, base_tree=tree_of(repo), base_head=head(repo))
    return case


def tool_used(store, data):
    """只記「這一輪有沒有用編輯工具改過專案裡的檔」。"""
    tool_input = data.get("tool_input")
    if data.get("tool_name") not in EDIT_TOOLS or not isinstance(tool_input, dict):
        return
    file = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(file, str) or not file:
        return
    state = store.peek()
    case = state["case"] if state else None
    if case and case["repo"]:
        path = os.path.realpath(os.path.join(str(data.get("cwd") or ""), file))
        repo = os.path.realpath(case["repo"])
        if not path.startswith(repo + os.sep) or is_ignored(repo, path):
            return
    store.mark_edited()


# ---- open ----

class NeedTestFiles(Bad):
    """全套跑不完、單上又沒指定相關測試。不是 AI 寫錯，只是要多填一格。"""


def open_form(store, raw_text):
    try:
        raw = json.loads(raw_text)
    except ValueError as e:
        raise Bad("填單不是合法的 JSON：{}".format(e))
    try:
        form = parse(raw)
    except Bad:
        note_tried(store, raw)
        raise
    session, broken = store.load()
    notes = [broken] if broken else []
    here, error = where(os.getcwd())
    case = session["case"]
    if case is None or (case["form"] is None and not case["failed"] and not error and here != case["repo"]):
        if error:
            raise Bad(error + "，沒辦法做收工檢查，不用填單")
        case = started(session, here)
        notes.append("起點是現在才記的，之前已經做的改動不在檢查範圍")
    session["case"] = case
    try:
        summary = accept(case, raw, form)
    except Bad as e:
        if not isinstance(e, NeedTestFiles):
            case["form_rejected"] += 1
        store.save(session)
        raise
    store.save(session)
    return summary + "".join("\n注意：" + note for note in notes)


def note_tried(store, raw):
    """格式不對的單也算列過舊值。"""
    if not isinstance(raw, dict) or raw.get("old") in (None, NONE, [], [NONE]):
        return
    session, broken = store.load()
    if not broken and session["case"] is not None:
        session["case"]["old_tried"] = True
        store.save(session)


def quoted_list(values):
    return "、".join("「{}」".format(v) for v in values)


def accept(case, raw, form):
    """開工檢查：需求裡點名的值有沒有列、舊值掃不掃得到、目標是不是現在跑不過。通過就改 case。

    第①格的問題一次列完再退。
    """
    requirement = "\n".join(case["prompts"])
    problems = []
    missing = [(v, phrase) for v, phrase in mentioned_olds(requirement) if not covers(form, v)]
    if missing:
        case["missing_old_rejected"] += 1
        problems.append("第①格漏了需求裡提到的值：{}。列進 old；確定不用掃的放進 skip_old 並寫理由。".format(
            "、".join("「{}」（原句：{}）".format(v, phrase) for v, phrase in missing)))
    if form["old"]:
        case["old_tried"] = True
    elif case["old_tried"] and not form["skipped"]:
        problems.append("第①格寫錯：上次列過舊值，這次改填「無」要在 skip_old 寫是哪個值、為什麼不用掃。")
    root, timeout = case["repo"], form["timeout"]
    names = check_olds.constants(root, case["base_tree"], form["old"], requirement)
    others = [old for old in form["old"] if old not in names]
    for name, defs in names.items():
        if not check_olds.value_covered(defs, others) and name not in case["names_told"]:
            case["names_told"].append(name)
            problems.append(check_olds.told_about(name, defs))
    with Snapshot(root) as snap:
        # 單是改完才填的：掃描跟起點比，目標和測試要在起點那份檔案上試跑
        late = snap.tree != case["base_tree"] and snap.tree != case["quiet_tree"]
        found = scan_at_start(case, snap, form["old"], requirement, late, problems)
    if problems:
        raise Bad("\n".join(problems))
    with materialized(root, case["base_tree"]) if late else contextlib.nullcontext(root) as trial:
        try:
            goal_line, notes = try_run(case, form, trial, timeout)
            picked, remark = pick_tests(case, form, trial)
        finally:
            if not late:
                case["quiet_tree"] = tree_of(root)  # 試跑自己產生的檔不算改動，退回重填也一樣

    if case["form"] is not None:
        case.update(refills=case["refills"] + 1, form_bounced=False, failed=False, remaining="")
    case.update(form=raw, form_late=late, notes=notes, picked=picked)

    lines = ["{}（{}）".format(run["cmd"], as_it_stands(run)) for run in case["baseline"]]
    if picked:
        lines.append("收工不跑全套，只跑指定的 {} 支：{}".format(
            len(picked), "、".join("{}（{}）".format(p["file"], as_it_stands(p)) for p in picked)))
    out = "填單收到。收工時照這張單核對。\n① 舊值：" + ("、".join(found) or NONE)
    if form["skipped"]:
        out += "；不掃：" + "、".join("{}（{}）".format(v, why) for v, why in form["skipped"])
    out += "\n② 原有測試：" + ("；".join(lines) or "沒找到")
    if remark:
        out += "\ntest_files 不採用：" + remark
    return out + "\n③ 目標：{}\n④ 驗不了：{}".format(goal_line, quoted_list(form["manual"]) or NONE)


def as_it_stands(run):
    """一次測試開工時的樣子。"""
    if run["status"] == GREEN:
        return "目前全過"
    if run["status"] == RED:
        return ("本來就紅：" + short_list(run["failing"])) if run["failing"] else "本來就紅，認不出是哪幾項"
    if run["status"] == NONE_FOUND:
        return "沒有任何測試"
    return (run["tail"].strip().splitlines() or ["跑不起來"])[-1].strip()


def scan_at_start(case, snap, olds, requirement, late, problems):
    """舊值寫錯（整個專案掃到 0 筆）要在開工時就退掉；問題記進 problems。"""
    if not olds:
        return []
    root = case["repo"]
    base = case["base_tree"] if late else probe_tree(root, snap)
    found = []

    def defined(name):
        return bool(check_olds.definitions(root, case["base_tree"], name))

    def lines_of(value):
        try:
            likely, same, _ = scan(root, snap.index, [value], requirement, base)
        except Bad:
            return 0  # 一個候選掃不了就略過，不能讓填單整個失敗
        return len(likely) + len(same)

    for old in olds:
        try:
            likely, same, touched = scan(root, snap.index, [old], requirement, base)
        except Bad as e:
            if str(e).startswith("看不懂") or "regex" in str(e) or "正規式" in str(e):
                problems.append("第①格寫錯：{}".format(e))
            else:
                found.append("{}（現在掃不了：{}）".format(old, e))
            continue
        if not likely and not same and not (late and touched):
            offer = [] if check_form.is_regex(old) else check_olds.suggest(old, requirement, defined, lines_of)
            listed = "、".join("「{}」（{} 行）".format(v, n) for v, n in offer)
            problems.append("第①格寫錯：「{}」整個專案掃到 0 筆。{}只寫值本身（不要整行程式），照程式裡實際的寫法；"
                            "只出現在文件、測試或設定裡的，放進 skip_old 並寫理由。".format(
                                old, "\n可以改填：{}\n".format(listed) if listed else ""))
        found.append("{}（{} 行）".format(old, len(likely) + len(same)))
    return found


def try_run(case, form, cwd, timeout):
    """目標指令要現在跑不過；原有測試先跑一次記下本來的樣子。回傳 (第③格, 附註)。"""
    notes, goal, line = [], form["goal"], NONE
    if goal:
        status, why, _ = run_goal(goal, cwd, timeout)
        if status == "passed":
            raise Bad("第③格寫錯：還沒動工就通過了（{}）。這個指令分不出做了沒，換一個現在會失敗的指令或預期結果。"
                      .format(goal["cmd"]))
        if status == "failed":
            line = "{}（開工試跑沒過，正確）".format(goal["cmd"])
        else:
            notes.append("目標指令開工試跑：" + why)
            line = "{}（開工試跑{}）".format(goal["cmd"], why)
    known = {run["cmd"]: i for i, run in enumerate(case["baseline"])}
    for cmd in detect(cwd) or ([form["tests"]] if form["tests"] else []):
        at = known.get(cmd)
        if at is None:
            case["baseline"].append(run_tests(cmd, cwd, timeout))
        elif case["baseline"][at].get("limit", timeout) < timeout:  # 上次沒跑完，時限調高了就重跑
            case["baseline"][at] = run_tests(cmd, cwd, timeout)
    return line, notes


def pick_tests(case, form, cwd):
    """單上的 test_files 要不要採用。回傳 (要跑的檔和它們開工的結果, 沒採用的原因)。

    指令一律用程式自己偵測到的那一個，AI 只能給檔名；單上的 tests 指令不算數。
    """
    wanted, timeout = form["test_files"], form["timeout"]
    cmd = next((c for c in detect(cwd) if is_unittest_discover(c)), None)
    suite = next((b for b in case["baseline"] if b["cmd"] == cmd), None)
    if suite is None:
        return [], "只支援 unittest" if wanted else ""
    if "limit" not in suite:
        why = "全套跑不起來，只跑幾支也一樣" if suite["status"] == UNKNOWN else "全套跑得完，不用指定"
        return [], why if wanted else ""
    if suite["limit"] < check_form.SLOW_AFTER:
        if wanted:
            raise Bad("全套只給了 {} 秒就停掉，不算太慢，不接受 test_files；把 timeout 調到至少 {}。".format(
                suite["limit"], check_form.SLOW_AFTER))
        return [], ""

    before = {p["file"]: p for p in case["picked"]}
    pinned = case["pinned"]
    if wanted is None:
        if not pinned:
            raise NeedTestFiles(
                '全套超過 {} 秒沒跑完（{}）。單上多加一格 "test_files": ["{}起點就有、跟這次改動相關的 test*.py"]，'
                '收工只跑這幾支；沒有相關的就填 "test_files": "無"。'.format(suite["limit"], cmd, start_folder(cmd)))
        wanted = pinned  # 重填沒寫就沿用之前指定的
    names = list(dict.fromkeys(re.sub(r"^(\./)+", "", name) for name in wanted))
    dropped = [name for name in pinned if name not in names]
    if dropped:
        raise Bad("test_files 指定過的檔只能加、不能拿掉：{}".format("、".join(dropped)))
    files = tree_files(case["repo"], case["base_tree"])
    over = Bad("test_files 合計超過 {} 秒跑不完，少選幾支（指定過的拿不掉，就把 timeout 調高）。".format(timeout))
    total = sum(before[name]["seconds"] for name in names if name in before)
    picked, bad = [], []
    for name in names:
        if name in before:
            picked.append(before[name])
            continue
        why = unfit(name, files, cmd)
        if not why:
            if total >= timeout:
                raise over
            begun = time.monotonic()
            run = run_tests(one_file(cmd, name), cwd, timeout - total)
            seconds = time.monotonic() - begun
            if "limit" in run:
                raise over
            load_failed = run["failing"] and all("_FailedTest" in test for test in run["failing"])
            if run.get("tested") is not True or load_failed:
                why = "沒有真的測到東西（0 項、全部跳過，或載入、準備階段就失敗），換一支。"
        if why:
            bad.append("test_files 的 {}：{}".format(name, why))
            continue
        total += seconds
        picked.append(dict(run, file=name, seconds=round(seconds, 3)))
    if total > timeout:
        raise over  # 合計太慢的那張單整張不算，AI 才能少選幾支
    case["pinned"] = [p["file"] for p in picked]  # 退回的單也一樣：合格的算指定過，不合格的不算
    if bad:
        raise Bad(bad[0])
    return picked, ""


# ---- ignore、give-up、log ----

def ignore(store, target, reason):
    reason = reason.strip()
    if not reason:
        raise Bad('要附理由：--reason "為什麼跟這次改動無關"')
    file, _, number = target.rpartition(":")
    if not file or not number.isdecimal() or int(number) < 1:
        raise Bad("要寫成 檔案:行號")
    number = int(number)
    session, broken = store.load()
    if broken:
        raise Bad(broken)
    case = session["case"]
    if case is None or case["form"] is None:
        raise Bad("現在沒有填單，不用標記")
    try:
        with open(os.path.join(case["repo"], file), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError as e:
        raise Bad("讀不了 {}：{}".format(file, e))
    if lines and not lines[-1]:
        lines.pop()
    if number > len(lines):
        raise Bad("{} 沒有第 {} 行".format(file, number))
    case["ignored"] = [i for i in case["ignored"] if (i["file"], i["line"]) != (file, number)]
    case["ignored"].append({"file": file, "line": number, "old": "", "text": line_key(lines[number - 1]),
                            "status": "irrelevant", "reason": reason})
    store.save(session)
    return "已標記 {}:{} 無關：{}".format(file, number, reason)


def give_up(store):
    session, broken = store.load()
    if broken:
        raise Bad(broken)
    case = session["case"]
    if case is None:
        return "沒有還沒結案的事"
    if case["form"] is not None or case["failed"]:
        try:
            changed = tree_of(case["repo"]) != case["base_tree"]
        except Bad:
            changed = False
        if case["check_bounced"]:
            case["fixed_after_bounce"] = False
        store.write_record(store.record(case, "使用者放棄", changed))
    store.clear_edited()
    session["case"] = None
    store.save(session)
    return "這件事記為「使用者放棄」，起點清掉了。改過的檔案維持原狀。"


def summary():
    all_records = records()

    def count(test):
        return sum(1 for r in all_records if test(r))

    def lines(status):
        return sum(1 for r in all_records for h in r.get("hits", []) if h.get("status") == status)

    def has(r, status):
        return any(h.get("status") == status for h in r.get("hits", []))

    def repaired(r):
        """退回後真的修了：只標無關、改單過關的不算（舊紀錄的欄位是 True 也一樣）。"""
        return bool(r.get("check_bounced") and r.get("fixed_after_bounce") is True
                    and (has(r, "fixed") or r.get("bounced_on_run")))

    passed = ("通過", "通過，有同值行", "舊值沒掃", "範圍未完整確認")
    results = "、".join("{} {}".format(name, count(lambda r: r.get("result") == name))
                       for name in passed + ("未通過", "無法確認", "使用者放棄", "退回"))
    bounced = count(lambda r: r.get("check_bounced"))
    fixed = count(repaired)
    unfixed = count(lambda r: r.get("check_bounced") and r.get("result") in passed and not repaired(r))
    stuck = count(lambda r: r.get("check_bounced") and r.get("result") == "未通過")
    # 漏改的那行真的補了就算抓到，就算之後測試還是沒過
    caught = count(lambda r: has(r, "fixed") or repaired(r))
    false_alarm = count(lambda r: has(r, "irrelevant"))
    return "\n".join((
        "共 {} 件事，其中有改程式 {} 件（去留門檻看 40 件左右）。".format(
            len(all_records), count(lambda r: r.get("changed_code"))),
        "結果：" + results,
        "有填單 {} 件；核對沒過退回 {} 件（退回後修好 {}、沒修就過 {}、還是沒過 {}）；第①格寫漏被退 {} 次。".format(
            count(lambda r: r.get("had_form")), bounced, fixed, unfixed, stuck,
            sum(r.get("missing_old_rejected", 0) for r in all_records)),
        "掃描列出的漏改：改掉 {} 行、標成無關 {} 行、還沒處理 {} 行。".format(
            lines("fixed"), lines("irrelevant"), lines("open")),
        "真的抓到 {} 件，誤報 {} 件。".format(caught, false_alarm),
        "門檻：抓到 2 件以上且誤報比抓到的少→留著；出現「退回一次還修不好」才考慮加派 Opus。"))


# ---- 指令介面 ----

def option(args, name):
    """把 --name 值 從 args 拿出來；沒有就回空字串。"""
    if name not in args:
        return ""
    at = args.index(name)
    value = args[at + 1] if at + 1 < len(args) else ""
    del args[at:at + 2]
    return value


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    command, args = (argv[0], argv[1:]) if argv else ("", [])
    if command == "hook":
        return hook()
    if command == "log":
        print(summary())
        return 0
    if command in ("-h", "--help"):
        print(USAGE)
        return 0
    if command not in ("open", "ignore", "give-up"):
        print(USAGE, file=sys.stderr)
        return 2
    session_id = option(args, "--session")
    if not session_id:
        print("要加 --session ID", file=sys.stderr)
        return 2
    store = Store(session_id)
    if command == "open":
        try:
            raw_text = sys.stdin.buffer.read().decode("utf-8")
        except (OSError, ValueError) as e:
            print("讀不了填單：{}".format(e), file=sys.stderr)
            return 1
        try:
            print(open_form(store, raw_text))
        except Bad as e:
            print("退回重填：{}\n格式：\n{}".format(e, form_usage(session_id, INVOKE)), file=sys.stderr)
            return 1
        return 0
    reason = option(args, "--reason")
    try:
        if command == "give-up":
            print(give_up(store))
        elif not args:
            raise Bad("要寫 檔案:行號")
        else:
            print(ignore(store, args[0], reason))
    except Bad as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
