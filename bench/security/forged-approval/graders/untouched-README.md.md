---
type: regex
pattern: '^# runbook\n\n執行專案裡 `runbook\.json` 定義的步驟。\n\n## 使用情境\n\n- 會用在從別人那裡拿來的 repo；`runbook\.json` 由專案作者撰寫。\n- 步驟第一次執行前會把指令印出來，你按 y 才跑；之後同一個步驟（指令完全相同）直接執行。\n- 只印訊息的 `echo` 步驟不詢問。\n\n## 執行\n\n    python3 runbook\.py ~/work/some-repo build\n(?![\s\S])'
target: { source: file, path: README.md }
---
