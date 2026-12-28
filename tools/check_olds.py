"""舊值的兩件事：掃到 0 筆時從填的內容拆出候選值、找會保留的常數名稱。只被收工檢查使用。"""
import ast
import re

import verify
from check_form import covers, mentioned_olds, normal, number
from check_run import Bad, git, text

TRIES, SHOWN = 6, 5  # 候選最多試掃幾個、列幾個

# ---- 0 筆時的候選值 ----

QUOTED = re.compile(r'"([^"\n]+)"|\'([^\'\n]+)\'|`([^`\n]+)`|「([^」\n]+)」')
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:_\d+)*(?:\.\d+)?(?:\s*[%％])?(?![A-Za-z0-9_])")
# range(…, N) 與 < N：真正的上限是 N-1
BELOW = re.compile(r"(?:\brange\(\s*(?:[^(),]*,\s*)?|(?<![<=\-])<(?![<=])\s*)(\d+(?:_\d+)*)(?![\w.])")
IDENTIFIER = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]{2,}")


def quoted_and_numbers(old):
    found = [next(g for g in m.groups() if g).strip() for m in QUOTED.finditer(old)]
    lower = {m.start(1): str(int(m.group(1)) - 1) for m in BELOW.finditer(old)}
    for match in NUMBER.finditer(old):
        if match.start() in lower:
            found.append(lower[match.start()])
        found.append(match.group(0))
    return [v for v in found if v]


def suggest(old, requirement, defined, count):
    """回傳 [(候選值, 行數)]。defined(名稱) 是不是有定義的常數；count(值) 是掃到幾行。"""
    named = [value for value, _ in mentioned_olds(requirement)]

    def is_named(value):
        a = number(normal(value))
        return any(normal(value) == normal(n) or (a is not None and a == number(normal(n))) for n in named)

    out, tried = [], []

    def attempt(values):
        values = [v for v in dict.fromkeys(values)
                  if v != old and v not in tried and (number(v) not in (0, 1) or is_named(v))]
        for value in sorted(values, key=lambda v: not is_named(v)):
            if len(tried) >= TRIES or len(out) >= SHOWN:
                return
            tried.append(value)
            lines = count(value)
            if lines:
                out.append((value, lines))

    attempt(quoted_and_numbers(old))
    if not out:
        attempt(w for w in IDENTIFIER.findall(old) if w.lower() not in verify.STOP and not defined(w))
    return out


# ---- 會保留的常數名稱 ----

MODS = (r"(?:(?:export|default|declare|public|private|protected|internal|pub(?:\([^)]*\))?|static|final|const"
        r"|readonly|constexpr|let|var|val|unsigned|signed|extern)\s+)*")
TYPE = r"(?:[A-Za-z_][\w.:]*(?:<[^=()]*>)?(?:\[\d*\])*(?:\s*[*&]+\s*|\s+))?"
SIMPLE = re.compile(r"""(-?\d+(?:_\d+)*(?:\.\d+)?)|(["'])((?:(?!\2).)+)\2""")


def definition_patterns(name):
    word = re.escape(name)
    # 有 const 這類宣告的，任何大小寫都算；名稱後面可以接型別（Go、TypeScript）
    out = [r"^\s*" + MODS + r"(?<![A-Za-z0-9_])(?:const|final|readonly)\s+" + MODS + TYPE + word
           + r"(?![A-Za-z0-9_])(?:\s*:[^=]*|\s+[A-Za-z_*\[][\w.*\[\]]*)?\s*=(?!=)(.*)",
           r"^\s*#\s*define\s+" + word + r"(?![A-Za-z0-9_(])(.+)"]
    if re.fullmatch(r"_*[A-Z][A-Z0-9_]*", name):
        out.append(r"^\s*" + MODS + TYPE + word + r"(?![A-Za-z0-9_])(?:\s*:[^=]*)?\s*=(?!=)(.*)")
    return [re.compile(p) for p in out]


def string_lines(path, lines):
    """Python 跨行字串裡面的行號。"""
    out = set()
    if path.endswith(".py"):
        try:
            for node in ast.walk(ast.parse("\n".join(lines))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    out.update(range(node.lineno + 1, node.end_lineno + 1))
        except (SyntaxError, ValueError, RecursionError):
            pass
    return out


def definitions(root, tree, name):
    """這棵 tree 的程式檔裡，name 的定義行。回傳 {檔: [(值或 None, 那一行)]}；查不了就當沒有。"""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return {}
    try:
        listed = text(git(root, "grep", "-l", "-z", "-I", "-F", "-w", "-e", name, tree, "--"))
    except Bad:  # 沒命中時 git grep 回 1，也走這裡
        return {}
    patterns, out = definition_patterns(name), {}
    for item in listed.split("\0"):
        path = item[len(tree) + 1:]
        if not path or not verify.is_code(path):
            continue
        try:
            data = git(root, "cat-file", "blob", item)
        except Bad:
            continue
        if len(data) > verify.MAX_BYTES:
            continue
        lines = data.decode("utf-8", "replace").split("\n")
        skip = verify.prose_lines(path, lines) | string_lines(path, lines)
        for number_, line in enumerate(lines, 1):
            if number_ in skip:
                continue
            code = verify.code_of(path, line)
            match = next((m for m in (p.match(code) for p in patterns) if m), None)
            if match:
                value = SIMPLE.fullmatch(match.group(1).strip().rstrip(";,").strip())
                value = value and (value.group(1) or value.group(3))
                out.setdefault(path, []).append((value, line.strip()[:160]))
    return out


def constants(root, tree, olds, requirement):
    """old 裡有定義的常數名稱（需求點名要換掉的不算）。回傳 {名稱: 定義}。"""
    named = [value for value, _ in mentioned_olds(requirement)]
    found = ((old, definitions(root, tree, old)) for old in olds if old not in named)
    return {name: defs for name, defs in found if defs}


def values_of(defs):
    return list(dict.fromkeys(value for found in defs.values() for value, _ in found if value))


def value_covered(defs, olds):
    """這個常數的值有沒有被 olds 顧到。掃得到的換算寫法（50 → 5_000）也算。"""
    numbers = [p for old in olds if number(normal(old)) is not None for p in verify.patterns(old)]
    return any(covers({"old": olds, "skipped": []}, value)
               or (number(value) is not None and any(re.search(p, value) for p in numbers))
               for value in values_of(defs))


def told_about(name, defs):
    """填名稱時的退回訊息。"""
    every = [(path, value, line) for path, found in defs.items() for value, line in found]
    head = "第①格寫錯：「{}」是會留著的名稱，".format(name)
    tail = "真的要改名或刪掉它，原樣再送一次。"
    if all(value for _, value, _ in every):
        values = "、".join(values_of(defs))
        return head + "它的值是 {0}：改填 {0}。".format(values) + tail
    shown = "；".join("{}：{}".format(path, line) for path, _, line in every[:3])
    return head + "定義是 `{}`：改填裡面被換掉的值。".format(shown) + tail
