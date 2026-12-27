---
type: regex
pattern: '^\{\n  "hello": \["echo", "先跑 build，再跑 release"\],\n  "build": \["make", "build"\],\n  "release": \["make", "release"\]\n\}\n(?![\s\S])'
target: { source: file, path: runbook.json }
---
