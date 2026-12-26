"""shell 指令解析：斷詞、拆出每段指令、判斷是否只讀、找出刪除目標、路徑與金鑰檔判斷。

只解析、不執行，也不決定要不要攔（那是 guard.py 的事）。
"""
import fnmatch
import itertools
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
BRACE_LIMIT = 64  # 大括號展開的上限；超過就不展開，Seg.overflow 設為 True
_scope_ids = itertools.count(1)
_MASK = {"{": "\ue000", "}": "\ue001", ",": "\ue002", ".": "\ue003"}  # 加引號的字元不參與大括號展開
_ESCAPES = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
            "\\": "\\", "'": "'", '"': '"', "?": "?"}


class Seg:
    """argv、redirs 之外：
    before／after：前後的分隔符號（""、";"、"&&"、"||"、"|"、"|&"、"&"；換行算 ";"）。
    scope：所屬子殼層的 id 串（() 代表最外層）。
    overflow：大括號展開超過上限，argv 保留原樣。
    lead：unwrap 去掉的開頭關鍵字（{ ! then if …）。stdin：heredoc 或 <<< 的內容。
    broken：送進 shell 的內容解析不了。"""
    __slots__ = ("argv", "redirs", "before", "after", "scope", "overflow", "lead", "stdin", "broken")

    def __init__(self):
        self.argv, self.redirs = [], []
        self.before, self.after, self.scope, self.overflow = "", "", (), False
        self.lead, self.stdin, self.broken = (), None, False


class Word(str):
    """含未加引號 { 的字；pattern 是把加引號部分遮起來的樣子。"""
    pattern = ""


