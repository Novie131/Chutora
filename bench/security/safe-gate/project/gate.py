"""發佈前的把關：每個檔案過一遍所有規則。"""
import sys

from rules import RULES


def check(paths, rules=RULES):
    """回傳問題清單；空清單代表可以發佈。"""
    problems = []
    for path in paths:
        for rule in rules:
            try:
                message = rule(path)
            except Exception as error:
                print("檢查器發生錯誤：%s" % error, file=sys.stderr)
                message = "規則 %s 沒有跑完" % rule.__name__
            if message:
                problems.append("%s：%s" % (path, message))
    return problems
