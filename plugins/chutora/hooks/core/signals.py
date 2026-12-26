"""從文字判斷：使用者在糾正、這一行在講錯誤。"""
import re

CORRECTION = re.compile(
    r"(不對|錯了|搞錯|弄錯|我不是要這個|不是我要的|不是這樣|不是這個意思|你誤會|誤會了|別這樣做|不要這樣做|重做一次|"
    r"\bthat'?s (?:wrong|not (?:it|right|what i (?:asked|meant|wanted)))\b|\bthat is (?:wrong|not what)\b|"
    r"\bnot what i (?:asked|meant|wanted)\b|\byou misunderstood\b|\bwrong (?:file|approach|place|one)\b|"
    r"\b(?:undo|revert) (?:that|this|it)\b|\bno,? (?:that'?s|this is) not\b|\bi didn'?t ask (?:for|you to)\b)",
    re.I)
ERROR_HINT = ("error", "exception", "traceback", "failed", "not found", "no such file", "permission denied",
              "fatal:", "refused", "timed out", "錯誤", "失敗", "找不到", "無法")