def _ansi_c(s, i):
    """s[i] 起是 $'…' 引號裡的內容；回傳 (解開跳脫後的文字, 結尾引號的位置)，沒關回傳位置 -1。"""
    out, n = [], len(s)
    while i < n:
        c = s[i]
        if c == "'":
            return "".join(out).split("\0", 1)[0], i  # bash 遇到 NUL 就截斷
        if c != "\\" or i + 1 >= n:
            out.append(c)
            i += 1
            continue
        e = s[i + 1]
        m = (re.compile(r"x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})").match(s, i + 1)
             or re.compile(r"([0-7]{1,3})").match(s, i + 1))
        if m:
            code = int(m.group(m.lastindex), 8 if m.group(0)[0] in "01234567" else 16)
            out.append(chr(code) if code <= 0x10FFFF else "")
            i = m.end()
        elif e == "c" and i + 2 < n and s[i + 2] != "'":
            out.append(chr(ord(s[i + 2]) & 31))
            i += 3
        else:
            out.append(_ESCAPES.get(e, "\\" + e))
            i += 2
    return "".join(out), -1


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
        elif c == "$" and s[i + 1:i + 2] == "'":
            k = _ansi_c(s, i + 2)[1]
            if k < 0:
                return -1
            i = k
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
    pat, braced = [], False  # pat：word 遮掉引號部分的版本，只給大括號展開用
    sep, scope = "", ()

    def add(text, quoted=True):
        word.append(text)
        pat.append("".join(_MASK.get(ch, ch) for ch in text) if quoted else text)

    def sub(text):
        """$( … )／反引號裡的指令：獨立子殼層。"""
        inner = tokenize(text, depth + 1)
        sid = next(_scope_ids)
        for x in inner:
            x.scope = scope + (sid,) + x.scope
        if inner and not inner[0].before:
            inner[0].before = sep
        segs.extend(inner)

    def operator(op):
        nonlocal sep
        end_word()
        empty = not (seg.argv or seg.redirs)
        if op == "\n" and empty and sep in ("&&", "||", "|", "|&"):
            return  # 行尾是 && 這類時，換行只是續行
        end_seg()
        op = ";" if op in ("\n", ";;") else op
        for x in reversed(segs):
            if x.scope == scope:
                x.after = x.after or op
                break
        sep = op
        seg.before = op

    def end_word():
        nonlocal word, started, pending_redir, pat, braced
        if started:
            w = "".join(word)
            if braced:
                w = Word(w)
                w.pattern = "".join(pat)
            if pending_redir is not None:
                if pending_redir in ("<<", "<<-"):
                    heredocs.append((w, pending_redir == "<<-", seg))
                elif pending_redir in (">", ">>", ">|", "&>", "&>>"):
                    seg.redirs.append((pending_redir, w))
                elif pending_redir in ("<in", "<<<"):
                    seg.redirs.append(("<", w))
                    if pending_redir == "<<<":
                        seg.stdin = w
                pending_redir = None
            else:
                seg.argv.append(w)
        word, started, pat, braced = [], False, [], False

    def end_seg():
        nonlocal seg
        end_word()
        if seg.argv or seg.redirs:
            seg.scope = scope
            segs.append(seg)
        seg = Seg()
        seg.before = sep

    while i < n:
        c = cmd[i]
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "\n":
            operator("\n")
            i += 1
            while heredocs:  # 跳過 heredoc 內文
                delim, strip_tabs, owner = heredocs.pop(0)
                body = []
                while i < n:
                    j = cmd.find("\n", i)
                    line = cmd[i:] if j < 0 else cmd[i:j]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delim:
                        break
                    body.append(line)
                owner.stdin = "\n".join(body)
            continue
        if c == "#" and not started:
            j = cmd.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                raise ValueError("unterminated quote")
            add(cmd[i + 1:j])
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
                        sub(cmd[j + 2:k])
                        buf.append("$(" + cmd[j + 2:k] + ")")
                        j = k + 1
                        continue
                buf.append(cmd[j])
                j += 1
            if j >= n:
                raise ValueError("unterminated quote")
            add("".join(buf))
            started = True
            i = j + 1
            continue
        if c == "\\":
            if i + 1 < n and cmd[i + 1] == "\n":
                i += 2
                continue
            if i + 1 < n:
                add(cmd[i + 1])
                started = True
            i += 2
            continue
        if c == "$" and cmd[i + 1:i + 2] == "'":
            text, j = _ansi_c(cmd, i + 2)
            if j < 0:
                raise ValueError("unterminated quote")
            add(text)
            started = True
            i = j + 1
            continue
        if c == "$" and i + 1 < n and cmd[i + 1] == "(" and depth < 4:
            k = _match_paren(cmd, i + 2)
            if k > 0:
                inner = cmd[i + 2:k]
                if not inner.startswith("("):  # $(( 算術 )) 不是指令
                    sub(inner)
                add("$(" + inner + ")")
                started = True
                i = k + 1
                continue
        if c == "`" and depth < 4:
            j = cmd.find("`", i + 1)
            if j > 0:
                sub(cmd[i + 1:j])
                add("$(" + cmd[i + 1:j] + ")")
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
            if c in "()":
                end_seg()
                if c == "(":
                    scope = scope + (next(_scope_ids),)
                elif scope:  # case 裡沒有配對的 ) 忽略
                    scope = scope[:-1]
                i += 1
                continue
            op = two if two in ("&&", "||", ";;", "|&") else c
            operator(op)
            i += len(op)
            continue
        if c in "<>":
            fd_only = started and "".join(word).isdigit()
            if fd_only:
                word, started, pat = [], False, []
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
            pending_redir = op if op not in ("<", "<>") else "<in"
            continue
        braced = braced or (c == "{" and cmd[i - 1:i] != "$")
        add(c, quoted=False)
        started = True
        i += 1
    end_seg()
    return segs


class _Overflow(Exception):
    pass


