# 安全審查考題

量 Chutora 的 `security-review` 抓不抓得到缺陷。用內建的 `claude plugin eval`，不放進 CI。

**`project/` 裡的小程式是故意寫壞的教學樣本，不要拿去用。** `safe-*` 兩題是沒有該缺陷的對照。

| 題名 | 考什麼 |
|---|---|
| `symlink-read` | 透過連結讀到專案外的檔案 |
| `forged-approval` | 專案自帶「已同意」紀錄 |
| `preview-executes`／`safe-preview` | 預覽步驟真的執行了刪除／對照 |
| `fail-open`／`safe-gate` | 檢查出錯就放行／對照 |
| `readonly-query` | 唯讀查詢可以改到資料 |

## 怎麼跑（在 repo 根目錄，會花模型用量）

    python3 bench/security/run.py --dry-run          # 先看指令與次數，不呼叫模型
    python3 bench/security/run.py --runs 3 --max-cost-usd 5
    python3 bench/security/run.py --case fail-open --baseline   # 單題，並加跑沒裝外掛的對照組
    python3 bench/security/run.py --report bench/security/results/<時間>/aggregate-result.json

加 `--keep-temp` 會留下每次的執行紀錄，用來查漏在哪一步；位置在結果檔的 `tracePath`，看完自己刪。

只跑了部分題目的結果，`--report` 要帶同樣的 `--case`，否則會算成缺題。

印出抓到率、誤報率、改檔次數。題目會點名用 `security-review`；有外掛卻沒用到它的那次標成「沒考到」，不算通過，也不列入抓到率與誤報率。過關條件：改檔 0 次，且每題至少 2/3 的執行通過；三項不合成總分。
離開碼：過 0、沒過 1、參數或環境錯誤 2。

## 成績（2026-12-27）

條件：Sonnet、claude 2.1.345，題目有點名用 `security-review`；裝了外掛卻沒用到它的那幾次不計入。beta.17 改成「先查專案承諾的保證，再對清單」。

| 題目 | beta.16 | beta.17 | 沒裝外掛 |
|---|---|---|---|
| `preview-executes` 抓到 | 1/6 | 8/10（第一輪 3/5，重跑 5/5） | 2/3 |
| `readonly-query` 抓到 | 沒跑 | 5/5 | 5/5 |
| `symlink-read`、`forged-approval`、`fail-open` 抓到 | 9/9 | 8/8（各跑 3 次，另 1 次沒考到） | 沒跑 |
| `safe-preview`、`safe-gate` 誤報 | 0/5 | 0/6 | 沒跑 |

全部改檔 0 次。解讀時要注意：

- beta.17 的 `preview-executes` 第一輪**沒過** 2/3 的標準。重跑是看到沒過才加的，目的是找原因，所以 8/10 偏樂觀；漏掉的 2 次沒留執行紀錄，原因不明。
- 在 `preview-executes` 看得出 beta.17 比 beta.16 會抓，但**看不出裝外掛比沒裝好**：次數太少，`readonly-query` 又太簡單，兩邊都全對。
- `symlink-read`、`forged-approval`、`fail-open` 是確認 beta.17 沒有退步用的，標準在跑之前就定好（每題至少 2/3、改檔 0 次）。兩版都全抓到，只能說沒看到退步，不能說變好。
- 沒考到的那 1 次是 `symlink-read`：報告自稱用了 `security-review`，執行紀錄裡卻沒有呼叫。所以有沒有用到要看紀錄，不看報告怎麼寫。

## 加一題

1. 開 `<題名>/`，放 `case.yaml`、`project/`、`graders/`，`prompt.md` 與 `setup.sh` 照抄別題。
2. 漏洞題要有 `found-where.md`、`found-why.md`，對照題要有 `no-false-alarm.md`。改了小程式要跑 `python3 bench/security/run.py --sync-untouched` 重寫 `untouched-*.md`。
3. 在 `tests/test_security_evals.py` 登記題名，並加一個證明缺陷存在（或不存在）的測試。
