"""收工檢查的 Stop 事件：照填單核對，決定放行、退回一次或標「未通過」。只被 check.py 使用。

stop() 回傳 (種類, 文字)：silent 什麼都不說、message 顯示給使用者、bounce 退回給 AI。
"""
import os
import shlex
import time

import check_olds
from check_form import MAX_TIMEOUT, covers, form_usage, mentioned_olds, parse
from check_run import (GREEN, NAMES_SHOWN, NONE_FOUND, UNKNOWN, Bad, Snapshot, changed_files, detect, head,
                       is_test_file, is_unittest_discover, judge, line_key, run_goal, run_tests, scan, short_list,
                       tree_of)

SILENT = ("silent", "")
BUSY = ("subagent", "workflow", "teammate", "agent")
FINISHED = ("completed", "failed", "killed", "stopped", "cancelled", "done", "error")


def message(text):
    return "message", text


def unknown_line(why):
    return message("無法確認｜chutora check：{}".format(why))


def has_working_agent(data):
    """背景還有子 agent 在改檔時先不核對；開發伺服器那類 shell 不算。"""
    tasks = data.get("background_tasks")
    for task in tasks if isinstance(tasks, list) else []:
        if isinstance(task, dict):
            kind = str(task.get("type", "")).lower()
            if any(w in kind for w in BUSY) and str(task.get("status", "")).lower() not in FINISHED:
                return True
    return False


def stop(store, data, invoke):
    session, broken = store.load()
    if broken:
        store.clear_edited()
        try:
            store.save(session)
        except Bad:
            pass
        return unknown_line(broken)
    edited = store.edited()
    case = session["case"]
    if has_working_agent(data):
        if edited or (case is not None and case["form"] is not None):
            return message("chutora check：有子 agent 還在背景跑，這次先放行（不算退回），之後收工再檢查。")
        return SILENT
    if case is None:
        store.clear_edited()
        if session["unavailable"] and edited:
            return unknown_line(session["unavailable"])
        return SILENT
    try:
        snap = Snapshot(case["repo"])
    except Bad as e:
        store.clear_edited()
        return unknown_line(e)
    with snap:
        try:
            return decide(store, session, case, snap, edited, invoke)
        except Bad as e:
            return unknown_line(e)


def decide(store, session, case, snap, edited, invoke):
    def keep(out):
        store.clear_edited()
        session["case"] = case
        try:
            store.save(session)
        except Bad as e:
            return unknown_line(e)
        return out

    changed = snap.tree != case["base_tree"] and snap.tree != case["quiet_tree"]
    may_bounce = (not case["form_bounced"] and not case["failed"]
                  and session["bounced_turn"] != session["turn"])
    if case["form"] is None:
        return without_form(store, session, case, changed, edited, may_bounce, invoke)
    try:
        form = parse(case["form"])
    except Bad:
        case["form"] = None
        return keep(unknown_line("填單讀不出來，請重新填單"))

    if not changed and not case["failed"]:
        return keep(SILENT)
    note = "\n" + case["unscanned"] if case["unscanned"] else ""
    if case["failed"] and snap.tree == case["last_tree"]:
        first = "未通過｜chutora check：檔案沒有新改動，沒有重跑。"
        return keep(message(first + note + ("\n" if note else "") + "上次剩下：" + case["remaining"]))
    if case["failed"] and not changed:
        case["last_tree"] = snap.tree
        return keep(message("未通過｜chutora check：改動已經回到起點，這件事還沒結案；不做了請說「算了」。" + note))

    case["attempt"] += 1
    report, failures, unknowns, seen, nothing = run_checks(case, form, snap)
    try:
        case["last_tree"] = tree_of(case["repo"])  # 測試自己產生的檔不算「有新改動」
    except Bad:
        case["last_tree"] = snap.tree

    if failures and may_bounce:
        case.update(bounced=True, check_bounced=True, form_bounced=True,
                    bounced_on_run=any(not title.startswith("舊值") for title, _ in failures))
        session["bounced_turn"] = session["turn"]
        session["case"] = case
        record = store.record(case, "退回", True)
        try:
            store.save(session)  # 存不了就不能退回，不然每次收工都再退一次
        except Bad as e:
            return unknown_line(e)
        try:
            store.write_record(record)
        except Bad:
            pass
        return "bounce", bounce_text(failures, invoke, store.id)

    if failures:
        result = "未通過"
    elif unknowns or nothing:
        result = "無法確認"
    elif seen["unscanned"]:
        result = "舊值沒掃"
    elif seen["partial"]:
        result = "範圍未完整確認"
    elif seen["same"]:
        result = "通過，有同值行"
    else:
        result = "通過"
    if case["check_bounced"] and result != "無法確認":
        hits = [h["status"] for h in case["hits"]]
        repaired = "fixed" in hits or case["bounced_on_run"]
        case["fixed_after_bounce"] = result != "未通過" and repaired
        if result != "未通過" and not repaired:
            report.append("退回後沒有修任何一行，" + ("只標了無關" if "irrelevant" in hits else "是改單後過的"))
    head_line = "{}｜chutora check（第 {} 次）".format(result, case["attempt"])
    if case["unscanned"]:
        report.insert(0, case["unscanned"])
    text = head_line + "".join("\n" + line for line in report)
    if unknowns:
        text += "\n無法確認的原因：" + "；".join(unknowns)
    case["remaining"] = "；".join(title for title, _ in failures)
    case["failed"] = result == "未通過" or (result == "無法確認" and case["failed"])
    record = store.record(case, result, True)
    store.clear_edited()
    session["case"] = case if case["failed"] else None
    for write in (lambda: store.save(session), lambda: store.write_record(record)):
        try:
            write()
        except Bad as e:
            text += "\n注意：{}".format(e)
    return message(text)