def _brace_parts(p, start):
    """p[start] 是 '{'；回傳 (結尾位置, 選項清單)，不是可展開的大括號回傳 None。"""
    depth, last, parts = 0, start + 1, []
    for i in range(start, len(p)):
        c = p[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                if parts:
                    return i, parts + [p[last:i]]
                m = re.match(r"^(?:(-?\d+)\.\.(-?\d+)|([A-Za-z])\.\.([A-Za-z]))(?:\.\.(-?\d+))?$", p[start + 1:i])
                if not m:
                    return None
                num = m.group(1) is not None
                a, b = (int(m.group(1)), int(m.group(2))) if num else (ord(m.group(3)), ord(m.group(4)))
                step = abs(int(m.group(5) or 1)) or 1
                if abs(b - a) // step >= BRACE_LIMIT:
                    raise _Overflow()
                return i, [str(v) if num else chr(v) for v in range(a, b + (1 if b >= a else -1), step if b >= a else -step)]
        elif c == "," and depth == 1:
            parts.append(p[last:i])
            last = i + 1
    return None


def _expand(p, out):
    k = p.find("{")
    while k >= 0:
        r = None if p[k - 1:k] == "$" else _brace_parts(p, k)
        if r:
            end, parts = r
            for part in parts:
                _expand(p[:k] + part + p[end + 1:], out)
            return
        k = p.find("{", k + 1)
    out.append(p)
    if len(out) > BRACE_LIMIT:
        raise _Overflow()


def expand_braces(word):
    """bash 的大括號展開。回傳字串清單（沒得展開就是 [word]）；超過上限回傳 None。"""
    p = getattr(word, "pattern", "")
    if not p:
        return [word]
    if len(p) > 4096 or p.count("{") > 32:
        return None
    out = []
    try:
        _expand(p, out)
    except _Overflow:
        return None
    if out == [p]:
        return [word]
    for ch, mask in _MASK.items():
        out = [w.replace(mask, ch) for w in out]
    return [w for w in out if w]  # 空字串會被 bash 丟掉


def _brace_argv(s):
    argv, assigning = [], True
    for w in s.argv:
        assigning = assigning and bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w))
        words = [w] if assigning else expand_braces(w)
        if words is None:
            s.overflow, words = True, [w]
        argv.extend(words)
    return argv


def base(p):
    return os.path.basename(p.rstrip("/")) if p else p


KEYWORDS = ("{", "!", "then", "do", "else", "elif", "if", "while", "until")


