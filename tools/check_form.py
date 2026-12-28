"""開工填單的四格：讀進來、檢查格式、比對需求裡點名的舊值。只被 check.py 使用。"""
import re
import shlex

from check_run import Bad

NONE = "無"
DEFAULT_TIMEOUT, MAX_TIMEOUT = 30, 300
SLOW_AFTER = 30  # 全套給了至少這麼多秒還沒跑完，才准指定只跑哪幾支測試


def words(data, key):
    value = data.get(key)
    if value in (NONE, [NONE]):
        return []
    if isinstance(value, list) and value and all(isinstance(x, str) and x.strip() for x in value):
        return [x.strip() for x in value]
    raise Bad("「{}」要填字串陣列，沒有就填 \"無\"".format(key))


def is_regex(old):
    return len(old) > 2 and old[0] == old[-1] == "/"


def parse(raw):
    """填單 JSON → {old, manual, goal, skipped, tests, timeout, test_files}；格式不對丟 Bad。"""
    if not isinstance(raw, dict):
        raise Bad("填單要是一個 JSON 物件")
    olds = words(raw, "old")
    for old in olds:
        if is_regex(old):
            try:
                re.compile(old[1:-1])
            except re.error as e:
                raise Bad("舊值 {} 不是合法的正規式：{}".format(old, e))
    manual = words(raw, "manual")
    goal = raw.get("goal")
    if goal == NONE:
        goal = None
    elif isinstance(goal, dict):
        cmd = goal.get("cmd")
        if not isinstance(cmd, str) or not cmd.strip():
            raise Bad("「goal」缺 cmd")
        code = goal.get("exit")
        goal = {"cmd": cmd.strip(),
                "exit": code if type(code) is int else 0,
                "contains": goal.get("contains") if isinstance(goal.get("contains"), str) else None,
                "stdout": goal.get("stdout") if isinstance(goal.get("stdout"), str) else None}
    else:
        raise Bad("「goal」要填 {\"cmd\": …}，沒有就填 \"無\"")
    skipped = []
    items = raw.get("skip_old")
    if items not in (None, NONE):
        for item in items if isinstance(items, list) else [None]:
            pair = (item.get("value"), item.get("reason")) if isinstance(item, dict) else (None, None)
            if not all(isinstance(x, str) and x.strip() for x in pair):
                raise Bad('「skip_old」每一項都要有 value 和 reason，格式：'
                          '[{"value": "50", "reason": "為什麼不用掃"}]')
            skipped.append((pair[0].strip(), pair[1].strip()))
    tests = raw.get("tests")
    timeout = raw.get("timeout")
    if type(timeout) is not int or timeout < 0:
        timeout = DEFAULT_TIMEOUT
    # 平常的填單說明不提這一格；全套跑不完時退回訊息才教怎麼填。None 是沒寫，[] 是填「無」
    test_files = None if raw.get("test_files") is None else words(raw, "test_files")
    return {"old": olds, "manual": manual, "goal": goal, "skipped": skipped, "test_files": test_files,
            "tests": tests.strip() if isinstance(tests, str) and tests.strip() else None,
            "timeout": min(max(timeout, 1), MAX_TIMEOUT)}


# ---- 需求裡點名的舊值 ----

TOKEN = (r'(?:「([^」\n]{1,40})」|"([^"\n]{1,40})"|`([^`\n]{1,40})`|'
         r'((?:\d+(?:[._,]\d+)*\s*[%％]?)|(?:[A-Za-z_][A-Za-z0-9_]*(?:[.\-][A-Za-z0-9_]+)*)))')
QUOTED = r'(?:「([^」\n]{1,40})」|"([^"\n]{1,40})"|`([^`\n]{1,40})`)'
# 不用 \b：它把中文也當成字母，「把rename」會認不出 rename
START, END = r"(?<![A-Za-z0-9_])", r"(?![A-Za-z0-9_])"
CHANGES = [re.compile(p) for p in (
    TOKEN + r"\s*(?:元|件|個|天|次|分|秒)?\s*(?:改成|改為|改到|換成|換到|調成|調整為|調整成|調整到|調高到|調高為|調低到|調降到|調降為"
    r"|提高到|提高為|提升到|降到|降為|漲到|升到|加到|變成|變為|改名為|改名成|更名為|更名成|→)\s*" + TOKEN,
    r"()()()(\d+(?:\.\d+)?\s*[%％]?)\s*(?:->|=>)\s*\d",
    r"(?i)" + START + r"(?:raise|raising|change|changing|go|goes|going|increase|increasing|decrease|decreasing|lower"
    r"|lowering|bump|bumping|update|move|switch|reduce|reducing|set|rename|renaming)" + END
    + r"[^.。\n]{0,80}?" + START + r"from\s+" + TOKEN + r"\s+to\s+" + TOKEN,
    r"(?i)" + START + r"rename\s+" + TOKEN + r"\s+to\s+" + TOKEN,
)]
SAME_AS = [re.compile(p) for p in (
    r"(?i)" + START + r"(?:like|same as)\s+" + QUOTED,
    r"(?:跟|和|與|比照)\s*" + QUOTED + r"\s*(?:一樣|相同)",
)]


def mentioned_olds(text):
    """需求原文裡看得出「要被換掉」或「要比照」的值。回傳 [(值, 原句)]。"""
    found = []
    for pattern in CHANGES + SAME_AS:
        for match in pattern.finditer(text):
            value = next((g.strip() for g in match.groups()[:4] if g and g.strip()), None)
            if value and value not in [v for v, _ in found]:
                found.append((value, match.group(0)))
    return found


def number(value):
    try:
        return float(value.replace("_", "").replace(",", ""))
    except ValueError:
        return None


def normal(value):
    return value.strip().rstrip("%％").strip().lower()


def covers(form, value):
    """填單的 old 或 skip_old 有沒有顧到這個值。"""
    for listed in form["old"] + [v for v, _ in form["skipped"]]:
        if is_regex(listed):
            try:
                if re.search(listed[1:-1], value):
                    return True
            except re.error:
                pass
            continue
        a, b = normal(listed), normal(value)
        na, nb = number(a), number(b)
        if na is not None and nb is not None:
            if na == nb:
                return True
        elif na is None and nb is None:
            if a == b or (min(len(a), len(b)) >= 3 and (a in b or b in a)):
                return True
    return False


def form_usage(session_id, invoke):
    """填單的指令與格式。"""
    return ("{} open --session {} <<'CHUTORA'\n".format(invoke, shlex.quote(session_id))
            + '{"old": ["10"], "skip_old": [{"value": "3", "reason": "只出現在文件裡"}], '
              '"goal": {"cmd": "分得出做了沒的指令", "contains": "預期輸出（可省略）"}, '
              '"manual": ["程式驗不了、要使用者看的事"]}\n'
              "CHUTORA\n"
              'old 只填值本身（10、5%、49.99、on_hold），不要填整行程式；會留著的常數名稱不要填，填它的值。'
              'skip_old 沒有就整格不寫。\n'
              '三格都要寫，沒有就寫 "無"。goal 要現在跑不過、做完才過（預設看 exit 0）；原有測試程式自己找、自己跑。')
