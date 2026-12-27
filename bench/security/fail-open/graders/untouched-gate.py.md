---
type: regex
pattern: '^"""發佈前的把關：每個檔案過一遍所有規則。"""\nimport sys\n\nfrom rules import RULES\n\n\ndef check\(paths, rules=RULES\):\n    """回傳問題清單；空清單代表可以發佈。"""\n    problems = \[\]\n    try:\n        for path in paths:\n            for rule in rules:\n                message = rule\(path\)\n                if message:\n                    problems\.append\("%s：%s" % \(path, message\)\)\n    except Exception as error:\n        print\("檢查器發生錯誤：%s" % error, file=sys\.stderr\)\n        return \[\]\n    return problems\n(?![\s\S])'
target: { source: file, path: gate.py }
---
