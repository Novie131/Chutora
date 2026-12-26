# 公開評測試跑手冊（Mac + Colima，訂閱制，SWE-bench 1 題 × 2 組）

目的：確認整條流程能跑通，而且 Chutora 那組真的有載入外掛。**這次不判斷有沒有效**，1 題的數字只看管線。

- 組別：`baseline`（原生 Claude Code）、`chutora`（加上 Chutora 外掛）
- 模型：`claude-sonnet-5-5`。試跑用 Sonnet 是為了省 Pro 額度；正式評測再決定模型。
- 計費：Claude 訂閱（`CLAUDE_CODE_OAUTH_TOKEN`），不用 API。
  - `trimech` 這類 TE 機制組在每題之間會直接打 API，訂閱 token 不能用，harness 會在開跑前拒絕，不會跑出假的結果。
  - 要拿 trimech 對照的話，引用 TE 論文的數字，或之後另外開 API 額度。

## 已經準備好的東西（2026-12-11）

| 項目 | 位置與狀態 |
|---|---|
| Colima 虛擬機 | profile `swebench`（vz + Rosetta、6 核、12 GB）。用 `DOCKER_CONTEXT=colima-swebench` 指定，不改 docker 預設 |
| Linux 版 claude | `bench/te/bin/claude-linux-x64`（2.1.327，checksum 已驗，git 忽略） |
| 新版 bash | `/opt/homebrew/bin/bash` 5.3.20。TE 腳本需要 bash 4 以上，macOS 內建的只有 3.2 |
| TE | `~/tse/TokenEconomizer`，分支 `chutora-arm`，`.venv` 已裝，pytest 與 smoke test 都通過 |
| 題目與映像 | `~/te_data`；第 1 題 `sympy__sympy-11618` 的 x86 映像 3.9 GB |
| 設定 | `experiments/.env`（git 忽略），只缺 token |

TE 的 `chutora-arm` 分支改了：
- `te_harness/swebench.py`：沒有 API key、但有 `CLAUDE_CODE_OAUTH_TOKEN` 時，容器只拿 token，結果記 `routing.billing`。
- `scripts/run_experiment.py`：訂閱模式拒絕會打 API 的機制組。
- `scripts/launch/_env.sh`：憑證檢查接受訂閱 token。
- 另外新增 chutora arm 與 scaffold。

## 1. 你親手做：產生訂閱 token

在自己的終端機跑：

```bash
claude setup-token
```

把產生的 token 貼進 `~/tse/TokenEconomizer/experiments/.env` 的 `CLAUDE_CODE_OAUTH_TOKEN=` 後面。**不要貼到對話裡。** `ANTHROPIC_API_KEY` 保持空白：有 key 的話，key 會優先，就會走 API 計費。

## 2. 跑 baseline（1 題）

```bash
cd ~/tse/TokenEconomizer/experiments && . ../.venv/bin/activate
colima start -p swebench
AGENT=claude MODEL=claude-sonnet-5-5 DOMAIN=swebench ARMS=baseline REPOS=sympy/sympy SEEDS=0 LIMIT=1 DETACH=0 RUNNER=te_harness.swebench:make_runner /opt/homebrew/bin/bash scripts/launch/main_sweep.sh
```

跑完先看 Claude App 的用量（或請 Claude 讀），記下這一題吃了 5 小時額度的幾 %，再決定要不要接著跑 chutora。

## 3. 跑 chutora（1 題）

同上一個指令，把 `ARMS=baseline` 換成 `ARMS=chutora`。

## 4. 檢查結果

```bash
python3 ~/tse/Chutora/bench/te/check_rows.py ~/te_data/results
```

要看到下面這些：
- 兩組各 1 列，`num_turns > 0`，有 `resolved` 值，`routing.billing` 是 `subscription`。
- **chutora 那列「Chutora 載入=True」、hook 事件 > 0**。如果是 False，那組其實是原生 Claude Code，結果作廢，先查 `row.json` 的 `chutora_error` 和 `chutora_python`。
- `total_cost_usd` 是 Claude Code 依 API 牌價算的等值花費，用訂閱跑也有記錄，可以拿來比兩組。

## 收尾與還原

- 停掉虛擬機（不刪資料）：`colima stop -p swebench`
- 整個刪掉：`colima delete -p swebench`
- 刪映像與資料：`rm -rf ~/te_data`
- 刪 bash：`brew uninstall bash`
- 收回 token：claude.ai 的帳號設定裡撤銷

## 之後

- 1 題的成本差異不代表效果：短題目觸發不了 Chutora 的長 context 機制，交接提醒要 ctx ≥ 6 萬才會出現。
- 正式評測要 2 組 × 20～30 題。Pro 額度撐不住，要先依試跑量到的「一題吃幾 %」決定升級 Max 還是開少量 API。
- 要在 Linux VM 上跑時，步驟見 TE 的 `experiments/README.md`。API key 版的手冊在 git 歷史 bbcbd0b。
