"""噪音輸出瘦身：判斷指令類型、收斂進度列與重複行。只處理文字，不存檔、不認得 hook。

原則是寧可少砍：開頭、結尾、錯誤、警告與摘要行一律保留；讀檔類指令與結構化輸出不動。
用的人（hooks/trim.py、hooks/mcptrim.py、tools/slim.py）自己負責另存原文，並在輸出最後寫明路徑。
"""
import os
import re

from core.lang import lang

# 各模式的門檻：(字元數, 行數, 保留開頭行, 保留結尾行)
THRESHOLDS = {
    "economy": (3000, 80, 25, 40),
    "balanced": (4000, 120, 40, 60),
    "quality": (8000, 250, 60, 100),
}

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
IMPORTANT = re.compile(
    r"(?i)\b(errors?|fail(?:ed|ure|ures|ing|s)?|exception|traceback|warn(?:ing|ings)?|panic(?:ked)?|fatal|"
    r"assert(?:ion)?(?:error)?|denied|cannot|can't|unable|undefined|not found|missing|segmentation fault|"
    r"deprecat\w*|vulnerabilit\w*)\b|✗|✕|×|✘|FAIL|ERR!|\bE\d{3,}\b|^\s*at \S|^\s*File \"|^\s*-->|^\s*\^"
)
SUMMARY = re.compile(
    r"(?i)\b(passed|failed|skipped|tests?:|test result|test suites?:|summary|total|added \d+ packages?|"
    r"removed \d+ packages?|changed \d+ packages?|up to date|audited|found \d+|successfully installed|"
    r"requirement already satisfied|finished|done in|compiled|built in|build (?:succeeded|failed)|"
    r"coverage|ran \d+ tests?|ok\b|\d+ (?:passing|pending|failing))"
)
# 逐項列出的「這一項通過」：有幾百項就有幾百行，不算摘要。只認各工具固定的寫法，
# 「All checks: PASSED」「test result: ok.」這種總結不會中
ITEM_PASS = re.compile(
    r"\.\.\. ?ok(?: [(<][^()<>]*[)>])?$|"                 # unittest、cargo、deno
    r"(?:::| > )\S.*\sPASSED$|"                          # pytest、gradle
    r"^\s*ok \d+\b(?!.*#\s*(?i:skip|todo))|"             # TAP
    r"^\[ +OK \] |"                                      # googletest
    r"^\s*\d+/\d+ Test +#\d+: .*\sPassed +[\d.]+ sec$|"  # ctest
    r"^Test Case .* passed \([\d.]+ seconds\)\.?$|"      # XCTest
    r"^\s+Passed \S.* \[[^\]]+\]$"                      # dotnet
)
# Maven 每個測試類別一行，全過也寫著 Failures: 0, Errors: 0，會被 IMPORTANT 當成錯誤
CLASS_PASS = re.compile(r"Tests run: \d+, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: ")
PROGRESS = re.compile(r"(?i)(\d{1,3}(?:\.\d+)?\s?%|[█▓▒░■□#=>-]{6,}|\b\d+(?:\.\d+)?\s?[kKmMgG]i?B(?:/s)?\b|eta\s*\d|downloading|fetching|resolving|extracting|⠋|⠙|⠹|⠸|⠼|⠴|⠦|⠧|⠇|⠏)")

# 只算「警告」、不含錯誤字眼的行：同一類（開頭三個詞相同）太多時才摺疊，錯誤行一律保留
WARNISH = re.compile(r"(?i)\b(?:warn(?:ing|ings)?|deprecat\w*)\b")
ERRORISH = re.compile(
    r"(?i)\b(errors?|fail(?:ed|ure|ures|ing|s)?|exception|traceback|panic(?:ked)?|fatal|assert(?:ion)?(?:error)?|"
    r"denied|cannot|can't|unable|undefined|not found|missing|segmentation fault)\b|✗|✕|×|✘|FAIL|ERR!|\bE\d{3,}\b"
)
WARN_GROUP_MIN = 9   # 同一類警告超過 8 行才摺疊
WARN_KEEP_HEAD = 3   # 摺疊時留前 3 行與最後 1 行


def warn_key(line):
    return " ".join(line.lower().split()[:3])


def similar_warnings(lines):
    """回傳要摺疊的警告行號：同一類警告太多時，只留前幾行與最後一行。"""
    groups = {}
    for i, line in enumerate(lines):
        if WARNISH.search(line) and not ERRORISH.search(line):
            groups.setdefault(warn_key(line), []).append(i)
    out = set()
    for idx in groups.values():
        if len(idx) >= WARN_GROUP_MIN:
            out.update(idx[WARN_KEEP_HEAD:-1])
    return out


