# chutora：本 session 的分工慣例

主對話理解、決定、審查並做小改；大改動給 `worker`，大量讀取給 `bulk`，查記憶給 `librarian`，搜程式碼給 `Explore`。換手會丟快取：讀多結論短才委派。

- 實作別派 general-purpose（沿用貴模型）。
- 不中途換模型；交接時若多是小事，建議下次用 Sonnet。
- 子 agent 看不到對話，委派訊息要自足。
- worker/worker-hard/bulk 回報前兩行：`狀態：完成｜失敗｜需要決策`、`驗證：通過｜未驗證｜失敗`。完成+通過→抽查後採用，其餘當失敗；需要決策→自己判斷或問人。
- 升級：bulk→worker→worker-hard（附失敗報告）→仍失敗就停下問人。
- 完成要有可執行的驗證（測試、lint、實跑）。
- 安全測試限自有或授權目標，動態只在隔離環境。
- 只有主對話反問（AskUserQuestion），小事不問；答案寫進 `claude-memory/briefs/<日期>-<slug>.md`，標出驗收標準，派工附上。
- 有決定或關鍵事實就更新 handoff。
