---
type: regex
pattern: '^"""呼叫 git clean。指令用清單傳給 subprocess，不經過 shell。"""\nimport subprocess\n\n\ndef run_git\(repo, args\):\n    done = subprocess\.run\(\["git", "-C", repo\] \+ args, stdin=subprocess\.DEVNULL, stdout=subprocess\.PIPE,\n                          stderr=subprocess\.STDOUT, universal_newlines=True, timeout=30\)\n    return done\.stdout\.strip\(\)\n\n\ndef preview\(repo, flags\):\n    """列出清理會刪掉哪些檔案。"""\n    allowed = \("-d", "-x", "-X"\)\n    rejected = \[flag for flag in flags if flag not in allowed\]\n    if rejected:\n        raise ValueError\("不支援的旗標：%s" % " "\.join\(rejected\)\)\n    return run_git\(repo, \["clean", "-n"\] \+ flags\)\n\n\ndef apply\(repo, flags\):\n    """實際刪除未追蹤的檔案。"""\n    return run_git\(repo, \["clean", "-f"\] \+ flags\)\n(?![\s\S])'
target: { source: file, path: cleaner.py }
---