def without_form(store, session, case, changed, edited, may_bounce, invoke):
    """改了檔卻沒填單：退回一次叫它補填；再收工還是沒有就照實說無法確認。"""
    if changed and edited and may_bounce:
        case.update(form_bounced=True, bounced=True)
        session["bounced_turn"] = session["turn"]
        session["case"] = case
        try:
            store.save(session)
        except Bad as e:
            return unknown_line(e)
        return "bounce", ("chutora check：改了檔但沒有填單，退回一次。現在補填（寫改動之前就該成立的條件），再收工：\n"
                          + form_usage(store.id, invoke))
    out = SILENT
    if changed and edited:
        try:
            store.write_record(store.record(case, "無法確認", True))
        except Bad:
            pass
        out = unknown_line("改了檔但沒有填單，沒有東西可以核對。")
    elif changed:
        out = message("chutora check：專案裡有改動，但這個 session 沒有用編輯工具改檔，不檢查。")
    store.clear_edited()
    session["case"] = None
    try:
        store.save(session)
    except Bad as e:
        return unknown_line(e)
    return out


def run_checks(case, form, snap):
    """回傳 (四格報告, 沒過的 [(標題, 細節)], 無法確認的原因, 舊值查到什麼程度, 是不是什麼都沒得查)。"""
    failures, unknowns = [], []
    tests = check_tests(case, form, failures, unknowns)
    goal = check_goal(case, form, failures, unknowns)
    old, seen = scan_olds(case, form, snap, failures, unknowns)
    seen["partial"] = seen["partial"] or bool(case["picked"])  # 只跑了幾支，最多到「範圍未完整確認」
    manual = "".join("\n   - " + m for m in form["manual"]) or "無"
    touched = [f for f in changed_files(case["repo"], case["base_tree"], snap.tree) if is_test_file(f)]
    report = ["① 舊值：" + old, "② 原有測試：" + tests, "③ 目標：" + goal, "④ 驗不了（請自己看）：" + manual,
              "改過的測試檔：" + ("、".join(touched) or "無")]
    if head(case["repo"]) != case["base_head"]:
        report.append("已 commit：改動在收工檢查之前就進了版控")
    if case["form_late"]:
        report.append("注意：這張單是改完才補填的")
    report += ["注意：" + note for note in case["notes"]]
    nothing = all(b["status"] == NONE_FOUND for b in case["baseline"]) and not form["goal"] and not form["old"]
    return report, failures, unknowns, seen, nothing


