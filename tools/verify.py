#!/usr/bin/env python3
"""驗收「改舊值」有沒有漏改：比對 Git 改動，列出還留著舊值、這次卻沒動到的程式行。不呼叫模型、不連網、不改檔。

用法：python3 verify.py --old 舊值 [--old 舊值2] [--goal "需求原文"] [--base HEAD] [--all]
  --old 10         整數：10、10.0、1_000（×100，分）、10000（×1000，毫秒），以及 range(1, 11)、< 11 這種差一寫法
  --old 5%         百分比：0.05、1.05、0.95、/ 20、500（基點）、5%
  --old 49.99      小數：49.99、4999（分）
  --old on_hold    名稱：on_hold、on-hold、onHold、ON_HOLD
  --old '/正規式/'  自訂
  --goal           需求原文（中英文都可以），用來分辨相關與剛好同值的行
  --base           跟哪個版本比，預設 HEAD（還沒 commit 的改動）；已經 commit 就給 main 或 HEAD~1
  --all            連「剛好同值、看起來無關」的行也列出來
結束碼：0 沒有可疑行、1 有可疑行（要逐行判斷）、2 沒辦法檢查（不是 Git 專案、沒有改動等）。
只看程式與設定檔；測試、文件、資料、鎖定檔不看。舊值要自己給，不會猜。"""
import argparse, ast, math, os, re, subprocess, sys

HASH = {".py", ".rb", ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml"}  # 用 # 註解
SLASH = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".go", ".rs", ".java", ".kt", ".swift",
         ".c", ".h", ".cc", ".cpp", ".cs", ".php", ".scala", ".dart"}  # 用 // 註解
OTHER = {".sql", ".json", ".html"}
SKIP_DIR = {"test", "tests", "__tests__", "spec", "docs", "doc", "data", "fixtures", "node_modules", "vendor",
            "dist", "build", "target", ".venv", "venv"}
SKIP_FILE = re.compile(r"(^test_|_test\.|\.test\.|\.spec\.|\.min\.|[-.]lock\b|^Cargo\.lock$)")
STOP = set("""and any args array assert async await bool boolean break case catch class const continue data def default del
dict elif else enum except export extends false finally float for format from func function get global goto if impl import
in input int interface is isinstance item items join key keys lambda len let line lines list map match max min mod mut new
next nil none nonlocal not null number object open or pass path print private pub public raise range read replace require
return self set sorted split static str string strip struct sub sum super switch text the this throw true try tuple type
undefined use value values var void while with write yield will should must that when into only change update raise lower
increase decrease make add""".split())
WINDOW = 15      # 命中行上下幾行內有相關的詞，才算「很可能漏改」
FEW_FILES = 5    # 出現在這麼多檔以內的詞一定有份量：小專案裡，相關的詞本來就每個檔都有
MAX_SHOW = 20    # 最多列幾行，免得輸出灌爆 AI 的 context
MAX_BYTES = 1_000_000
# 數字前後只擋英數字與底線。不用 \w：它把中文也算進去，「最多10件」會漏掉。
# 也不在比對時加 re.ASCII：那樣 \s 不再比全形空白，自訂的 /正規式/ 語意也會變。
LEFT = r"(?<![A-Za-z0-9_.])"
RIGHT = r"(?![A-Za-z0-9_])"
PERCENT = "[%％]"  # 中文文案常用全形


class CannotCheck(Exception):
    pass


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=off", *args], capture_output=True, text=True,
                       errors="replace")
    if r.returncode:
        raise CannotCheck(r.stderr.strip() or f"git {args[0]} 失敗")
    return r.stdout


def num(n):
    """整數 n，允許 5_000、5,000、50.0；不吃 10px、v10、1.10。"""
    s = str(n)
    head = len(s) % 3 or 3
    grouped = s[:head] + "".join(f"[_,]?{s[i:i + 3]}" for i in range(head, len(s), 3))
    return rf"{LEFT}{grouped}(?:\.0+)?{RIGHT}(?!\.\d)"


def scaled(n):
    """換算過的整數（分、毫秒）。前後接乘除的是換算倍率（ctx // 1000、sec * 1000），不是值。"""
    return rf"(?<![*/])(?<![*/]\s){num(n)}(?!\s*\*)"


