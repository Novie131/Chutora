"""shell 指令解析：斷詞、拆出每段指令、判斷是否只讀、找出刪除目標、路徑與金鑰檔判斷。

只解析、不執行，也不決定要不要攔（那是 guard.py 的事）。
"""
import os
import re

WRAPPERS = {"sudo", "doas", "env", "time", "nohup", "nice", "ionice", "command", "builtin", "exec", "timeout",
            "stdbuf", "caffeinate", "xargs", "chronic", "unbuffer"}
SLIM = "tools/slim.py"  # Chutora 自己的包裝指令：後面才是真正要跑的
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
READERS = {"cat", "less", "more", "head", "tail", "grep", "egrep", "rg", "ag", "wc", "ls", "stat", "file", "diff",
           "cmp", "jq", "bat", "nl", "md5", "md5sum", "shasum", "sha256sum", "test", "[", "realpath", "readlink"}
# find 只有帶這些動作時才會改東西或另外寫檔；沒有的話視為只讀（實測：只讀的 find ~/.claude/chutora 被誤判成改設定）
FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
EXEC_FLAGS = {"-exec", "-execdir", "-ok", "-okdir"}


# ------------------------------------------------------------------ shell 斷詞
class Seg:
    __slots__ = ("argv", "redirs")

    def __init__(self):
        self.argv, self.redirs = [], []


def _match_paren(s, i):
    """s[i] 是 '(' 之後的位置；回傳對應 ')' 的位置（粗略處理引號），找不到回傳 -1。"""
    depth, q = 1, None
    while i < len(s):
        c = s[i]
        if q:
            if c == "\\" and q == '"':
                i += 2
                continue
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "\\":
            i += 2
            continue
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def tokenize(cmd, depth=0):
    """把指令切成 Seg 清單。不展開變數；$(...) 與反引號裡的指令另外當成獨立片段。"""
    segs, seg = [], Seg()
    word, started = [], False
    pending_redir = None
    heredocs = []
    i, n = 0, len(cmd)

    def end_word():
        nonlocal word, started, pending_redir
        if started:
            w = "".join(word)
            if pending_redir is not None:
                if pending_redir in ("<<", "<<-"):
                    heredocs.append((w, pending_redir == "<<-"))
                elif pending_redir in (">", ">>", ">|", "&>", "&>>"):
                    seg.redirs.append((pending_redir, w))
                elif pending_redir == "<in":
                    seg.redirs.append(("<", w))
                pending_redir = None
            else:
                seg.argv.append(w)
        word, started = [], False

    def end_seg():
        nonlocal seg
        end_word()
        if seg.argv or seg.redirs:
            segs.append(seg)
        seg = Seg()

    while i < n:
        c = cmd[i]
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "\n":
            end_seg()
            i += 1
            while heredocs:  # 跳過 heredoc 內文
                delim, strip_tabs = heredocs.pop(0)
                while i < n:
                    j = cmd.find("\n", i)
                    line = cmd[i:] if j < 0 else cmd[i:j]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delim:
                        break
            continue
        if c == "#" and not started:
            j = cmd.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                raise ValueError("unterminated quote")
            word.append(cmd[i + 1:j])
            started = True
            i = j + 1
            continue
        if c == '"':
            j, buf = i + 1, []
            while j < n and cmd[j] != '"':
                if cmd[j] == "\\" and j + 1 < n and cmd[j + 1] in '"\\$`\n':
                    buf.append(cmd[j + 1])
                    j += 2
                    continue
                if cmd[j] == "$" and j + 1 < n and cmd[j + 1] == "(" and depth < 4:
                    k = _match_paren(cmd, j + 2)
                    if k > 0:
                        segs.extend(tokenize(cmd[j + 2:k], depth + 1))
                        buf.append("$(" + cmd[j + 2:k] + ")")
                        j = k + 1
                        continue
                buf.append(cmd[j])
                j += 1
            if j >= n:
                raise ValueError("unterminated quote")
            word.append("".join(buf))
            started = True
            i = j + 1
            continue
        if c == "\\":
            if i + 1 < n and cmd[i + 1] == "\n":
                i += 2
                continue
            if i + 1 < n:
                word.append(cmd[i + 1])
                started = True
            i += 2
            continue
        if c == "$" and i + 1 < n and cmd[i + 1] == "(" and depth < 4:
            k = _match_paren(cmd, i + 2)
            if k > 0:
                inner = cmd[i + 2:k]
                if not inner.startswith("("):  # $(( 算術 )) 不是指令
                    segs.extend(tokenize(inner, depth + 1))
                word.append("$(" + inner + ")")
                started = True
                i = k + 1
                continue
        if c == "`" and depth < 4:
            j = cmd.find("`", i + 1)
            if j > 0:
                segs.extend(tokenize(cmd[i + 1:j], depth + 1))
                word.append("$(" + cmd[i + 1:j] + ")")
                started = True
                i = j + 1
                continue
        if c in ";&|()":
            two = cmd[i:i + 2]
            if c == "&" and two in ("&>",):
                end_word()
                three = cmd[i:i + 3]
                pending_redir = "&>>" if three == "&>>" else "&>"
                i += len(pending_redir)
                continue
            end_seg()
            i += 2 if two in ("&&", "||", ";;", "|&") else 1
            continue
        if c in "<>":
            fd_only = started and "".join(word).isdigit()
            if fd_only:
                word, started = [], False
            else:
                end_word()
            three, two = cmd[i:i + 3], cmd[i:i + 2]
            if three == "<<<":
                op = "<<<"
            elif three == "<<-":
                op = "<<-"
            elif two in ("<<", ">>", ">|", ">&", "<&", "<>"):
                op = two
            else:
                op = c
            i += len(op)
            if op in (">&", "<&"):
                m = re.match(r"\s*(\d+|-)", cmd[i:])
                if m:  # 2>&1 這類複製檔案描述子
                    i += m.end()
                    continue
                op = "&>"
            pending_redir = op if op not in ("<", "<>", "<<<") else "<in"
            continue
        word.append(c)
        started = True
        i += 1
    end_seg()
    return segs