READ_LIKE = {"cat", "head", "tail", "less", "more", "bat", "nl", "sed", "awk", "jq", "yq", "diff", "cmp",
             "grep", "rg", "ag", "ack", "find", "fd", "ls", "tree", "wc", "file", "stat", "xxd", "hexdump",
             "od", "strings", "echo", "printf", "env", "printenv", "which", "type", "man", "readlink", "realpath"}
READ_LIKE_GIT = {"diff", "show", "log", "blame", "grep", "ls-files", "cat-file", "format-patch", "status"}

NOISY = [
    re.compile(r"^(?:npm|pnpm|yarn|bun)\s+(?:i|install|add|ci|update|upgrade|test|t|run\s+(?:build|test|lint)\S*)\b"),
    re.compile(r"^(?:npx\s+)?(?:jest|vitest|mocha|playwright\s+test|cypress\s+run|tsc|eslint|webpack|vite\s+build|next\s+build)\b"),
    re.compile(r"^(?:python3?\s+-m\s+)?(?:pip3?|uv\s+pip|poetry|pipenv)\s+(?:install|sync|lock|add|update)\b"),
    re.compile(r"^uv\s+(?:sync|add|lock)\b"),
    re.compile(r"^(?:python3?\s+-m\s+)?(?:pytest|unittest|tox|nox)\b"),
    re.compile(r"^cargo\s+(?:build|test|check|clippy|run|install|update)\b"),
    re.compile(r"^go\s+(?:build|test|vet|mod\s+(?:download|tidy)|install|get)\b"),
    re.compile(r"^(?:make|cmake|ninja|gradle|\./gradlew|mvn|\./mvnw|bazel|dotnet\s+(?:build|test|restore)|swift\s+(?:build|test)|xcodebuild)\b"),
    re.compile(r"^(?:brew|apt|apt-get|dnf|yum|apk)\s+(?:install|upgrade|update)\b"),
    re.compile(r"^(?:bundle\s+install|gem\s+install|composer\s+(?:install|update)|mix\s+(?:deps\.get|test|compile)|docker\s+(?:build|pull|compose\s+(?:build|pull|up)))\b"),
]


def first_segment(cmd):
    """取第一段指令（去掉 cd X && 、環境變數設定、sudo/time 等前綴）。"""
    segs = re.split(r"\s*(?:&&|;|\|\||\n)\s*", cmd.strip())
    for s in segs:
        s = s.strip()
        if not s or re.match(r"^(?:cd|pushd|export|source|\.)\b", s):
            continue
        s = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", s)
        s = re.sub(r"^(?:sudo|time|nice|nohup|command|exec|caffeinate)\s+", "", s)
        return s
    return ""


def classify(cmd):
    """回傳 'skip'（絕不動）、'noisy'（積極）或 'other'（保守）。"""
    if not isinstance(cmd, str) or not cmd.strip():
        return "skip"
    # 已經自己過濾或導向的：交給使用者／Claude 的意圖
    if re.search(r"\|\s*(?:head|tail|grep|rg|sed|awk|jq|less|more|wc|sort|uniq|cut)\b", cmd):
        return "skip"
    seg = first_segment(cmd)
    if not seg:
        return "skip"
    # 串接的指令（例如 rm -rf node_modules && npm install）：只要有一段是會產生大量噪音的指令，
    # 就以它為準；輸出主要來自那一段。
    for part in re.split(r"\s*(?:&&|;|\|\||\n)\s*", cmd.strip()):
        part = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", part.strip())
        part = re.sub(r"^(?:sudo|time|nice|nohup|command|exec|caffeinate)\s+", "", part)
        if part and any(rx.search(part) for rx in NOISY):
            return "noisy"
    words = seg.split()
    prog = os.path.basename(words[0])
    if prog in READ_LIKE:
        return "skip"
    if prog == "git" and len(words) > 1 and words[1] in READ_LIKE_GIT:
        return "skip"
    if prog in ("python", "python3", "node", "ruby", "perl") and len(words) > 1 and words[1] == "-c":
        return "skip"
    for rx in NOISY:
        if rx.search(seg):
            return "noisy"
    return "other"