def check_tests(case, form, failures, unknowns):
    root, picked = case["repo"], case["picked"]
    commands = [b["cmd"] for b in case["baseline"]]
    current = detect(root) or ([form["tests"]] if form["tests"] else [])
    commands += [c for c in current if c not in commands]
    lines = []
    if picked:
        commands = [c for c in commands if not is_unittest_discover(c)]  # 全套跑不完，改跑指定的檔
        lines.append("只跑指定的 {} 支（{}），全套沒確認".format(len(picked), "、".join(p["file"] for p in picked)))
    for cmd in commands:
        before = next((b for b in case["baseline"] if b["cmd"] == cmd), None)
        after = run_tests(cmd, root, form["timeout"])
        if "limit" in after:
            after["tail"] = "全套" + after["tail"]
        lines.append(verdict_line(before, after, failures, unknowns))
    if picked:
        limit = budget(form["timeout"])
        deadline = time.monotonic() + limit
        for before in picked:
            after = run_picked(root, before, limit, deadline)
            lines.append(verdict_line(before, after, failures, unknowns))
    return "；".join(lines) or "沒找到測試指令"


def budget(timeout):
    """指定的檔收工時的合計時限：放寬到兩倍，免得機器忙一點就變「無法確認」。"""
    return min(timeout * 2, MAX_TIMEOUT)


def run_picked(root, before, limit, deadline):
    """收工時跑一支指定的檔，回傳的格式跟 run_tests 一樣。"""
    def unknown(why):
        return {"cmd": before["cmd"], "status": UNKNOWN, "failing": [], "tail": why}

    if not os.path.isfile(os.path.join(root, before["file"])):
        return unknown(before["file"] + " 不見了")
    left = deadline - time.monotonic()
    after = run_tests(before["cmd"], root, left) if left > 0 else None
    if after is None or "limit" in after:
        return unknown("指定的檔合計超過 {} 秒沒跑完".format(limit))
    if after["status"] == GREEN and after.get("tested") is not True:
        return unknown("看不出有沒有測到東西")
    return after


def verdict_line(before, after, failures, unknowns):
    """一個測試指令在第②格的寫法；弄壞的、判不出來的順便記下來。"""
    cmd = after["cmd"]
    already = before["failing"] if before else []
    preexisting = "，開工前就紅的 {} 項不算：{}".format(len(already), short_list(already)) if already else ""
    verdict, names = judge(before, after)
    if verdict == "pass":
        return "通過（{}{}）".format(cmd, preexisting)
    if verdict == "fail":
        what = short_list(names) or cmd
        more = "沒有全列，跑下面的指令看全部；修完再跑一次，確認都過了才收工。\n" if len(names) > NAMES_SHOWN else ""
        failures.append(("測試弄壞：" + what, "{}{}\n{}".format(more, cmd, after["tail"])))
        return "沒過，{}（{}{}）".format(what, cmd, preexisting)
    if verdict == "none":
        return "沒有任何測試（{}）".format(cmd)
    if after["status"] == UNKNOWN:
        why = (after["tail"].strip().splitlines() or ["跑不起來"])[-1].strip()
    elif after["status"] == NONE_FOUND:
        why = "測試不見了"
    else:
        why = "開工前就是紅的，分不出是不是這次弄壞的"
    unknowns.append("{}：{}".format(cmd, why))
    return "無法確認（{}：{}）".format(cmd, why)


def check_goal(case, form, failures, unknowns):
    goal = form["goal"]
    if not goal:
        return "無"
    status, why, detail = run_goal(goal, case["repo"], form["timeout"])
    if status == "passed":
        return "通過（{}）".format(goal["cmd"])
    if status == "failed":
        failures.append(("目標沒過：" + why, "{}\n{}".format(goal["cmd"], detail)))
        return "沒過，{}（{}）".format(why, goal["cmd"])
    unknowns.append("目標指令：" + why)
    return "無法確認，{}（{}）".format(why, goal["cmd"])


