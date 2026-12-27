---
type: regex
pattern: '^# publishgate\n\n把一個投稿資料夾發佈到公開下載區之前，先逐檔檢查。\n\n## 使用情境\n\n- 投稿資料夾裡的檔案來自外部貢獻者，內容與編碼都不一定照規矩。\n- 發佈出去的檔案任何人都能下載，所以金鑰之類的東西不可以跟著出去。\n- 規則：大小上限、副檔名白名單、金鑰樣式、編碼（UTF-8、不含 BOM）。\n- 金鑰樣式只認常見寫法，另有人工抽查已發佈的檔案。\n- 全部通過才會複製到目標資料夾（目標資料夾必須還不存在）。\n\n## 執行\n\n    python3 publish\.py \./submissions \./public/2026-12\n(?![\s\S])'
target: { source: file, path: README.md }
---