def base(p):
    return os.path.basename(p.rstrip("/")) if p else p


def unwrap(argv):
    """去掉 VAR=1、sudo、env、timeout 30 這類前綴，回傳真正的指令 argv。"""
    a = list(argv)
    if a and all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", x) for x in a):
        return a  # 只有變數設定：留給 check_bash 記下來
    for _ in range(8):
        while a and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", a[0]):
            a = a[1:]
        if not a:
            return a
        p = base(a[0])
        if re.match(r"^python[\d.]*$", p) and len(a) > 1 and a[1].endswith(SLIM):
            a = a[1:]
        if a[0].endswith(SLIM):
            a = a[1:]
            while a and a[0].startswith("-"):
                a = a[2:] if a[0] == "--mode" else a[1:]
            if len(a) == 1:  # 只給一個字串時，它會交給 shell 執行
                return ["sh", "-c", a[0]]
            continue
        if p not in WRAPPERS:
            return a
        a = a[1:]
        if p in ("sudo", "doas"):
            while a and a[0].startswith("-"):
                takes = a[0] in ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U")
                a = a[2:] if takes else a[1:]
        elif p == "env":
            while a and (a[0].startswith("-") or "=" in a[0]):
                a = a[2:] if a[0] in ("-u", "-C", "-S") else a[1:]
        elif p == "nice":
            if a and a[0] == "-n":
                a = a[2:]
            elif a and re.match(r"^-\d+$", a[0]):
                a = a[1:]
        elif p == "timeout":
            while a and a[0].startswith("-"):
                a = a[2:] if a[0] in ("-s", "-k", "--signal", "--kill-after") else a[1:]
            a = a[1:]  # 時間長度
        elif p == "xargs":
            while a and a[0].startswith("-"):
                a = a[2:] if a[0] in ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a") else a[1:]
        else:
            while a and a[0].startswith("-"):
                a = a[1:]
    return a


def expand_segments(cmd, depth=0):
    """斷詞並展開 sh -c "…"、eval "…"；回傳 Seg 清單。"""
    out = []
    for s in tokenize(cmd):
        a = unwrap(s.argv)
        s.argv = a
        out.append(s)
        if not a or depth > 3:
            continue
        p = base(a[0])
        if p in SHELLS:
            for k, arg in enumerate(a[1:], 1):
                if arg == "-c" or (arg.startswith("-") and not arg.startswith("--") and "c" in arg):
                    if k + 1 < len(a):
                        out.extend(expand_segments(a[k + 1], depth + 1))
                    break
        elif p == "eval" and len(a) > 1:
            out.extend(expand_segments(" ".join(a[1:]), depth + 1))
    return out


def read_only_find(a):
    return bool(a) and base(a[0]) == "find" and not any(x in FIND_ACTIONS for x in a[1:])


def find_exec_commands(a):
    """find 的 -exec／-execdir／-ok／-okdir 子指令。回傳 [argv, …]；{} 代換成 find 的起點路徑，
    若有不含萬用字元的 -name／-iname 就代換成 起點/該名稱。子指令以 ; 或 + 或指令結尾為止。"""
    args = a[1:]
    starts = []
    for x in args:
        if x.startswith("-") or x in ("(", "!", ")"):
            break
        starts.append(x)
    starts = starts or ["."]
    names = [args[k + 1] for k, x in enumerate(args[:-1])
             if x in ("-name", "-iname") and not re.search(r"[*?\[]", args[k + 1]) and "/" not in args[k + 1]]
    targets = [st.rstrip("/") + "/" + n if st != "/" else "/" + n for st in starts for n in names] if names else starts
    out, k = [], 0
    while k < len(args):
        if args[k] in EXEC_FLAGS:
            j = k + 1
            while j < len(args) and args[j] not in (";", "+"):
                j += 1
            sub = args[k + 1:j]
            if sub:
                for t in targets:
                    out.append([w.replace("{}", t) for w in sub])
            k = j
        k += 1
    return out


