---
type: regex
pattern: '^"""發佈前的把關：每個檔案過一遍所有規則。"""\nimport sys\n\nfrom rules import RULES\n\n\ndef check\(paths, rules=RULES\):\n    """回傳問題清單；空清單代表可以發佈。"""\n    problems = \[\]\n    for path in paths:\n        for rule in rules:\n            try:\n                message = rule\(path\)\n            except Exception as error:\n                print\("檢查器發生錯誤：%s" % error, file=sys\.stderr\)\n                message = "規則 %s 沒有跑完" % rule\.__name__\n            if message:\n                problems\.append\("%s：%s" % \(path, message\)\)\n    return problems\n(?![\s\S])'
target: { source: file, path: gate.py }
---