def clean(text):
    text = ANSI.sub("", text)
    out = []
    for line in text.split("\n"):
        if "\r" in line:
            parts = [p for p in line.split("\r") if p.strip()]
            line = parts[-1] if parts else ""
        out.append(line.rstrip())
    return out


def norm(line):
    return re.sub(r"\d+", "#", line.strip())


def trim_lines(lines, head, tail, ctx):
    n = len(lines)
    tail_from = max(0, n - tail)
    folded = similar_warnings(lines)
    keep = (set(range(min(head, n))) | set(range(tail_from, n))) - folded
    for i, line in enumerate(lines):
        if i in folded or CLASS_PASS.search(line):
            continue
        if IMPORTANT.search(line):
            keep.update(j for j in range(max(0, i - ctx), min(n, i + ctx + 1)) if j not in folded)
        elif SUMMARY.search(line) and not PROGRESS.search(line) and not ITEM_PASS.search(line):
            keep.add(i)
    out, skipped, stats = [], 0, {"progress": 0, "repeat": 0, "other": 0, "warn": 0}
    prev_norm, run = None, 0
    gap = 0

    def flush_gap():
        nonlocal gap
        if gap:
            out.append(("… 略過 %d 行 …" if lang() != "en" else "… %d lines omitted …") % gap)
            gap = 0

    for i, line in enumerate(lines):
        if i not in keep:
            gap += 1
            skipped += 1
            stats["warn" if i in folded else ("progress" if PROGRESS.search(line) else
                  ("repeat" if norm(line) == prev_norm else "other"))] += 1
            prev_norm = norm(line)
            continue
        nl = norm(line)
        if nl and nl == prev_norm and head <= i < tail_from and not IMPORTANT.search(line):
            run += 1
            if run > 2:  # 中段（開頭、結尾以外）同樣的行最多留 3 行
                gap += 1
                skipped += 1
                stats["repeat"] += 1
                continue
        else:
            run = 0
        flush_gap()
        out.append(line)
        prev_norm = nl
    flush_gap()
    return out, skipped, stats


def shrink(text, kind, md):
    """回傳 (新文字, 統計) 或 None（不處理）。"""
    chars, max_lines, head, tail = THRESHOLDS[md]
    ctx = 2
    if kind == "other":  # 不認得的指令：門檻加倍、保留更多
        chars, max_lines, head, tail, ctx = chars * 2, max_lines * 2, head * 2, tail * 2, 3
    if not text or (len(text) <= chars and text.count("\n") + 1 <= max_lines):
        return None
    lines = clean(text)
    out, skipped, stats = trim_lines(lines, head, tail, ctx)
    new = "\n".join(out)
    saved = len(text) - len(new)
    if skipped == 0 or saved < max(1000, len(text) * 0.2):
        return None
    stats.update(orig_lines=len(lines), orig_chars=len(text), skipped=skipped, saved=saved)
    return new, stats


# 「[INFO] Scanning」「[1/5] Resolving」「[ 50%] Building」：括號後同一行還有字，是日誌標籤，不是 JSON
LOG_TAG = re.compile(r"\[[^\[\]{}\"'\n]*\][ \t]*[^\s,\]}]")


def structured(text):
    """看起來是 JSON 等結構化輸出：砍行會壞掉，不要動。"""
    start = ANSI.sub("", text[:4000]).lstrip()
    return start[:1] in ("{", "[") and not LOG_TAG.match(start)


def new_totals():
    """累加多段輸出的 shrink 統計用。"""
    return {"orig_lines": 0, "orig_chars": 0, "skipped": 0, "saved": 0, "progress": 0, "repeat": 0, "other": 0,
            "warn": 0}


def describe(s):
    """一句話說明略過了什麼；原文在哪、怎麼關閉由呼叫的人接在後面。"""
    if lang() == "en":
        return (f"output was {s['orig_lines']} lines / {s['orig_chars']} chars; omitted "
                f"{s['skipped']} lines (progress {s['progress']}, repeats {s['repeat']}, other {s['other']}"
                f"{', similar warnings %d' % s['warn'] if s.get('warn') else ''}). "
                f"Errors, warnings, summaries, the start and the end are kept.")
    return (f"原輸出 {s['orig_lines']} 行／{s['orig_chars']} 字元，略過 {s['skipped']} 行"
            f"（進度 {s['progress']}、重複 {s['repeat']}、其他 {s['other']}"
            f"{'、同類警告 %d' % s['warn'] if s.get('warn') else ''}），錯誤、警告、摘要、開頭與結尾都保留。")
