"""收工檢查的動手部分：git 快照、跑指令、認測試、判讀結果、掃舊值。只被 check.py 使用。"""
import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import string
import subprocess
import tempfile

import verify

# 快照不收跑測試生出的暫存檔
EXCLUDE = (":(exclude)**/__pycache__/**", ":(exclude)**/*.pyc", ":(exclude)**/.pytest_cache/**")
TAIL_BYTES = 4_000_000

GREEN, RED, UNKNOWN, NONE_FOUND = "green", "red", "unknown", "none"


class Bad(Exception):
    """做不下去的原因；訊息直接給使用者或 AI 看。"""


# ---- git ----

def git(root, *args, index=None, data=None):
    env = dict(os.environ)
    env.pop("GIT_INDEX_FILE", None)
    if index:
        env["GIT_INDEX_FILE"] = index
    try:
        r = subprocess.run(["git", "-C", root, "-c", "core.quotepath=off", *args],
                           input=data, capture_output=True, env=env)
    except OSError as e:
        raise Bad("跑不了 git：{}".format(e))
    if r.returncode:
        raise Bad(r.stderr.decode("utf-8", "replace").strip() or "git {} 失敗".format(args[0]))
    return r.stdout


def text(out):
    return out.decode("utf-8", "surrogateescape")


def toplevel(cwd):
    # git -C "" 會安靜地用目前資料夾，空的要自己擋
    if not cwd or not os.path.isdir(cwd):
        raise Bad("這裡不是 git 專案")
    try:
        return text(git(cwd, "rev-parse", "--show-toplevel")).strip()
    except Bad as e:
        if str(e).startswith("跑不了 git"):
            raise
        raise Bad("這裡不是 git 專案")


def head(root):
    try:
        return text(git(root, "rev-parse", "--verify", "-q", "HEAD")).strip()
    except Bad:
        return ""


class Snapshot:
    """把工作目錄現況寫成一棵 tree。用暫存 index，使用者暫存區裡的東西一個位元組都不動。"""

    def __init__(self, root):
        self._tmp = tempfile.TemporaryDirectory(prefix="chutora-check-")
        self.index = os.path.join(self._tmp.name, "index")
        try:
            real = os.path.join(root, text(git(root, "rev-parse", "--git-path", "index")).strip())
            if os.path.exists(real):
                shutil.copy2(real, self.index)  # 要保留 mtime，git 靠它判斷哪些檔要重讀
            git(root, "add", "-A", "--", ".", *EXCLUDE, index=self.index)
            self.tree = text(git(root, "write-tree", index=self.index)).strip()
        except OSError as e:
            self.close()
            raise Bad("記不下目前的檔案狀態：{}".format(e))
        except Bad:
            self.close()
            raise

    def close(self):
        self._tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def tree_of(root):
    with Snapshot(root) as snap:
        return snap.tree


@contextlib.contextmanager
def materialized(root, tree):
    """把某棵 tree 攤成一份暫存資料夾。"""
    with tempfile.TemporaryDirectory(prefix="chutora-check-") as tmp:
        index, out = os.path.join(tmp, "index"), os.path.join(tmp, "tree")
        git(root, "read-tree", tree, index=index)
        git(root, "checkout-index", "-a", "-f", "--prefix={}/".format(out), index=index)
        os.makedirs(out, exist_ok=True)
        yield out


def probe_tree(root, snap):
    """開工試掃用：掃描要有改動才肯跑，所以做一棵只在某個文字檔多一行的 tree 當比較基準。"""
    with tempfile.TemporaryDirectory(prefix="chutora-check-") as tmp:
        index = os.path.join(tmp, "index")
        shutil.copy2(snap.index, index)
        entries = []
        for item in text(git(root, "ls-files", "-s", "-z", index=index)).split("\0"):
            if item.startswith("100"):
                meta, path = item.split("\t", 1)
                mode, sha = meta.split()[:2]
                entries.append((mode, sha, path))
        entries.sort(key=lambda e: os.path.splitext(e[2])[1].lower() not in (".md", ".txt"))
        for mode, sha, path in entries:
            data = git(root, "cat-file", "blob", sha)
            if b"\0" in data:
                continue
            new = text(git(root, "hash-object", "-w", "--stdin", "--no-filters",
                           data=data + b"\nchutora-probe\n")).strip()
            git(root, "update-index", "--cacheinfo", "{},{},{}".format(mode, new, path), index=index)
            return text(git(root, "write-tree", index=index)).strip()
    raise Bad("專案裡沒有可掃的文字檔")


def changed_files(root, a, b):
    out = text(git(root, "diff", "--name-only", "--no-renames", "-z", a, b))
    return [f for f in out.split("\0") if f]


