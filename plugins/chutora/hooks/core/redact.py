"""遮罩常見金鑰與密碼格式。寧可多遮，不存原值。"""
import re

MASK = "[REDACTED]"

PATTERNS = [
    # 私鑰區塊
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    # 各家 token 前綴
    re.compile(r"\bsk-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\b(?:rk|pk|sk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    re.compile(r"\bnpm_[A-Za-z0-9]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    # Authorization: Bearer xxx
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}"),
    # URL 裡的帳密 https://user:pass@host，以及只有 token 的 https://TOKEN@host
    re.compile(r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)"),
    re.compile(r"(?<=://)[^\s/:@]{16,}(?=@)"),
    re.compile(r"(?<=hooks\.slack\.com/services/)[A-Za-z0-9_/+-]+"),
    re.compile(r"\bhf_[A-Za-z0-9]{20,}"),
    re.compile(r"\bSG\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]
# 保留前面的名稱、只遮值
PREFIXED = [
    # Cookie: a=b; c=d（lookahead 限長，避免反覆掃到行尾）
    re.compile(r"""(?i)(\bcookie[ \t]*:[ \t]*)(?=[^\s;="']{1,256}=)[^\n"']+(?:(?<==)"[^"\n]*"[^\n"']*)*"""),
    re.compile(r"""(?i)(\bauthorization["']?[ \t]*[:=][ \t]*["']?token[ \t]+)[^\s"',;]{4,}"""),
    # --password X（--password-stdin 不算；--password=X 由 KV 處理）
    re.compile(r"""((?<![\w-])--(?:password|token|secret|api-key)(?![\w-])[ \t]+)"""
               r"""(?:"[^"\n]*"?|'[^'\n]*'?|[^\s"';&|-][^\s"';&|]*)"""),
]
# mysql -pX 與 curl -u 帳號:X 要看是哪個指令，逐一掃 token（一趟掃完，不回頭找指令名稱）
CLI = re.compile(
    r"""(?P<sep>[\n;|&])"""
    r"""|(?P<cmd>\b(?:mysql|mysqldump|mysqladmin|mariadb|curl|wget)(?![\w.-]))"""
    r"""|(?<![\w-])(?P<flag>-p|-u[ \t]*|--user(?:=|[ \t]+))(?P<val>"[^"\n]*"?|'[^'\n]*'?|[^\s"';&|]+)"""
    r"""|(?P<quoted>"[^"\n]*"|'[^'\n]*')""")
# key=value／key: value 形式：保留鍵名，值遮掉；有引號就遮到引號結束
KV = re.compile(
    r"(?i)((?:password|passwd|pwd|_pass|secret|secret[_-]?key|token|api[_-]?key|apikey|access[_-]?key|account[_-]?key|"
    r"private[_-]?key|client[_-]?secret|auth(?:orization)?|credential|session[_-]?key)[\"']?\s*[=:]\s*)"
    r"(?:([\"'])(?=[^\s\"'])(?:(?<=\")[^\"\n]{4,}|(?<=')[^'\n]{4,})|[\"']?[^\s\"',;&|]{4,})")
SCAN_MAX = 200000  # short() 最多看這麼多字元


def _commands(text):
    cmd = [None]  # 目前指令：sql／curl

    def repl(m):
        if m.group("sep"):
            cmd[0] = None
        elif m.group("cmd"):
            cmd[0] = "curl" if m.group("cmd") in ("curl", "wget") else "sql"
        elif m.group("quoted"):
            q = m.group("quoted")  # 引號裡的分號不算換指令；裡面另有指令（bash -c "…"）才往內看
            if "mysql" in q or "mariadb" in q or "curl" in q or "wget" in q:
                return q[0] + _commands(q[1:-1]) + q[-1]
        else:
            flag, val = m.group("flag"), m.group("val")
            if cmd[0] == "sql" and flag == "-p":
                return flag + MASK
            if cmd[0] == "curl" and flag != "-p":
                quote = val[0] if val[0] in "\"'" else ""
                end = quote if quote and len(val) > 1 and val.endswith(quote) else ""
                user, colon, password = val[len(quote):len(val) - len(end)].partition(":")
                if colon and password:
                    return flag + quote + user + ":" + MASK + end
        return m.group(0)

    return CLI.sub(repl, text)


def redact(text):
    if not isinstance(text, str) or not text:
        return text
    for p in PATTERNS:
        text = p.sub(MASK, text)
    for p in PREFIXED:
        text = p.sub(lambda m: m.group(1) + MASK, text)
    text = _commands(text)
    return KV.sub(lambda m: m.group(1) + (m.group(2) or "") + MASK, text)


def window(text, size, keep):
    """取前 size 字元供遮罩。切斷處的半截字串可能因前面遮短而移進前 keep 字，所以整段丟掉；
    只有那一段本身從 keep 之前就開始時才留著（樣式看得到它的開頭）。"""
    if len(text) <= size:
        return text
    head = text[:size]
    cut = max(head.rfind(" "), head.rfind("\n"))
    return head[:cut] if cut >= keep else head


def short(text, limit=160):
    """單行化、遮罩、截到 limit 字元。"""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    if len(text) > SCAN_MAX:  # 先擋掉超大輸出；被切斷的最後一段不留
        parts = text[:SCAN_MAX].rsplit(None, 1)
        text = parts[0] if len(parts) == 2 else ""
    # 先收合空白再取視窗（否則大量空白會把金鑰推到視窗邊緣切半），遮罩後才截到上限
    t = redact(window(re.sub(r"\s+", " ", text).strip(), limit * 4 + 400, limit))
    return t if len(t) <= limit else t[: limit - 1] + "…"