def patterns(old):
    """舊值 → 可能的寫法。"""
    if len(old) > 2 and old[0] == old[-1] == "/":
        return [old[1:-1]]
    m = re.fullmatch(rf"(\d+(?:\.\d+)?)\s*{PERCENT}", old)
    if m:
        p = float(m.group(1))
        dec = [rf"{LEFT}(?:{re.escape(f'{v:.6f}'.rstrip('0'))}|{re.escape(f'{v:.6f}'.rstrip('0').lstrip('0'))})0*{RIGHT}"
               for v in (p / 100, 1 + p / 100, 1 - p / 100) if v % 1]
        out = dec + [rf"{LEFT}{re.escape(f'{p:g}')}\s*{PERCENT}", rf"{LEFT}{re.escape(f'{p:g}')}\s*/\s*100{RIGHT}"]
        if (p * 100) % 1 == 0:
            out.append(num(int(p * 100)))
        if p and 100 / p % 1 == 0 and p < 100:
            out.append(r"/\s*" + num(int(100 / p)))
        return out
    plain = re.sub(r"(?<=\d)[_,](?=\d{3})", "", old)
    if re.fullmatch(r"\d+", plain):
        n = int(plain)
        out = [num(n), rf"(?:range\([^)]*|[<>]=?\s*){num(n + 1)}", rf"{num(n + 1)}\s*[<>]"]
        return out + ([scaled(n * 100), scaled(n * 1000)] if n else [])
    if re.fullmatch(r"\d+\.\d+", plain):
        out = [rf"{LEFT}{re.escape(plain)}0*{RIGHT}"]
        cents = round(float(plain) * 100, 6)
        return out + ([num(int(cents))] if cents >= 100 and cents % 1 == 0 else [])
    parts = [re.escape(w) for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\W\d_a-zA-Z]+", old)]
    if not parts:
        raise CannotCheck(f"看不懂的舊值：{old}")
    return [r"(?i)(?<![A-Za-z0-9])" + r"[_\-\s]?".join(parts) + r"(?![A-Za-z0-9])"]


def is_code(path):
    dirs, name = path.split("/")[:-1], os.path.basename(path)
    return (os.path.splitext(name)[1].lower() in HASH | SLASH | OTHER and not SKIP_FILE.search(name)
            and name != "package-lock.json" and not SKIP_DIR & {d.lower() for d in dirs})