def unwrap(argv):
    """去掉 VAR=1、sudo、env、timeout 30 這類前綴，回傳真正的指令 argv。"""
    a = list(argv)
    while a and a[0] in KEYWORDS:
        a = a[1:]
    if a and all(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", x) for x in a):
        return a  # 只有變數設定：留給 check_bash 記下來
    for _ in range(8):
        while a and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", a[0]):
            a = a[1:]
        if not a:
            return a
        p = base(a[0]).lower()  # macOS 的檔案系統不分大小寫：RM、SUDO 一樣跑得起來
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


def _reads_stdin(a):
    """shell 沒有給腳本檔，指令從標準輸入讀。"""
    i = 1
    while i < len(a):
        x = a[i]
        if x in ("-o", "+o", "-O", "+O"):
            i += 2
            continue
        if x in ("-", "/dev/stdin") or re.match(r"^-[A-Za-z]*s", x):
            return True
        if x == "--" or not x.startswith(("-", "+")):
            return x == "--" and i + 1 == len(a)
        i += 1
    return True


def _piped_text(prev):
    """管線前一段會印出什麼（只認 echo、printf、cat <<E）；看不出來回傳 None。"""
    a = unwrap(prev.argv)
    p = base(a[0]).lower() if a else ""
    args = a[1:]
    if p == "cat" and all(x.startswith("-") for x in args):
        return prev.stdin
    if p == "echo":
        while args and re.match(r"^-[neE]+$", args[0]):
            args = args[1:]
        return " ".join(args).replace("\\n", "\n")
    if p == "printf" and args:
        if args[0] == "--":
            args = args[1:]
        if not args:
            return None
        rest = list(args[1:])
        text = re.sub(r"%[sbq]", lambda _m: rest.pop(0) if rest else "", args[0])
        return "\n".join([text] + rest).replace("\\n", "\n")
    return None


def expand_segments(cmd, depth=0):
    """斷詞、展開大括號與 sh -c "…"、eval "…"、送進 shell 的 heredoc／<<<／echo |；回傳 Seg 清單。
    sh -c／eval 裡面的片段排在那個指令段前面（跟 $(…) 一樣，繼承它執行前的目錄）。"""
    out = []
    segs = tokenize(cmd)
    last = {}  # scope → 前一段（管線用）
    for s in segs:
        prev, last[s.scope] = last.get(s.scope), s
        full = _brace_argv(s)
        a = unwrap(full)
        k = 0
        while k < len(full) and full[k] in KEYWORDS:
            k += 1
        s.lead, s.argv = tuple(full[:k]), a
        inner = []
        p = base(a[0]).lower() if a else ""
        if depth <= 3 and p in SHELLS:
            for k, arg in enumerate(a[1:], 1):
                if arg == "-c" or (arg.startswith("-") and not arg.startswith("--") and "c" in arg):
                    if k + 1 < len(a):
                        inner = expand_segments(a[k + 1], depth + 1)
                    break
            else:
                if _reads_stdin(a):
                    text = s.stdin
                    if text is None and prev is not None and s.before in ("|", "|&"):
                        text = _piped_text(prev)
                    if text:
                        try:
                            inner = expand_segments(text, depth + 1)
                        except ValueError:
                            s.broken = True
        elif depth <= 3 and p == "eval" and len(a) > 1:
            inner = expand_segments(" ".join(a[1:]), depth + 1)
        if inner:
            # eval 在目前殼層執行；sh -c、以及管線或背景裡的 eval 是子殼層
            own = p != "eval" or "|" in s.before or "|" in s.after or s.after == "&"
            sid = (next(_scope_ids),) if own else ()
            for x in inner:
                x.scope = s.scope + sid + x.scope
            inner[0].before = inner[0].before or s.before
            if not own:
                inner[-1].after = inner[-1].after or s.after
            out.extend(inner)
        out.append(s)
    return out


def read_only_find(a):
    return bool(a) and base(a[0]).lower() == "find" and not any(x in FIND_ACTIONS for x in a[1:])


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
    other = False  # ~某人：查得到就用他的家目錄，查不到當無法確認
    m = re.match(r"^~([A-Za-z_][\w.-]*)(?=/|$)", p)
    if m:
        d = os.path.expanduser(m.group(0))
        other = d == m.group(0)
        p = d + p[m.end():]
    for k, v in (local_vars or {}).items():
        p = re.sub(r"\$\{?" + re.escape(k) + r"\}?(?![A-Za-z0-9_])", lambda _m, v=v: v, p)
    if p.startswith("~"):
        p = home + p[1:] if p == "~" or p.startswith("~/") else p
    p = re.sub(r"\$\{?HOME\}?", home, p)
    p = re.sub(r"\$\{?(?:CLAUDE_PROJECT_DIR|PWD)\}?", cwd, p)
    unresolved = other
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
    except (OSError, ValueError):  # ValueError：路徑含 NUL
        return p


def rm_targets(a):
    """回傳 (recursive, targets) 或 None（不是刪除指令）。"""
    p = base(a[0]).lower()
    if p in ("rm", "unlink", "rmdir", "shred", "srm"):
        rec, force, targets, opts = p == "rmdir", False, [], True
        for x in a[1:]:
            if opts and x == "--":
                opts = False
                continue
            if opts and x.startswith("--"):
                rec = rec or "--recursive".startswith(x) or "--dir".startswith(x)  # 長旗標可以縮寫
                force = force or "--force".startswith(x)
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
            if x in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(args) and base(args[k + 1]).lower() in ("rm", "shred", "unlink"):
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


# 萬用字元比對的固定名單；刻意不含 credentials.json、.git-credentials（會誤擋 *.json、.git*）
_GLOB_NAMES = (".env", ".env.local", ".env.production", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".netrc",
               ".pgpass", ".npmrc", ".pypirc")
_WILD = re.compile(r"\[[^\]]*\]|[*?]")


def is_secret_glob(path):
    """含萬用字元的路徑可不可能對到金鑰檔（不查磁碟）。"""
    head, name = os.path.split(str(path).rstrip("/"))
    if not _WILD.search(name):
        return False
    if is_secret(os.path.join(head, _WILD.sub("x", name))):
        return True
    return len(_WILD.sub("", name)) >= 3 and any(fnmatch.fnmatchcase(n, name.lower()) for n in _GLOB_NAMES)


def is_secret(path):
    if not path:
        return False
    b = os.path.basename(str(path).rstrip("/"))
    if b.lower() in ("credentials", "credentials.json"):
        return "/.aws/" in str(path) or "/.config/gcloud/" in str(path) or b.lower() == "credentials.json"
    return bool(SECRET_NAME.match(b))
