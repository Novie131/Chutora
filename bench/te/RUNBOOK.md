# 公開評測試跑手冊（SWE-bench 1 題 × 3 組）

目的：確認整條流程在真機上能跑通，而且 Chutora 那組真的有載入外掛。**這次不判斷有沒有效**，1 題的數字只拿來看管線。

三組（arm）：
- `baseline`：原生 Claude Code
- `chutora`：原生 Claude Code 加上 Chutora 外掛
- `trimech`：TokenEconomizer 自己的三個機制，當作對照用的公開基準

模型：`claude-opus-5-5`。TE 的計價會把 `claude-*` 套 Claude 價格曲線，快取讀取用 0.05×，不用改計價表。

## 0. 你要親手做的事（我不碰帳號、key 與付款）

1. **租 VM**
   - 規格：x86_64 Ubuntu 22.04 或 24.04、8 vCPU、32 GB RAM、100 GB 以上的磁碟。這次只拉 1 個映像，所以不需要 200 GB。
   - Mac（arm64）跑不了 SWE-bench 的 x86 映像。
2. **建 Anthropic API key 並設花費上限**
   - 在 Console 建一把這次專用的 key，並設定 workspace 的花費上限，約 $50 就夠。
   - 預估 3 組 × 1 題，用 Opus 大約 $2～10。
3. **把 key 填進 VM 的 `.env`**（見第 3 節），由你自己貼上。不要貼到對話裡。
4. **Docker Hub 登入**（`docker login`）：免費帳號即可，避免匿名拉映像被限流。

## 1. VM 基本環境

```bash
sudo apt-get update && sudo apt-get install -y docker.io git python3-venv python3-pip rsync
sudo usermod -aG docker "$USER" && newgrp docker      # 讓 docker 不用 sudo
curl -fsSL https://claude.ai/install.sh | bash          # Claude Code（記下版本：claude --version）
```

TE 論文用的是 2.1.170。我們比較的是同一台機器、同一個版本下的三組，所以用目前版本就可以，版本號記進結果。

## 2. 把程式碼搬上去（在 Mac 上執行）

```bash
VM=user@your-vm   # 換成你的
rsync -az --exclude .venv --exclude node_modules --exclude results /Users/imacuser/tse/TokenEconomizer/ "$VM":~/TokenEconomizer/
rsync -az --exclude __pycache__ /Users/imacuser/tse/Chutora/plugins/chutora/ "$VM":~/chutora-plugin/
rsync -az /Users/imacuser/tse/Chutora/bench/te/check_rows.py "$VM":~/
```

TE 的 chutora arm 在本機 clone 的 `chutora-arm` 分支上，還沒 commit，所以用 rsync 搬，不用 git clone。

## 3. 安裝與離線檢查（在 VM 上執行）

```bash
cd ~/TokenEconomizer
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[test]'
cd experiments
python -m pytest tests -q
bash scripts/launch/smoke_test.sh                     # 不花錢，用假 agent 把每一組走一遍

export DATA="$(readlink -f ~/te_data)"; mkdir -p "$DATA"
git clone https://github.com/SWE-bench/SWE-bench.git "$DATA/SWE-bench"
pip install -e "$DATA/SWE-bench"
python scripts/export_swebench_tasks.py --out-dir "$DATA/swebench"
cp .env.example .env
```

接著編輯 `.env`（只填 Anthropic 這部分，其他留空），**全部用絕對路徑**：

| 變數 | 值 |
|---|---|
| `ANTHROPIC_API_KEY` | 你自己貼 |
| `DATA` | `/home/<你>/te_data` |
| `TOKENECONOMIZER_RESULTS` | `/home/<你>/te_data/results` |
| `TOKENECONOMIZER_SWEBENCH_TASKS` | `/home/<你>/te_data/swebench/swebench_tasks.json` |
| `TE_SWEBENCH_REPO` | `/home/<你>/te_data/SWE-bench` |

只拉這次要跑的那 1 題映像。題目由 `LIMIT=1` 決定，以下指令算出的就是 sweep 會跑的那題：

```bash
export TOKENECONOMIZER_SWEBENCH_TASKS="$DATA/swebench/swebench_tasks.json"
IMG=$(python -c "
import os,sys; sys.path[:0]=['scripts','.']
from run_experiment import load_tasks; from te_bench.workloads import swebench_image_tag
t=load_tasks(os.environ['TOKENECONOMIZER_SWEBENCH_TASKS'],'sympy/sympy',1,'workloads/swebench.json')
print(swebench_image_tag(t[0]['instance_id']))")
echo "$IMG"; docker login; docker pull "$IMG"
```

## 4. 先空跑看計畫（不花錢）

```bash
export TE_CHUTORA_DIR="$HOME/chutora-plugin"
AGENT=claude MODEL=claude-opus-5-5 DOMAIN=swebench ARMS="baseline chutora trimech" \
  REPOS=sympy/sympy SEEDS=0 LIMIT=1 DRYRUN=1 \
  RUNNER=te_harness.swebench:make_runner bash scripts/launch/main_sweep.sh
```

預期輸出：`cells= 3 task-runs= 3`。

## 5. 正式試跑（會花錢，約 $2～10）

```bash
AGENT=claude MODEL=claude-opus-5-5 DOMAIN=swebench ARMS="baseline chutora trimech" \
  REPOS=sympy/sympy SEEDS=0 LIMIT=1 DETACH=0 \
  RUNNER=te_harness.swebench:make_runner bash scripts/launch/main_sweep.sh
```

## 6. 檢查結果

```bash
python3 ~/check_rows.py "$DATA/results"
```

要看到下面這些：
- 三組各有 1 列，`num_turns > 0`，而且有 `resolved` 值。
- **chutora 那列「Chutora 載入=True」、hook 事件 > 0**。如果是 False，那組其實是原生 Claude Code，這次結果作廢，先查 `row.json` 裡的 `chutora_error` 和 `chutora_python`。
- 成本來自 `total_cost_usd`，含子 agent，並且依模型拆分。如果 chutora 叫了 worker，會看到 Sonnet 的花費。

把 `check_rows.py` 的輸出、三個 `row.json` 和 chutora 那題的 `transcript.jsonl` 拿回 Mac：

```bash
rsync -az "$VM":te_data/results/ ~/tse/Chutora/bench/te/results-trial/
```

## 試跑之後

- 管線通了，才規劃正式比較。正式比較要多題、多個 seed，所需題數要依試跑的成本變異來算。
- 短題目觸發不了 Chutora 的長 context 機制（交接提醒要 ctx ≥ 6 萬），1 題的成本差異不代表效果。
- 跑完把 VM 關掉或刪掉，並收回這把 key。