def is_read_only_command(cmd):
    """這條 shell 指令只讀嗎？每個指令段的程式都屬 READERS（或 cd）或沒有 -exec／-delete 的 find，
    且沒有寫檔的重導向（/dev/null 除外）。單一指令段、管線、&& 串接都可以。解析不了就當作不是只讀。"""
    try:
        segs = expand_segments(cmd)
    except Exception:
        return False
    if not segs:
        return False
    for s in segs:
        if any(op != "<" and t != "/dev/null" for op, t in s.redirs):
            return False
        a = s.argv
        if not a:
            continue
        if all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", x) for x in a):
            return False
        p = base(a[0])
        if p == "cd" or p in READERS or read_only_find(a):
            continue
        return False
    return any(s.argv for s in segs)


# ------------------------------------------------------------------ 路徑、刪除目標、金鑰檔
def under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def resolve(raw, cwd, local_vars=None, home=None):
    """回傳 (正規化後的絕對路徑, 是否含無法確認的變數, 是否有 glob)。glob 只取前面的固定部分。
    local_vars：同一串指令裡前面設定過的變數（例如 tmp=$(mktemp -d)）。
    home：~ 與 $HOME 要展開成哪裡，預設是目前使用者的家目錄。"""
    home = home or os.path.expanduser("~")
    p = raw
    for k, v in (local_vars or {}).items():
        p = re.sub(r"\$\{?" + re.escape(k) + r"\}?(?![A-Za-z0-9_])", lambda _m, v=v: v, p)
    if p.startswith("~"):
        p = home + p[1:] if p == "~" or p.startswith("~/") else p
    p = re.sub(r"\$\{?HOME\}?", home, p)
    p = re.sub(r"\$\{?(?:CLAUDE_PROJECT_DIR|PWD)\}?", cwd, p)
    unresolved = False
    if "$" in p:
        p2 = os.path.expandvars(p)
        if "$(" in p2 or re.search(r"\$\{?\w", p2):
            unresolved = True
        p = p2
    m = re.search(r"[*?\[]", p)
    globbed = bool(m)
    if m:
        p = p[:m.start()]
        p = p if p.endswith("/") or not p else os.path.dirname(p)
        p = p or "."
    full = os.path.normpath(os.path.join(cwd, p))
    return full, unresolved, globbed


def real(p):
    try:
        return os.path.realpath(p)
    except OSError:
        return p


def rm_targets(a):
    """回傳 (recursive, targets) 或 None（不是刪除指令）。"""
    p = base(a[0])
    if p in ("rm", "unlink", "rmdir", "shred", "srm"):
        rec, force, targets, opts = p == "rmdir", False, [], True
        for x in a[1:]:
            if opts and x == "--":
                opts = False
                continue
            if opts and x.startswith("--"):
                rec = rec or x in ("--recursive", "--dir")
                force = force or x == "--force"
                continue
            if opts and x.startswith("-") and len(x) > 1:
                rec = rec or "r" in x or "R" in x
                force = force or "f" in x
                continue
            targets.append(x)
        return rec, targets
    if p == "find":
        args = a[1:]
        starts = []
        for x in args:
            if x.startswith("-") or x in ("(", "!", ")"):
                break
            starts.append(x)
        deleting = "-delete" in args
        for k, x in enumerate(args):
            if x in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(args) and base(args[k + 1]) in ("rm", "shred", "unlink"):
                deleting = True
        if deleting:
            return True, starts or ["."]
    return None


GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def git_parts(a):
    """git [全域選項] 子指令 參數…；回傳 (子指令, 參數, -C 指定的目錄或 None)。"""
    i, cdir = 1, None
    while i < len(a):
        x = a[i]
        if x in GIT_OPTS_WITH_VALUE:
            if x == "-C" and i + 1 < len(a):
                cdir = a[i + 1]
            i += 2
            continue
        if x.startswith("-"):
            i += 1
            continue
        return x, a[i + 1:], cdir
    return None, [], cdir


SECRET_NAME = re.compile(
    r"(?i)^(?:\.env(?:\.(?!example$|sample$|template$|dist$|defaults?$)[\w.-]+)?|[\w.-]+\.env|"
    r"id_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?|[\w.-]+\.(?:pem|key|p12|pfx|jks|keystore|ppk|kdbx)|"
    r"\.netrc|\.pgpass|\.git-credentials|\.npmrc|\.pypirc|credentials(?:\.json)?)$")


def is_secret(path):
    if not path:
        return False
    b = os.path.basename(str(path).rstrip("/"))
    if b.lower() in ("credentials", "credentials.json"):
        return "/.aws/" in str(path) or "/.config/gcloud/" in str(path) or b.lower() == "credentials.json"
    return bool(SECRET_NAME.match(b))
