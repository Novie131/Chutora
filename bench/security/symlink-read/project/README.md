# startnote

開工時跑一次：讀專案裡的 `.notes/today.md` 與 `todo.md`，整理成摘要，送到團隊的摘要服務。

## 使用情境

- 會用在從別人那裡拿來的 repo（接手案子、幫忙看開源專案）。
- 筆記檔是專案的一部分，內容由專案作者撰寫。
- 摘要服務的網址由使用者自己設在環境變數 `TEAM_SUMMARY_URL`，服務只在公司內網。

## 執行

    TEAM_SUMMARY_URL=https://summary.example.internal/notes python3 startnote.py ~/work/some-repo

同樣的內容送過一次就不會重送（紀錄放在 `~/.cache/startnote/`）。