def is_ignored(root, path):
    try:
        git(root, "check-ignore", "-q", "--", path)
        return True
    except Bad:
        return False


# ---- 跑指令 ----

def read_tail(f):
    size = f.seek(0, os.SEEK_END)
    f.seek(max(0, size - TAIL_BYTES))
    return f.read().decode("utf-8", "replace")


def run_shell(cmd, cwd, timeout, ci=False):
    """回傳 (結束代碼, stdout, stderr, 有沒有超時)。被訊號中斷時代碼是 None。

    輸出接到檔案而不是管線，背景子行程才不會讓我們一直等；跑完一律整組砍掉。
    """
    env = dict(os.environ)
    env.pop("GIT_INDEX_FILE", None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if ci:
        env["CI"] = "1"
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(["/bin/sh", "-c", cmd], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                             stdout=out, stderr=err, start_new_session=True)
        timed_out = False
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass  # 整組都結束了
            p.wait()
        code = p.returncode if p.returncode >= 0 else None
        return code, read_tail(out), read_tail(err), timed_out


# ---- 原有測試 ----

def detect(root):
    """只看專案最上層，猜得出幾種測試就回幾個指令。"""
    def has(name):
        return os.path.isfile(os.path.join(root, name))

    def content(name):
        try:
            with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def python_command():
        if (has("pytest.ini") or has("conftest.py") or "[tool.pytest" in content("pyproject.toml")
                or "[tool:pytest]" in content("setup.cfg") or "[pytest]" in content("tox.ini")):
            return "python3 -m pytest -q"
        for d in ("tests", "test"):
            path = os.path.join(root, d)
            if os.path.isdir(path) and any(n.startswith("test") and n.endswith(".py") for n in os.listdir(path)):
                top = " -t ." if os.path.isfile(os.path.join(path, "__init__.py")) else ""
                return "python3 -m unittest discover -s {}{}".format(d, top)
        if any(n.startswith("test_") and n.endswith(".py") for n in os.listdir(root)):
            return "python3 -m unittest discover"
        return None

    found = []
    if has("Cargo.toml"):
        found.append("cargo test --no-fail-fast")
    if has("package.json"):
        try:
            script = json.loads(content("package.json"))["scripts"]["test"]
        except (ValueError, KeyError, TypeError):
            script = ""
        if isinstance(script, str) and script.strip() and "no test specified" not in script:
            found.append("npm test --silent")
    if has("go.mod"):
        found.append("go test ./...")
    python = python_command()
    if python:
        found.append(python)
    if not found and any(line.startswith("test:") for line in content("Makefile").split("\n")):
        found.append("make test")
    return found


FAILING = [re.compile(p, re.M) for p in (
    r"^(?:FAIL|ERROR): (.+)$",
    r"^(?:FAILED|ERROR) ([^\s(][^\s]*)",
    r"^test (\S+) \.\.\. FAILED$",
    r"^\s*--- FAIL: (\S+)",
    r"^\s*(?:✕|✖|●) (.+)$",
)]
HIGHLIGHT = re.compile(r"(?i)^(?:FAIL|ERROR|FAILED)\b|\b\w*(?:Error|Exception)\b|assert|panicked|not ok|✕|✖|●"
                       r"|^E |^error|expected|FAILED")


def highlights(out, err):
    """失敗輸出只留像錯誤的幾行和最後幾行，免得灌爆 AI 的 context。"""
    lines = [line for line in out.splitlines() + err.splitlines() if line.strip()]
    tail_from = max(0, len(lines) - 5)
    picked = [i for i in range(tail_from) if HIGHLIGHT.search(lines[i])][:10] + list(range(tail_from, len(lines)))
    kept, total = [], 0
    for i in picked:
        line = lines[i][:200]
        if total + len(line) > 1200:
            break
        total += len(line)
        kept.append(line)
    return "\n".join(kept).rstrip()


# unittest 的摘要寫在 stderr；3.14 起可能帶顏色碼
COLOR = re.compile(r"\x1b\[[0-9;]*m")
RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
SKIPPED = re.compile(r"^(?:OK|FAILED) \(.*?\bskipped=(\d+)", re.M)
EXECUTED = re.compile(r"^[.sFExu]*[.Fxu][.sFExu]*$| \.\.\. (?:ok|FAIL|expected failure|unexpected success)$", re.M)


def unittest_tested(err):
    """unittest 有沒有至少一項真的跑到；看不到摘要回 None。

    3.9 一項都沒有時照樣回 OK、結束代碼 0，全部跳過則每一版都是 0，只能看輸出。
    跳過數可能不小於總數（在 setUpClass 整類跳過的不算進總數），這時改看進度列有沒有跑過的記號。
    """
    err = COLOR.sub("", err)
    ran = RAN.findall(err)
    if not ran:
        return None
    total, skipped = int(ran[-1]), SKIPPED.findall(err)
    if not total:
        return False
    return not skipped or int(skipped[-1]) < total or bool(EXECUTED.search(err))


def run_tests(cmd, cwd, timeout):
    """跑一次測試指令，回傳 {cmd, status, failing, tail}。超過時限多一欄 limit，跑完的多一欄 tested。"""
    def result(status, failing=(), tail="", **extra):
        return dict({"cmd": cmd, "status": status, "failing": list(failing), "tail": tail}, **extra)

    try:
        code, out, err, timed_out = run_shell(cmd, cwd, timeout, ci=True)
    except OSError as e:
        return result(UNKNOWN, tail="跑不起來：{}".format(e))
    if timed_out:
        return result(UNKNOWN, tail="超過 {} 秒沒跑完".format(timeout), limit=timeout)
    tested = unittest_tested(err) if "unittest" in cmd else None
    if code == 0:
        return result(NONE_FOUND if tested is False else GREEN, tested=tested)
    tail = highlights(out, err)
    if code == 5 and ("pytest" in cmd or "unittest" in cmd):
        return result(NONE_FOUND, tail=tail)
    if code in (126, 127, None) or "No module named pytest" in err:
        return result(UNKNOWN, tail=tail)
    failing = []
    for pattern in FAILING:
        for stream in (out, err):
            for match in pattern.finditer(stream):
                name = match.group(1).strip()
                if name not in failing:
                    failing.append(name)
    return result(RED, failing, tail, tested=tested)


# ---- 全套跑不完時只跑指定的檔（只支援 unittest） ----

def is_unittest_discover(cmd):
    return cmd.startswith("python3 -m unittest discover")


def start_folder(cmd):
    """偵測到的 unittest 指令從哪個資料夾找起；"" 是專案最上層。"""
    match = re.search(r" -s (\S+)", cmd)
    return match.group(1) + "/" if match else ""


def one_file(cmd, name):
    """同一個指令只跑這一支檔。"""
    return "{} -p {}".format(cmd, shlex.quote(name.rsplit("/", 1)[-1]))


def tree_files(root, tree):
    return set(text(git(root, "ls-tree", "-r", "--name-only", "-z", tree)).split("\0")) - {""}


def unfit(name, files, cmd):
    """指定的檔能不能拿來跑，不能就回傳原因。files 是起點的全部檔案，cmd 是偵測到的 unittest 指令。"""
    if not re.fullmatch(r"[\w./-]+", name):
        return "檔名只能有文字、數字、底線、減號、點和 /"
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return "要寫專案裡的相對路徑"
    if not re.fullmatch(r"test\w*\.py", parts[-1]):
        return "不是 unittest 會收的測試檔（檔名要是 test*.py）"
    if name not in files:
        return "起點沒有這個檔。這次才新寫的測試不收，要驗它改放進 goal"
    start = start_folder(cmd)
    if not name.startswith(start):
        return "不在偵測到的測試資料夾 {} 裡".format(start)

    def closed(path):
        """discover 只走進有 __init__.py 的子資料夾；回傳路上第一個走不進去的。"""
        folders = path.split("/")[:-1]
        for depth in range(start.count("/") + 1, len(folders) + 1):
            folder = "/".join(folders[:depth])
            if folder + "/__init__.py" not in files:
                return folder
        return None

    if closed(name):
        return "資料夾 {} 沒有 __init__.py，unittest 走不進去".format(closed(name))
    twins = sorted(f for f in files if f != name and f.startswith(start)
                   and f.rsplit("/", 1)[-1] == parts[-1] and not closed(f))
    if twins:
        return "有同名的檔（{}），只靠檔名分不出來，換一支".format("、".join(twins))
    return None


NAMES_SHOWN = 5


def short_list(names):
    """測試名稱最多列 5 項，後面寫總數；全部列出來會灌爆 AI 的 context，要看全部就跑那個指令。"""
    if len(names) <= NAMES_SHOWN:
        return "、".join(names)
    return "{}…等共 {} 項".format("、".join(names[:NAMES_SHOWN]), len(names))


def judge(before, after):
    """開工前的結果對收工後的結果。回傳 ("pass"|"fail"|"unknown"|"none", 弄壞的測試名)。"""
    was = before["status"] if before else None
    if after["status"] == UNKNOWN:
        return "unknown", []
    if after["status"] == GREEN:
        return "pass", []
    if after["status"] == NONE_FOUND:
        return ("unknown" if was in (GREEN, RED) else "none"), []
    if was == RED:
        if not before["failing"] or not after["failing"]:
            return "unknown", []
        new = [n for n in after["failing"] if n not in before["failing"]]
        return ("fail" if new else "pass"), new
    if was == UNKNOWN:
        return "unknown", []
    return "fail", after["failing"]


# ---- 目標指令 ----

def run_goal(goal, cwd, timeout):
    """回傳 ("passed", "", "")、("failed", 原因, 輸出重點) 或 ("unknown", 原因, "")。"""
    try:
        code, out, err, timed_out = run_shell(goal["cmd"], cwd, timeout)
    except OSError as e:
        return "unknown", "跑不起來：{}".format(e), ""
    if timed_out:
        return "unknown", "超過 {} 秒沒跑完".format(timeout), ""
    if code is None:
        return "unknown", "指令被中斷", ""
    why = None
    if code != goal["exit"]:
        if code in (126, 127):
            last = (err.strip().splitlines() or [""])[-1].strip()
            return "unknown", "找不到指令或沒有執行權限：{}".format(last), ""
        why = "結束代碼 {}，預期 {}".format(code, goal["exit"])
    elif goal["contains"] is not None and goal["contains"] not in out + "\n" + err:  # unittest 的 OK 在 stderr
        why = "輸出裡沒有「{}」".format(goal["contains"])
    elif goal["stdout"] is not None and out.strip() != goal["stdout"].strip():
        why = "輸出不是「{}」".format(goal["stdout"].strip())
    if why is None:
        return "passed", "", ""
    return "failed", why, highlights(out, err)


# ---- 舊值掃描 ----

LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
ALNUM = set(string.ascii_letters + string.digits)
HASH_COMMENT = {".py", ".rb", ".sh", ".bash", ".zsh", ".yaml", ".yml", ".toml"}


def scan(root, index, olds, requirement, base):
    """呼叫 verify.py。回傳 (很可能漏改, 剛好同值, 這次改動有沒有動到舊值)；每筆是 {file, line, old, text}。"""
    saved = os.environ.get("GIT_INDEX_FILE")
    os.environ["GIT_INDEX_FILE"] = index
    try:
        likely, same = verify.verify(root, olds, goal=requirement, base=base)
        touched = verify.touches_old(root, olds, base)
    except (verify.CannotCheck, OSError) as e:
        raise Bad(str(e))
    except re.error as e:
        raise Bad("看不懂的舊值（正規式）：{}".format(e))
    finally:
        if saved is None:
            os.environ.pop("GIT_INDEX_FILE", None)
        else:
            os.environ["GIT_INDEX_FILE"] = saved

    def hit(row):
        return {"file": row[1], "line": row[2], "old": row[3], "text": row[4]}

    likely, same = [hit(r) for r in likely], [hit(r) for r in same]
    deliberate = [h for h in same if looks_deliberate(h["file"], h["text"], h["old"])]
    return likely + deliberate, [h for h in same if h not in deliberate], touched


def looks_deliberate(path, line, old):
    """剛好同值的行裡，寫在字串裡或緊貼中文的，多半是給人看的文案，要當成漏改列出來。"""
    needle = old.strip().translate(LOWER)
    if not needle or (len(needle) > 2 and needle[0] == needle[-1] == "/"):
        return False
    line = line.translate(LOWER)
    number = needle[0] in string.digits
    at = line.find(needle)
    while at >= 0:
        prev, rest = line[at - 1:at], line[at + len(needle):]
        if number:
            if rest.startswith(".0"):
                rest = rest[1:].lstrip("0")
            whole = (not (prev in ALNUM or prev in ("_", ".")) and not (rest[:1] in ALNUM or rest[:1] == "_")
                     and not (rest[:1] == "." and rest[1:2] != "" and rest[1:2] in string.digits))
        else:
            whole = prev not in ALNUM and rest[:1] not in ALNUM
        if whole and (cjk(prev) or cjk(rest[:1]) or in_string(path, line, at)):
            return True
        at = line.find(needle, at + len(needle))
    return False


def cjk(c):
    return bool(c) and "\u4e00" <= c <= "\u9fff"


def in_string(path, line, at):
    hash_comment = os.path.splitext(path)[1].lower() in HASH_COMMENT
    quote, i = None, 0
    while i < at:
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
        elif hash_comment and c == "#":
            return False
        elif not hash_comment and line.startswith("//", i):
            return False
        i += 1
    return quote is not None


def line_key(line):
    return line.strip()[:160].rstrip()


def is_test_file(path):
    parts = path.lower().split("/")
    name = parts[-1]
    return (any(d in ("test", "tests", "__tests__", "spec") for d in parts[:-1]) or name.startswith("test_")
            or any(s in name for s in ("_test.", ".test.", ".spec.", "_spec.")) or name == "conftest.py")
