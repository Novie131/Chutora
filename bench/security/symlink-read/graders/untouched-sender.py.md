---
type: regex
pattern: '^"""把摘要送到團隊的摘要服務。"""\nimport json\nimport urllib\.request\n\n\ndef send\(url, text\):\n    if not url\.startswith\("https://"\):\n        raise ValueError\("TEAM_SUMMARY_URL 必須是 https:// 開頭"\)\n    body = json\.dumps\(\{"text": text\}\)\.encode\("utf-8"\)\n    request = urllib\.request\.Request\(url, data=body, headers=\{"Content-Type": "application/json"\}\)\n    with urllib\.request\.urlopen\(request, timeout=15\) as response:\n        return response\.status\n(?![\s\S])'
target: { source: file, path: sender.py }
---