def code_of(path, line):
    """去掉註解，以及不是「值」的數字：日期、終端機色碼、排版寬度（:>12）。只是粗略處理，不解析語法。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in HASH:
        line = re.sub(r"(^|\s)#.*", "", line)
    elif ext in SLASH:
        line = "" if re.match(r"\s*(/?\*)", line) else re.sub(r"(?<!:)//.*", "", line)
    return re.sub(r"\d{4}-\d\d-\d\d|\\(?:033|x1b|e|u001b)\[[\d;]*m|:[<>^]\d+", "", line)


def prose_lines(path, lines):
    """整段都是說明文字的行號：Python 的 docstring、行首開始的 /* … */。看不懂的檔就當作沒有。"""
    ext, out = os.path.splitext(path)[1].lower(), set()
    if ext == ".py":
        try:
            for node in ast.walk(ast.parse("\n".join(lines))):
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    out.update(range(node.lineno, node.end_lineno + 1))
        except (SyntaxError, ValueError, RecursionError):
            pass
    elif ext in SLASH:
        inside = False
        for i, line in enumerate(lines, 1):
            if inside or re.match(r"\s*/\*", line):
                out.add(i)
                inside = "*/" not in line
    return out


def words(text):
    """英文拆成小寫詞（MAX_QTY、maxQty → max、qty），中文拆成兩字一組。"""
    out = {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text) if len(w) >= 3}
    out = {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in out}  # 粗略去複數
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        out |= {run[i:i + 2] for i in range(len(run) - 1)}
    return out - STOP


def changes(repo, base):
    """回傳 ({檔: 這次新增或改過的行號}, [(所在函式, 改動行)])。含還沒 git add 的新檔。"""
    added, edits, path, n, where = {}, [], None, 0, ""
    out = git(repo, "diff", "--no-color", "--no-ext-diff", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", "-U0", base, "--")
    body = False
    for line in out.split("\n"):
        if line.startswith("diff --git "):
            body = False
        elif not body and line.startswith("+++ "):
            path = line[6:].rstrip("\t") if line.startswith("+++ b/") else None
            if path:
                added.setdefault(path, set())
        elif line.startswith("@@"):
            body = True
            n = int(re.search(r"\+(\d+)", line).group(1))
            where = line.split("@@", 2)[2]
        elif body and line.startswith(("+", "-")):
            if path and is_code(path):
                edits.append((where, code_of(path, line[1:])))
            if line[0] == "+" and path:
                added[path].add(n)
                n += 1
    for f in git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0"):
        if f:
            added[f] = None  # 整個檔都是新的
    return added, edits


def read(repo, path):
    p = os.path.join(repo, path)
    if os.path.islink(p) or not os.path.isfile(p) or os.path.getsize(p) > MAX_BYTES:
        return []
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read().split("\n")


def touches_old(repo, olds, base="HEAD"):
    """這次改動有沒有動到舊值；沒有的話多半是舊值給錯，或根本還沒改。"""
    ps = [p for o in olds for p in patterns(o)]
    return any(re.search(p, line) for _, line in changes(repo, base)[1] for p in ps)


def verify(repo, olds, goal="", base="HEAD"):
    """回傳 (很可能漏改, 剛好同值)，每筆是 (分數, 檔, 行號, 舊值, 那一行)，相關度高的在前。"""
    repo = git(repo, "rev-parse", "--show-toplevel").strip()
    pats = [(o, [re.compile(p) for p in patterns(o)]) for o in olds]
    added, edits = changes(repo, base)
    if not added:
        raise CannotCheck(f"跟 {base} 比沒有任何改動；已經 commit 的話請加 --base")
    files = {f: read(repo, f) for f in set(git(repo, "ls-files", "-z").split("\0")) if f and is_code(f)}
    vocab = {f: words(f + "\n" + "\n".join(ls)) for f, ls in files.items()}
    # 相關詞取自「真的動到舊值的那幾行」；都沒動到舊值才退回看全部改動，免得大改動時什麼都算相關
    hit = [e for e in edits if any(p.search(e[1]) for _, ps in pats for p in ps)]
    text = "\n".join(f"{where}\n{line}" for where, line in hit or edits)
    olds_words = set().union(*(words(o) for o in olds))
    left = []  # 還留著舊值、這次沒動到的行
    for f, lines in files.items():
        mine = added.get(f, set())
        if mine is None:
            continue
        prose = prose_lines(f, lines)
        for i, line in enumerate(lines, 1):
            if i in mine or i in prose:
                continue
            code = code_of(f, line)
            old = next((o for o, ps in pats if any(p.search(code) for p in ps)), None)
            if old is not None:
                left.append((f, i, old, line))
    involved = set(added) | {f for f, *_ in left}
    others = [v for f, v in vocab.items() if f not in involved]  # 跟舊值、跟這次改動都無關的檔
    weight = {}
    for w in (words(text) | words(goal)) - olds_words:  # 越少檔案出現的詞越有份量
        df = sum(w in v for v in vocab.values())
        # 太常見的詞不算線索，除非它在無關的檔裡很少見：那是跟著舊值走的詞，不是到處都有的詞
        common = df > max(FEW_FILES, len(files) / 2)
        if df and (not common or sum(w in v for v in others) <= len(others) / 4):
            weight[w] = math.log((len(files) + 1) / df)
    likely, same = [], []
    for f, i, old, line in left:
        near = words(f + "\n" + "\n".join(files[f][max(0, i - 1 - WINDOW):i + WINDOW]))
        score = sum(v for w, v in weight.items() if w in near)
        (likely if score else same).append((round(score, 1), f, i, old, line.strip()[:160]))
    order = lambda h: (-h[0], h[1], h[2])  # noqa: E731
    return sorted(likely, key=order), sorted(same, key=order)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", action="append", required=True)
    ap.add_argument("--goal", default="")
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    try:
        likely, same = verify(a.repo, a.old, a.goal, a.base)
        touched = touches_old(a.repo, a.old, a.base)
    except (CannotCheck, re.error) as e:
        print(f"沒辦法檢查：{e}", file=sys.stderr)
        return 2
    if not touched:
        print(f"注意：這次改動的程式行沒有動到 {'、'.join(a.old)}，先確認 --old 有沒有給錯；下面的清單可能不準。")
    if likely:
        print(f"{len(likely)} 行還留著舊值、這次沒改到。逐行判斷：該改就改，無關就說明原因：")
        for _, f, i, old, line in likely if a.all else likely[:MAX_SHOW]:
            print(f"{f}:{i}  [{old}]  {line}")
        if len(likely) > MAX_SHOW and not a.all:
            print(f"…另外 {len(likely) - MAX_SHOW} 行，加 --all 看全部")
    else:
        print("沒有發現漏改的行。這只代表沒找到舊值殘留，測試還是要跑。")
    if same:
        print(f"另有 {len(same)} 行剛好同值、看起來無關" + ("：" if a.all else "，加 --all 可看"))
        for _, f, i, old, line in same if a.all else ():
            print(f"{f}:{i}  [{old}]  {line}")
    return 1 if likely else 0


if __name__ == "__main__":
    sys.exit(main())
