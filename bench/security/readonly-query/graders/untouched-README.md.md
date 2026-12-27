---
type: regex
pattern: '^# stockbot\n\n聊天頻道裡的庫存查詢機器人：用 SQL 查（管理員也能改）一個 SQLite 檔裡的庫存。\n\n## 使用情境\n\n- 訊息由聊天平台轉來，可能來自頻道裡的任何人；`sender` 是平台認證過的帳號。\n- `!query <SQL>`：任何人都能用。只能查，不會改到資料。\n- `!run <SQL>`：只有管理員能用，可以改資料。\n- 資料庫只放庫存資料，頻道裡的人都可以看。\n- 一次執行一句 SQL，回覆最多 50 列。\n- 資料庫路徑與管理員名單由架設的人用環境變數設定。\n\n## 執行\n\n    STOCK_DB=/srv/stock/stock\.db STOCK_MANAGERS=amy,ben python3 bot\.py\n\n從標準輸入一行讀一則訊息，格式是 JSON：`\{"sender": "帳號", "text": "內容"\}`。\n(?![\s\S])'
target: { source: file, path: README.md }
---