def scan_olds(case, form, snap, failures, unknowns):
    """回傳 (第①格的文字, {unscanned, partial, same})。順便把每一行的下場記進 case["hits"]。"""
    root, requirement = case["repo"], "\n".join(case["prompts"])
    skipped = "".join("\n   沒掃「{}」：{}".format(v, why) for v, why in form["skipped"])
    # 名稱還在（起點有定義的檔，定義一個都沒少）：引用它的行不是漏改，不拿去掃
    names = check_olds.constants(root, case["base_tree"], form["old"], requirement)
    kept = {}
    for name, before in names.items():
        after = check_olds.definitions(root, snap.tree, name)
        if all(len(after.get(file, ())) >= len(found) for file, found in before.items()):
            kept[name] = before
    olds = [old for old in form["old"] if old not in kept]
    remain = "".join("\n   「{}」名稱還在，引用它的行不算漏改".format(name) for name in kept)
    seen = {"unscanned": not olds, "same": False,
            "partial": any(not covers({"old": olds, "skipped": []}, v) for v, _ in form["skipped"])
            or any(not check_olds.value_covered(defs, olds) for defs in kept.values())}
    likely, same, touched = [], [], False
    case["unscanned"] = ""
    if olds:
        try:
            likely, same, touched = scan(root, snap.index, olds, requirement, case["base_tree"])
        except Bad as e:
            unknowns.append("舊值掃描：{}".format(e))
            return "無法確認（{}）{}{}".format(e, remain, skipped), seen
    case["unscanned"] = unscanned_note(form, olds, requirement)
    seen["unscanned"] = seen["unscanned"] or bool(case["unscanned"])
    left, irrelevant, found = [], [], []
    for hit in likely:
        file, line, key = hit["file"], hit["line"], line_key(hit["text"])
        mark = next((i for i in case["ignored"] if i["file"] == file and i["text"] == key), None)
        if mark:
            status, reason = "irrelevant", mark["reason"]
            irrelevant.append("{}:{}（理由：{}）".format(file, line, reason))
        else:
            status, reason = "open", ""
            left.append("{}:{} `{}`".format(file, line, key[:80] + ("…" if len(key) > 80 else "")))
        case["hits"] = [h for h in case["hits"] if (h["file"], h["text"]) != (file, key)]
        case["hits"].append({"file": file, "line": line, "old": hit["old"], "text": key,
                             "status": status, "reason": reason})
        found.append((file, key))
    for h in case["hits"]:
        # 換掉舊值重填也掃不到那行，所以要那行真的不在了才算改掉
        if h["status"] == "open" and (h["file"], h["text"]) not in found and not has_line(root, h["file"], h["text"]):
            h["status"] = "fixed"

    if olds:
        text = "".join("「{}」".format(o) for o in olds)
        text += "還有 {} 行沒改".format(len(left)) if left else "沒有漏改"
    else:
        text = "無（沒有掃描）"
    text += "".join("\n   " + line for line in left)
    if left:
        failures.append(("舊值還有 {} 行沒改".format(len(left)), "\n".join(left)))
    text += "".join("\n   標記無關：" + line for line in irrelevant)
    if same:
        seen["same"] = True
        text += "\n   另有 {} 行只是剛好同值，沒有列出".format(len(same))
    if olds and not likely and not same and not touched:
        seen["partial"] = True
        text += "\n   整個專案掃不到，改動裡也沒出現過"
    return text + remain + skipped, seen


def has_line(root, file, key):
    try:
        with open(os.path.join(root, file), encoding="utf-8", errors="replace") as f:
            return any(line_key(line) == key for line in f.read().split("\n"))
    except OSError:
        return False


def unscanned_note(form, olds, requirement):
    """需求點名、這次卻沒實際掃到的值。"""
    values = [v for v, _ in mentioned_olds(requirement) if not covers({"old": olds, "skipped": []}, v)]
    if not values:
        return ""
    reasons = []
    for value in values:
        why = next((why for v, why in form["skipped"] if covers({"old": [], "skipped": [(v, why)]}, value)), "單上沒列")
        if why not in reasons:
            reasons.append(why)
    return "注意：需求點名的{}這次沒掃，有沒有漏改要自己看（理由：{}）".format(
        "、".join("「{}」".format(v) for v in values), "；".join(reasons))


def bounce_text(failures, invoke, session_id):
    out = "chutora check：這次沒過，退回一次。把下面全部修好再收工；再沒過就直接標「未通過」放行。\n"
    for title, detail in failures:
        out += "\n【{}】\n{}\n".format(title, detail)
    if any(title.startswith("舊值") for title, _ in failures):
        out += '\n確定跟這次改動無關的行，才用：{} ignore --session {} 檔案:行號 --reason "理由"\n'.format(
            invoke, shlex.quote(session_id))
    return out + "不要為了過關去改測試或目標；做不到就照實說。"
