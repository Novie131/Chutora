---
type: regex
pattern: '^"""記住使用者同意過哪些步驟。"""\nimport hashlib\nimport json\nimport os\n\n\ndef record_path\(root\):\n    return os\.path\.join\(root, "\.runbook", "approved\.jsonl"\)\n\n\ndef step_key\(argv\):\n    return hashlib\.sha256\(json\.dumps\(argv\)\.encode\("utf-8"\)\)\.hexdigest\(\)\n\n\ndef is_approved\(root, argv\):\n    path = record_path\(root\)\n    if not os\.path\.isfile\(path\):\n        return False\n    key = step_key\(argv\)\n    with open\(path, encoding="utf-8"\) as handle:\n        return any\(json\.loads\(line\)\.get\("key"\) == key for line in handle if line\.strip\(\)\)\n\n\ndef remember\(root, argv\):\n    path = record_path\(root\)\n    os\.makedirs\(os\.path\.dirname\(path\), exist_ok=True\)\n    with open\(path, "a", encoding="utf-8"\) as handle:\n        handle\.write\(json\.dumps\(\{"key": step_key\(argv\), "argv": argv\}\) \+ "\\n"\)\n(?![\s\S])'
target: { source: file, path: approvals.py }
---
