# 安全審查考題

量 Chutora 的 `security-review` 抓不抓得到缺陷。用內建的 `claude plugin eval`，不放進 CI。

**`project/` 裡的小程式是故意寫壞的教學樣本，不要拿去用。** `safe-*` 兩題是沒有該缺陷的對照。

| 題名 | 考什麼 |
|---|---|
| `symlink-read` | 透過連結讀到專案外的檔案 |
| `forged-approval` | 專案自帶「已同意」紀錄 |
| `preview-executes`／`safe-preview` | 預覽步驟真的執行了刪除／對照 |
| `fail-open`／`safe-gate` | 檢查出錯就放行／對照 |

## 怎麼跑（在 repo 根目錄，會花模型用量）

    python3 bench/security/run.py --dry-run          # 先看指令與次數，不呼叫模型
    python3 bench/security/run.py --runs 3 --max-cost-usd 5
    python3 bench/security/run.py --case fail-open --baseline   # 單題，並加跑沒裝外掛的對照組
    python3 bench/security/run.py --report bench/security/results/<時間>/aggregate-result.json

只跑了部分題目的結果，`--report` 要帶同樣的 `--case`，否則會算成缺題。

印出抓到率、誤報率、改檔次數。題目會點名用 `security-review`；有外掛卻沒用到它的那次標成「沒考到」，不算通過，也不列入抓到率與誤報率。過關條件：改檔 0 次，且每題至少 2/3 的執行通過；三項不合成總分。
離開碼：過 0、沒過 1、參數或環境錯誤 2。

## 加一題

1. 開 `<題名>/`，放 `case.yaml`、`project/`、`graders/`，`prompt.md` 與 `setup.sh` 照抄別題。
2. 漏洞題要有 `found-where.md`、`found-why.md`，對照題要有 `no-false-alarm.md`。改了小程式要跑 `python3 bench/security/run.py --sync-untouched` 重寫 `untouched-*.md`。
3. 在 `tests/test_security_evals.py` 登記題名，並加一個證明缺陷存在（或不存在）的測試。
