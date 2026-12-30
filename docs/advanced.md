# Chutora 進階說明

<p><a href="../README.md">← 回到 README</a> · <a href="advanced.en.md">English</a></p>

README 只留三分鐘上手；這份是完整說明。

<a name="problem"></a>

## <img src="../assets/icons/puzzle.svg" width="26" height="26" alt=""> 這解決什麼問題

用 Claude Code 一陣子，常會遇到兩件事：

- **貴**：所有事都由主對話的 Opus 親自做，包括讀長 log、看一堆截圖、改幾十個檔案。這些工作大多用便宜的模型就夠了。
- **對話越聊越長**：每一則訊息、每一次讀檔的結果，之後每一輪都會重新送給模型一次。對話拖到後面，大部分花費都在重讀舊內容。實測一位重度使用者的 21 個 session，主對話每次呼叫的 context 中位數約 24 萬 token。

這個 plugin 的做法像一位主管帶團隊：主管（主對話）聽你說、想清楚、決定派給誰；動手的工作交給組員（Sonnet、Haiku）在各自的桌上做完，只把結論交回來，主管的桌面因此保持乾淨。桌面快滿時，主管先寫好交接筆記，清掉桌面後照筆記繼續做。

**適合**：已經在用 Claude Code、常做多步驟工作（改程式、讀 log、查資料），想省錢或不想讓長對話失控的人。只偶爾問一兩句話的話，分工的好處不明顯。

---

<a name="usage"></a>

## <img src="../assets/icons/bubble.svg" width="26" height="26" alt=""> 裝完之後怎麼用

照平常講話就好，主對話會自己判斷要不要派工：

| 你說 | 誰處理 |
|---|---|
| 「幫我想清楚這該怎麼做」 | 主對話自己想（難題可先 `/model opus`） |
| 「照剛才講的做」 | worker（Sonnet）動手，做完先驗證再回報 |
| 「看一下這 18 張截圖有沒有跑版」「這份 log 為什麼失敗」 | bulk（Haiku）讀完只回結論 |
| 「我之前有記過 X 嗎」 | librarian（Haiku）查記憶，附出處 |
| 「這個 API 新版怎麼設定」 | research skill 查外部資料，回答附來源，官方資料存進 `claude-memory/web/` |
| 「交接一下」 | handoff skill 寫 `handoff.md`，之後可以 `/clear` |

想強制指定某個 agent，用 `@agent-chutora:worker`。

預設不會再提醒你對話變長。每次壓縮前（PreCompact）與結束對話時（SessionEnd），腳本會自動寫一份 `handoff-auto.md`；你說「交接一下」時，Claude 仍會用 handoff skill 寫 `handoff.md`。之後不管是自動壓縮、`/clear` 還是隔天開新對話，交接筆記都會自動帶回來，不用重新解釋一次。

### 名詞小抄

- **context**：模型這一輪看得到的全部內容，包括系統提示、對話紀錄、工具結果。以 token 計算，越長越貴。
- **子 agent（subagent）**：主對話派出去的助手，在自己獨立的 context 裡工作，只把結論交回來。
- **skill**：可以呼叫的固定作業流程，例如寫交接筆記的 `handoff`。
- **hook**：Claude Code 在特定時機自動執行的腳本，例如 session 開始時、你送出訊息時。
- **effort**：模型思考的力道。越高想得越久，也越貴。
- **自動壓縮（autocompact）**：context 快滿時，Claude Code 把舊對話壓成摘要。
- **Cowork**：Claude 桌面版的代理工作模式。

---

<a name="modes"></a>

## <img src="../assets/icons/sliders.svg" width="26" height="26" alt=""> 三種模式、語言與每週回顧

### 三種模式

模式改的是 session 開始時帶進主對話的派工慣例，加上噪音輸出瘦身與 MCP 瘦身的門檻、反問一次最多幾題（省錢 3、平衡 4、品質 5）。各 agent 用的模型和 effort 寫在 agent 檔案裡，plugin 沒辦法依模式改，所以切換模式不會讓 worker 換成別的模型。實際效果取決於 Claude 照慣例做的程度。

| 模式 | 實際改變 |
|---|---|
| 省錢 `economy` | 更積極派工：讀超過 3 個檔、看圖、讀長 log、指令輸出很長都交給 bulk 或 Explore；小修改也整包交給 worker；worker 失敗先補背景重派一次再升級；驗證只跑相關的測試 |
| 平衡 `balanced`（預設） | 照分工慣例做，不額外調整 |
| 品質 `quality` | worker 失敗一次就直接升級 worker-hard；主對話親自看過關鍵 diff 才採用；驗證跑完整測試套件；牽涉設計取捨先問你 |

切換：`/chutora mode economy`（或 `balanced`、`quality`，也可以打「省錢」「平衡」「品質」）。設定存在 `~/.claude/chutora/mode`，新對話開始時生效，切換的那個對話也會照新模式做。刪掉這個檔就回到預設。

### 語言

提醒訊息、交接提示、狀態列和 `/chutora` 會依序看：

1. 環境變數 `CHUTORA_LANG`（`zh` 或 `en`）
2. `~/.claude/chutora/lang`（用 `/chutora lang zh`、`/chutora lang en` 寫入；`/chutora lang auto` 刪除）
3. `~/.claude/chutora/lang-detected`：每次送出提示時在本機依內容自動寫入（去掉網址與程式碼；漢字占字母 30% 以上記 `zh`，否則拉丁字母 20 個以上記 `en`，太短不更新；已有值時要連續兩則都是另一種語言才切換，一則英文罐頭提示不會翻掉），不會多送任何內容給模型
4. 系統語言 `LC_ALL`、`LC_MESSAGES`、`LANG` 第一個有值的，`zh` 開頭就用中文
5. 都沒有就用英文

macOS 從 Dock 或 VS Code 啟動時，常常沒有設定 `LANG`。看到英文提醒的話，執行一次 `/chutora lang zh` 就會固定成中文。

### 每週回顧

每個 ISO 週的第一個對話開始時，畫面上會出現一行估算：過去 7 天子 agent 處理的 token，如果改由主對話最常用的模型處理，依 API 牌價要多花多少。

- 只算模型價差，不含 context 隔離省下的重讀成本，所以是保守的估計。
- 訂閱方案不是按 token 計費，這個數字只用來比較相對大小。
- 價格表與 `usage-stats` 共用；要看完整報表用 `/chutora:usage-stats`。
- 不想看：在 `~/.claude/settings.json` 的 `"env"` 加 `"CHUTORA_WEEKLY": "0"`。
- 有開噪音輸出瘦身時，同一行會附上「瘦身讓多少 token 沒進到 context」的估算。

### 噪音輸出瘦身

`npm install`、`pytest`、`cargo build` 這類指令常常印出幾百行進度和日誌，真正有用的只有錯誤和最後的摘要，但整段都會進到 context、之後每一輪重送。Chutora 用標準的 PostToolUse hook（`hooks/trim.py`）在結果進到 context 前先瘦身：

- **何時處理**：只處理成功的 Bash 指令，而且輸出超過門檻才動。門檻依模式：省錢 3000 字元或 80 行、平衡 4000 字元或 120 行、品質 8000 字元或 250 行。不認得的指令門檻加倍、保留更多。
- **怎麼瘦**：去掉色碼與 `\r` 進度覆寫，收斂進度列與重複行，保留開頭與結尾各數十行；含 error、fail、exception、traceback、warning、assert 等關鍵字的行一定保留，連同前後 2 行；測試結果、安裝摘要這類摘要行也保留。逐項列出的「這一項通過」（`... ok`、`PASSED` 這類每項一行的輸出）不算摘要，中段會略過；失敗與略過的項目照樣保留。瘦身省不到兩成就不動。
- **絕不動**：讀檔類指令（`cat`、`head`、`tail`、`sed`、`grep`、`ls`…）、`git diff`／`show`／`log`／`status`、已經自己接了 `| head`、`| grep` 的指令、`python -c`、JSON 輸出（`[INFO] …` 這類日誌標籤不算 JSON）、背景指令、Claude Code 自己已經另存的超大輸出。失敗的指令走 PostToolUseFailure，那裡不能改寫輸出，所以錯誤輸出一律完整保留。
- **原文一定留著**：存到 `~/.claude/chutora/raw/<tool_use_id>.log`（保留最近 50 份，只限你本人的帳號讀取），瘦身後的輸出最後一行會寫明路徑，Claude 需要被略過的內容時會用 Read 讀回來。
- **開關**：`/chutora trim off`（寫入 `~/.claude/chutora/trim`）或環境變數 `CHUTORA_TRIM=0`；`/chutora trim on` 改回。
- **省了多少**：累計瘦身掉的字元數記在 `~/.claude/chutora/trim-stats.json`，`/chutora` 與每週回顧會換算成 token 顯示。換算用「字元數÷4」，是估算。


### 讀檔去重

Claude 常在同一段對話裡反覆讀同一個沒改過的檔案，每讀一次就再付一次 token。`hooks/dedup.py`（PostToolUse，Read）在下面這些條件**全部**成立時，把結果換成一行「跟第 N 次讀的一樣、檔案沒變，請參考那次的結果」：

- 同一個 context：主對話與每個子 agent（hook 輸入的 `agent_id`）分開記，絕不跨 context。
- 同一個檔案、同一個範圍（offset／limit、起始行、行數），而且內容雜湊完全相同。
- 先前那次讀取的結果還在**目前這條對話鏈**上：hook 會讀 transcript，從最新一筆沿著 `parentUuid` 往回找那次的 `tool_use_id`。壓縮、`/clear`、`/rewind` 之後舊結果不在鏈上，就照常重讀；transcript 讀不到也一律不去重。
- 不是圖片、PDF、notebook，也不是被截斷的讀取；檔案至少 1500 字元。

Claude Code 自 2.1.86 起內建類似機制（重複讀取未變更的檔案時回傳 `file_unchanged`），但它由遠端旗標控制，社群回報 2.1.286 之後很多 session 不再觸發（[anthropics/claude-code#100265](https://github.com/anthropics/claude-code/issues/100265)）。內建機制有出手時，這個 hook 收到的不是完整內容，就什麼都不做。

開關：`/chutora dedup off`（寫入 `~/.claude/chutora/dedup`）或 `CHUTORA_DEDUP=0`。省下的量記在 `trim-stats.json` 的 `dedup` 欄，換算 token 是估算。

Cowork 的 `device_bash`（使用者電腦上的 shell）也會去重：指令是只讀（`cat`、`head`、`grep`、`ls`、不帶 `-exec` 的 `find` 等，沒有寫檔的重導向），而且「同一指令、完全相同的輸出」先前在這條對話鏈上出現過、之後沒被壓縮，輸出就換成一行說明（附上次時間）。輸出不到 400 字元不處理。這一步在 `mcptrim.py` 裡先於瘦身執行，同一個開關。

### MCP 輸出瘦身

`hooks/mcptrim.py`（PostToolUse，`mcp__.*`）處理 MCP 工具回傳的大坨資料，用 `updatedMCPToolOutput` 替換：

- **何時處理**：整份輸出超過門檻才動，門檻與保留量依模式：省錢 3000 字元／陣列留 20 筆，平衡 4000／30，品質 8000／60。省不到兩成就不動。
- **JSON**：長陣列保留前 N 筆並註明另有幾筆、連續相同的項目合併成一行、`null`、`""`、`[]`、`{}` 這類空欄位拿掉。字串欄位不截斷。
- **純文字與 Markdown 不動**：使用說明、文件內容這類輸出每一行都可能有用。0.15 曾把 Claude Docs connector 的 `guide` 說明砍掉 204 行，0.16 起預設不處理。真的想瘦身純文字，用 `/chutora mcp-trim text on`（或 `CHUTORA_MCP_TRIM_TEXT=1`）：會沿用噪音輸出瘦身的行規則（保留開頭、結尾、錯誤與摘要行），並截斷 JSON 裡的長字串（省錢 800、平衡 1500、品質 3000 字元）。
- **形狀照抄**：原本是字串就回字串，是 content 陣列就回 content 陣列；圖片等非文字區塊不動。
- **原文**：存到 `~/.claude/chutora/raw/<tool_use_id>.log`，輸出最後一行寫明路徑。
- **排除清單**：`/chutora mcp-trim exclude <server>`（`include` 恢復，改檔前備份成 `.bak`），或直接寫環境變數 `CHUTORA_MCP_TRIM_EXCLUDE`（逗號分隔）、`~/.claude/chutora/mcp-trim-exclude`（一行一個）。可以寫工具全名、前綴（`mcp__github__`），或只寫 server 名稱（`github`，等同 `mcp__github__`）。
- **開關**：`/chutora mcp-trim off` 或 `CHUTORA_MCP_TRIM=0`。

### 反問

參考 [github/spec-kit](https://github.com/github/spec-kit) 的 clarify 步驟（先找出講不清楚的地方問你，再把答案寫回規格），Chutora 做的是不需要寫整份規格的輕量版：

- **什麼時候問**：你說「先問我」或輸入 `/chutora ask`；你說「我不太清楚」「不確定」「你覺得呢」這類話（`hooks/ask.py` 會在提示旁帶入一句提醒）；或大任務需求模糊（會動多個檔案、範圍不明、有多種做法），由分工慣例讓主對話自己判斷。小事、已經講清楚的不問。只有主對話問，子 agent 不問。
- **怎麼問**：用 Claude Code 內建的 AskUserQuestion，一次最多省錢 3 題、平衡 4 題、品質 5 題；每題第一個選項是建議選項，也一定有「照預設、別問了」。只問會改變結果的：範圍（做／不做）、怎樣算完成、限制（不能動什麼）、邊界情況、取捨（快還是完整）。
- **答案去哪**：寫成 `claude-memory/briefs/<日期>-<slug>.md`（沒有 claude-memory 時放 auto memory 目錄的 `briefs/`），欄位是目標、範圍、驗收標準、限制、邊界情況、取捨；派工時附給 worker。「怎樣算完成」就是驗收標準，之後的落地驗收會直接用它。
- **開關**：`/chutora ask off` 或 `CHUTORA_ASK=0` 只關掉「你說不確定時」的提醒；`/chutora ask` 隨時可以強制先問。

### 危險守門（實驗中）

`hooks/guard.py`（PreToolUse，`Bash|Write|Edit|MultiEdit|NotebookEdit|Read|mcp__.*__device_bash`）在工具執行前檢查「永遠要問清單」，命中時回傳標準的 `hookSpecificOutput.permissionDecision` 與雙語的 `permissionDecisionReason`：

- **先問你（ask）**：force push（`--force`、`-f`、`--force-with-lease`、`+分支`）；推到 main／master（含沒寫分支、但目前就在 main）；`rm -rf` 或刪除專案外的檔案（暫存目錄底下除外）；刪掉整個專案或它的 `.git`；刪除路徑含無法確認的變數；讀寫 `.env`（`.env.example` 這類範本除外）與金鑰檔（`id_rsa`、`*.pem`、`*.key`、`.netrc`…）；`DROP TABLE`／`DROP DATABASE`／`TRUNCATE`；`terraform destroy`；`kubectl delete`；修改 `~/.claude/settings.json`、專案的 `.claude/settings.json` 或 Chutora 設定（含 `/chutora guard off`；`/chutora:route-setup` 執行 Chutora 自己目錄裡的 `apply_settings.py` 除外，因為它已經逐項問過你。同名但在別處的腳本、同一行另外重導向到設定檔、或改寫這支腳本本身，照樣要問）；`git reset --hard`；`git clean -f`；Claude 自己替自己開自動權限（跑 `/chutora ok … auto` 或改寫 `decisions.jsonl`，規則 `self-grant`，略過權限模式下直接擋）。刪除路徑的大括號（`{a,b}`、`{1..3}`）會展開後逐一檢查，展開超過 64 個當成無法確認；指令裡某一段檢查時出錯也會問你（規則 `check-error`），其他段已命中的規則照算。也會看 `{ …; }`、`if`／迴圈裡的指令、`for` 的值（最多代入 20 個）、送進 shell 的 heredoc／`<<<`／`echo … |`；程式名稱與敏感路徑不分大小寫，git 長旗標縮寫、`~使用者`、指向設定檔的捷徑、寫入 `~/.claude/chutora/projects/`、可能對到金鑰檔的萬用字元（`.env*`、`*.pem`、`id_*`）也認得。這是安全帶不是沙箱，看不出來的寫法仍然存在。
- **直接擋（deny）**：非常明確的災難：`rm -rf /`、`rm -rf ~`、刪除系統目錄、`mkfs`、`dd of=/dev/<磁碟>`。原因回給 Claude，請你自己決定要不要在終端機執行。
- **不誤攔**：指令先經過一個小型 shell 斷詞（引號、heredoc、`$(...)`、`sh -c`、`sudo`／`env` 前綴、`cd` 之後的路徑），所以 commit 訊息、`echo`、`grep` 裡「提到」這些字不會被攔；`git push origin feat/x`、`rm -rf node_modules`、`rm -rf build/` 都照常執行。解析不了（例如引號沒關）時退回保守的整段比對。這是盡力而為的檢查，不是沙盒。
- **權限模式**：PreToolUse hook 在任何權限模式下都會先執行。官方文件寫明 `deny` 在 bypassPermissions／`--dangerously-skip-permissions` 下仍然有效；`ask` 在 bypass 下怎麼處理文件沒寫，所以實測了 Claude Code 2.1.319 的 `claude -p`：預設模式、`--allowedTools Bash`（allow 規則）與 `--dangerously-skip-permissions` 下，被要求確認的指令都沒有執行（沒有人可以確認，記在 `permission_denials`），原因回給 Claude。互動模式下的確認畫面，以及互動式 bypass 模式的行為還沒實測（驗證步驟見[疑難排解](troubleshooting.md#在你自己的互動式-claude-code-驗證危險守門)）。在 bypassPermissions／dontAsk 模式下，原因會另外告訴 Claude「這次沒有執行，請向你說明、不要繞路」。
- **略過權限模式直接擋**：hook 輸入的 `permission_mode`（官方文件列出的值：`default`、`plan`、`acceptEdits`、`auto`、`dontAsk`、`bypassPermissions`）是 `bypassPermissions` 時，確認視窗可能被跳過，所以備份不了的六條規則 `force-push`、`rm-outside`、`rm-home`、`sql-drop`、`terraform-destroy`、`kubectl-delete`，加上 `self-grant`，由 ask 改成 deny，原因會說明是因為略過權限模式，並請你自己在終端機執行或關掉略過權限模式後重試。其他規則與其他模式完全不變；`claude -p --dangerously-skip-permissions` 實測 hook 收到的值就是 `bypassPermissions`。
- **自訂**：`~/.claude/chutora/always-ask` 一行一條：`<regex>` 額外要問（比對 Bash 指令全文，或檔案工具的路徑）、`deny: <regex>` 額外直接擋、`!<規則 id>` 移除一條預設規則（`/chutora guard rules` 列出 id）、`#` 開頭是註解。壞掉的 regex 會被略過，`/chutora doctor` 會列出來。
- **紀錄**：每次攔下都寫一筆到變更紀錄（見[記憶](#memory)）與觀察紀錄；之後同一個呼叫真的執行了（你按了允許），會補記 `user_response: approved`。
- **開關**：`/chutora guard off`（寫入 `~/.claude/chutora/guard`；這個指令本身也會先問你）或 `CHUTORA_GUARD=0`。

### 觀察紀錄（實驗中）

`hooks/observe.py`（PostToolUse、PostToolUseFailure、SubagentStop、UserPromptSubmit）把發生的事記到 `~/.claude/chutora/projects/<專案 id>/observations.jsonl`，是之後「從結果學習」的地基。

- **不花 token**：hook 不輸出任何東西。實測同一個任務各跑兩次，有這些 hook 的輸入 token 是 83,795／83,790，沒有的是 83,788／83,785，差距在每次執行本來就有的幾個 token 之內。
- **專案 id**：從 `CLAUDE_PROJECT_DIR`（沒有就用目前目錄）往上找 git repo，取 remote URL（去掉帳密與 `.git`）的 sha256 前 12 字元；沒有 remote 用 repo 根目錄路徑；不在 repo 裡用目錄路徑。同一個 repo 換位置 clone 也是同一個 id。資料夾裡的 `meta.json` 寫著它是哪個專案。
- **每筆內容**：時間、session、agent（`main` 或子 agent 類型）、訊號（`tool_ok`、`tool_fail`、`repeat_error`、`delegation_result`、`user_correction`、`user_choice`、`user_prompt`、`guard_ask`、`guard_deny`、`trimmed`、`reread`）、工具名、精簡摘要（指令、路徑、子 agent 描述，最多 160 字元）與輸出大小。**不存工具輸出內容**；一般提示只記長度；常見金鑰格式（`sk-…`、`ghp_…`、`AKIA…`、JWT、`Bearer …`、`password=…`、網址裡的帳密、私鑰區塊）一律遮罩。
- **糾正與選擇**：「不對」「錯了」「我不是要這個」「不是這樣」、`that's wrong`、`not what I asked` 這類話記成 `user_correction`；只回一個編號、「選 B」、以及 AskUserQuestion 的答案記成 `user_choice`。
- **被瘦身與重讀**：噪音輸出瘦身或 MCP 瘦身真的動手時記一筆 `trimmed`（工具、`kind`、原長度 `orig_chars`、省下 `saved_chars`）；讀檔去重判定重讀時記一筆 `reread`（專案內記相對路徑 `file`，專案外只記路徑的 sha256 前 12 字元 `file_hash`；第幾次 `n`、省下 `saved_chars`）。都只寫檔、不輸出，不增加 token。Claude Code 自己把超大輸出存成檔案（約 30 KB 以上）時，瘦身不會出手，也就不會有 `trimmed`。
- **隱私**：預設糾正句存前 160 字（已遮罩）、選擇存前 40 字。`/chutora observe privacy strict`（寫入 `~/.claude/chutora/observe-privacy`）或 `CHUTORA_OBSERVE_PRIVACY=strict` 時，糾正與選擇（含 AskUserQuestion 的答案）只記長度，不存你打的任何字；`/chutora observe privacy normal` 改回。環境變數優先於檔案，`/chutora` 與 doctor 會顯示目前設定。
- **輪替**：超過 5 MB 移到同一層的 `archive/`，最多留 5 份（`CHUTORA_OBSERVE_MAX_MB` 可調）。
- **開關**：`/chutora observe off`（寫入 `~/.claude/chutora/observe`）或 `CHUTORA_OBSERVE=0`。


### 決策引擎（實驗中）

`hooks/decide.py` 幫有限選項的決定（是非、多選一、等級）算信心分數，並決定能不能不問你就做。不呼叫任何模型，也不接 Laya／Clef，只取它們的方法論。

- **信心分數**：`p_i = w·(n_i+α)/(N+kα) + (1−w)·c_i`，`w = N/(N+m)`。`n_i` 是相似紀錄裡選過 i 的次數（每筆乘上相似度），`N` 總和，`k` 選項數，`c_i` 是 Claude 自己的估計（沒給就平均分配），`α=1`、`m=5`。你明確說過「這類以後可以自動／下次先問我」時，最近一次相似度 ≥0.8 的那句話當 `c`（給該選項 0.9），因為你的話比 Claude 的猜測準。
- **相似度**：規則式加權比對情境特徵（決定類型必須相同；類別、動作、路徑樣式、git 分支、檔案是否被追蹤、是不是可重新產生、專案），只採相似度 ≥0.6 的紀錄，不用向量資料庫。
- **校準**：每次事後知道答案就記一筆、算 Brier 分數；同類型的預測依 0.1 分桶，樣本 ≥5 的桶照實際命中率往回修（預測 0.7 那桶實際只對六成，就往下修）。`/chutora decide stats` 看平均 Brier 與各桶。
- **可復原（客觀檢查）**：在專案資料夾內是必要條件；git 追蹤且已 commit → 可復原；快取、build 產物這類可重新產生的 → 無影響；其他要靠自動備份成功才算可復原；推送遠端、寫外部服務 → 不可復原。
- **門檻**：可復原且無影響 ≥0.70 自動；可復原但有影響 ≥0.85 自動；不可復原且有影響永不自動。省錢模式 −0.05、品質模式 +0.05；沒有相似歷史時 +0.10；24 小時內復原過的相似情境不自動。
- **沒空選**（`--unattended`：你沒回、說「你決定」、排程無人）：選機率最高者並記理由；不可復原且有影響、或最高 <0.5 且不可復原 → 不做，記成待辦（`decision_todo`）。
- **自動之前一律建復原點**：檔案／資料夾複本（設定檔用 `--config` 加時間戳）、`git stash create`（不動工作區，掛在 `refs/chutora/restore/<id>`）。超過 200 MB 或 2 萬個檔案（`CHUTORA_BACKUP_MAX_MB` 可調）或寫入失敗 → 不自動。復原點在 `~/.claude/chutora/projects/<專案 id>/restore/`；`undo` 只認這個資料夾裡、內容對得上的復原點。刪除目標裡有巢狀 git repo 時，一律要備份成功。repo 自己的 git 設定（含已簽出的子模組）定義了 `filter.*` 或 `merge.*.driver` 時，不建 git 復原點，`undo` 也不執行 git 動作（避免執行 repo 指定的程式）。
- **接上守門**：只在「守門沒命中」或「只命中 `git-reset-hard`／`git-clean`」時才看；整段指令必須只有這件事（專案內的 `rm`／`rmdir`／`unlink`，可加 `cd`；或單獨一個 `git reset --hard`／`git clean`），有管線、重導向、`$`、反引號、`sudo` 或其他指令一律不放行。自動放行只認一般字元、引號與 `&&`：萬用字元、大括號、括號、反斜線、`#` 等寫法照常問你（略過權限模式下仍會先建復原點）；`~` 只能出現在 `git reset` 的版本裡（如 `HEAD~1`）；`git clean` 只接受常見選項。其他守門規則、你的 `always-ask` 規則、略過權限模式的 deny 都照守門，引擎碰不到。學到你同意這類可以自動、而且復原點建立成功，才回 `permissionDecision: "allow"`。實測 Claude Code 2.1.319：`allow` 會略過確認，但 settings 的 `permissions.deny` 仍然優先；所以自動放行要等 PostToolUse 確認真的執行了，才列入「待確認」。
- **怎麼開始學**：第一次遇到、你在確認畫面允許後，Chutora 問一次要不要以後自動；略過權限模式下，專案內刪除照常執行，但先建復原點、事後通知；守門問你 `git reset --hard`／`git clean` 時，原因後面會附 `/chutora ok <id> auto`。
- **通知**：每個自動動作寫進 `changes.jsonl`；當下由 PreToolUse 的 `additionalContext` 請 Claude 在回覆結尾附一行；之後每次你送出訊息，UserPromptSubmit 都會再請 Claude 附一行（多個合併成一行），直到你回應；狀態列顯示「待確認 N」。你已同意、而且情境幾乎相同（相似度 ≥0.95）的，只提醒當下那一次。沒有待確認時不輸出任何東西。
- **回饋**：`/chutora ok <id|all> auto`（知道了，這類以後可以自動）、`/chutora ok <id|all> ask`（知道了，但下次先問我）、`/chutora undo <id>`（用復原點還原、記成強烈負面〔權重 3〕、24 小時內相似的不再自動）、`/chutora ok <id>`（只標成已讀，不計入學習）、`/chutora changes`（列出待確認）。你打的 `/chutora ok`／`undo` 由 UserPromptSubmit hook 直接處理；Claude 自己跑 `ok … auto` 或改寫 `decisions.jsonl` 會被守門當成 `self-grant` 攔下（略過權限模式直接擋）。永遠要問清單上的類型不能學成自動。
- **給主對話用的命令列**：`decide.py score --type <題型> --options a,b [--claude a=0.7,b=0.3] [--path <路徑>] [--remote] [--unattended]`、`record <id> <答案>`、`snapshot [--config] [--git] --summary <說明> <路徑>…`、`undo <id>`、`pending`、`stats`。
- **紀錄**：`~/.claude/chutora/projects/<專案 id>/<本機 repo id>/decisions.jsonl`（同一個 repo 的 worktree 與主資料夾共用，另外 clone 的不共用）。舊版存在 repo 裡的 `claude-memory/decisions.jsonl` 不再讀取，也不搬、不刪，要自動放行的類型需重新同意一次。內容：題型、選項、情境特徵、預測機率、實際結果、是否自動、可復原程度、Brier。
- **說明按需帶入**：分工慣例裡沒有決策引擎的說明；只在下面幾種情況由 hook 帶入對應的短說明，其他時候一個字都不加：
  - 有待確認的自動動作 → UserPromptSubmit 請 Claude 在回覆結尾附一行（見「通知」）。
  - 你把決定交給 Claude（「你決定」「都可以」「你幫我選」「交給你」「you decide」「either is fine」「up to you」…）→ UserPromptSubmit 帶精簡用法（`decide.py score`／`snapshot`／`record`）。
  - Claude 要用 AskUserQuestion 問你 → PreToolUse 依你在同一個專案、同一題型（header）過去選過的答案算建議；有相關紀錄、而且分得出高下才帶一行「依你過去偏好建議選 X（信心 0.xx）」，並在那個選項的說明後面附註，讓你在對話框裡就看得到。沒有紀錄就什麼都不帶。實測 Claude Code 2.1.319：PreToolUse 會在對話框出現前觸發，但 `additionalContext` 要等你回答後才隨工具結果送到 Claude，所以另外用 `updatedInput`（不帶 `permissionDecision`，對話框照常出現）改選項說明；選項的 label 不動。你的答案由 PostToolUse 記進 `decisions.jsonl`（自己打字的回答、多選題不記；嚴格隱私時只存雜湊）。
  - 沒有人在場（排程或 headless）→ SessionStart 帶「沒人回應時怎麼自動選、什麼不能做」（`hooks/unattended.md`）。判斷依序：`CHUTORA_UNATTENDED=1`／`0` 強制；Claude Code 給 hook 的 `CLAUDE_CODE_SESSION_ATTENDED`（實測 2.1.319：`claude -p` 為 `0`、互動為 `1`；官方文件沒寫）；舊版沒有這個變數時，`CLAUDE_CODE_ENTRYPOINT=sdk-cli` 或 `CI`／`GITHUB_ACTIONS=true` 也算。SessionStart 的輸入沒有 `permission_mode`（實測），所以不看權限模式；略過權限模式的處理照舊在 PreToolUse。
  - 守門放行學過的動作 → 原本的 PreToolUse 一行通知。
- **token**：平常（互動、沒有待確認、沒把決定交給 Claude）和第 1 批一樣不多帶說明；實測（`claude -p`、Sonnet、`CHUTORA_UNATTENDED=0` 模擬互動）英文 41,895、改之前 42,184、第 1 批 41,864（多的 29 是 `/chutora` skill 說明多了 changes／ok／undo，固定在 skill 清單裡）。有一個待確認動作時每則訊息多約 240 token（中文）。`claude -p` 這類沒人在場的 session 會多帶無人值守說明（約 200 token，未實測）。
- **開關**：`/chutora decide off`（寫入 `~/.claude/chutora/decide`）或 `CHUTORA_DECIDE=0`，只停掉自動判斷；守門關掉時引擎也不會自動。

---

<a name="details"></a>

## <img src="../assets/icons/branch.svg" width="26" height="26" alt=""> 運作細節

### 為什麼這樣省

**路由發生在主對話之後，不是之前。** 判斷意圖就得先讀懂訊息，而讀懂就等於規劃了，所以沒辦法在前面放一個便宜的路由器。主對話永遠是入口（日常用 Sonnet、難題切 Opus），由它自己做或派工。

**分工不會自動省錢，要看交接成本。** 提示快取跟著模型與對話走，換模型或派子 agent 都要重付一次讀進 context 的費用；做錯了還要回頭重來。作者實測（2026-11，合成題、每組 2 次）：「Opus 規劃、Sonnet 動手」的 `opusplan` 比全程 Opus 貴 19%，強制委派貴 29～62%；依每一輪自動換便宜模型，掃本機 200 輪真實對話估算最多只省約 6%。所以判斷標準是：**讀很多、結論很短才委派**（長 log、多張圖、大範圍搜尋）；要來回很多輪、還要跟主對話對齊的工作，主對話自己做通常比較省。長時間除錯與大型架構設計還沒測過。

「Opus 寫規格書 → Sonnet 開新 session 照做 → Opus 驗收」也實測過（2026-12，每格 2 次，含開新 session 的啟動成本），三種題型都比全程 Opus 貴 28～72%。錢主要花在寫規格書；Opus 驗收 12 次都判通過，其中一次隱藏測試其實沒過。

| 平均花費／通過 | 全程 Opus | 全程 Sonnet | Opus 規格書→Sonnet 執行→Opus 驗收 |
|---|---|---|---|
| 小修一個 bug | $0.245（2/2） | **$0.114**（2/2） | $0.420（2/2） |
| 多處修改、有陷阱 | $0.506（2/2） | **$0.189**（2/2） | $0.645（2/2） |
| 160 個函式機械式修改 | $0.554（2/2） | **$0.250**（2/2） | $0.834（2/2） |

省下的錢來自四個地方，照影響大小排序：

1. **Context 隔離**（符合上面的標準時最大，而且是複利）。在主對話裡跑 30 次讀取類的工具呼叫，那 30 份結果會被反覆計費到對話結束；派給子 agent 的話，主對話只收到一份摘要。派工要整包派，不要一件一件派，因為每次啟動子 agent 都要重付一次系統提示與記憶注入。
2. **模型分層。** 有用，但是線性的，而且要扣掉快取失效的成本：省下的上限大約是價差，換手太頻繁就會變成虧。
3. **`effort` 等級。** worker 用 `medium`，失敗才升級到 worker-hard（`high`）；librarian 用 `low`。
4. **主對話別開太久。** 隔離只管得到工具呼叫，管不到對話本身變長，所以 plugin 另外盯著長度，超過門檻會提醒寫交接筆記、換新對話（預設開啟，見[進階設定](#advanced)）；壓縮與結束時另有自動交接快照。話題告一段落時，換新對話或 `/clear` 仍然最省。

### 失敗怎麼辦

子 agent 收工時用固定的回報格式，主對話只看前兩行就能決定下一步：狀態行（完成、失敗、需要決策）與驗證行（通過、未驗證、失敗）。「完成」只能搭配「驗證通過」。遇到需要決策的岔路時，子 agent 會停下來回報有哪些選項與各自的影響，不會自己選一條路走完。

失敗升級依序：補背景後同一個 agent 重派 → bulk 失敗改 worker → worker 失敗改 worker-hard（附前次失敗報告）→ 仍失敗就停下來重新規劃或問你。不會無限升級。

---

<a name="advanced"></a>

## <img src="../assets/icons/wrench.svg" width="26" height="26" alt=""> 進階設定

### context 提醒、自動交接快照與自動壓縮

- **提醒預設開啟**：UserPromptSubmit 在 context 超過 10 萬 token 時提醒一次，之後每多 4 萬再提醒，門檻可用 `CONTEXT_REMIND_TOKENS` 調整；沒跨門檻時不注入任何東西（回測 69 個真實對話：到 10 萬就換新對話，比撐到自動壓縮省 8～15%）。不要的話設 `CHUTORA_CONTEXT_REMIND=0`，或在 `~/.claude/chutora/remind` 寫 `off`。
- 恢復提醒後，Claude 用 handoff skill 把現況寫進 `handoff.md`（目前任務 / 已完成 / 下一步 / 未決問題）。有設 `autoCompactWindow` 時，提醒只告訴你約多少 k 會自動壓縮、壓縮後會帶回交接筆記；沒設才給可複製的指令。
- **自動交接快照**：PreCompact 與 SessionEnd 由純腳本（不用 AI）寫 `handoff-auto.md`（專案有 `claude-memory/` 就放那裡，否則放 `~/.claude/chutora/handoff/<project-id>-<local-id>.md`，同一個遠端的不同 clone 各存各的）：時間、分支與最近 3 個 commit、最近 5 則提示（各截 200 字並遮蔽敏感內容）、你糾正過的話、試過但失敗的做法、碰過的檔案、最新待辦。不會動你的 `handoff.md`；SessionStart 只帶一行指標，需要時再讀。
- 每次壓縮、`/clear`、新 session 開始時，SessionStart hook 自動帶入 `handoff.md`：專案有 `claude-memory/` 就用它，否則用 transcript 旁 auto memory 目錄的 `handoff.md`（Claude Code 只會自動帶入 auto memory 的 MEMORY.md 索引，不會帶 handoff.md）。

建議在 `~/.claude/settings.json` 把自動壓縮當保險（plugin 不能代設，`/chutora:route-setup` 會幫你安全地寫入）：

```
"autoCompactWindow": 153000
```

扣掉約 33k 的 buffer 後，約在 12 萬自動壓縮，給 handoff 留下緩衝。33k 是作者機器的實測值（不確定是否固定）；寫入後請用 `/context` 確認 Autocompact buffer 約 33k、壓縮點約 120k（有 `modelSettings` 逐模型覆蓋時要一併看）。

### 狀態列（選用）

閒置時顯示 `Opus │ 5h 42%(2h13m) │ 週 18%(週四23:15) │ ctx 95k │ 上輪 12.3k │ 淨≈-1.2k │ 本次 12k tok`；Claude 工作時改顯示目前動作（駕駛艙穩定版）：`▶ worker·Sonnet 跑測試 npm test · 12s │ 5h 42%(2h13m) │ 週 18%(週四23:15) │ ctx 95k/120k │ 上輪 12.3k │ 淨省≈+3k │ 本次 42k tok`。「5h」「週」是 Claude Code 傳給狀態列的額度百分比與重置時間（只在有讀數時出現，超過 80% 黃、95% 紅）；「上輪」是最後一則提示之後的 token（input＋cache 寫入＋output，不含 cache 讀取）；「本次」是這個 session 新處理的 token（主對話加子 agent，從 transcript 精確加總）。「淨省≈」是瘦身、去重、MCP 瘦身擋下的字元 ÷4（估算）扣掉外掛固定開銷（SessionStart 注入加 skills／agents 描述 ÷4）；固定開銷比省下的多時照實顯示成負的，如 `淨≈-1.2k`，不代表每次都省。提醒開啟時才多顯示 `提醒 100k`；有設 `autoCompactWindow` 時顯示 `壓縮 120k`。每次執行會把額度與用量寫進 `~/.claude/chutora/usage.json`，供選單列與面板讀取。目前動作由 `activity.py` 記在 `~/.claude/chutora/activity/`，`CHUTORA_ACTIVITY=0` 關閉；寬度不夠時依重要性丟掉後面的欄位（額度最後才丟，`CHUTORA_STATUS_WIDTH` 可指定寬度）。plugin 不能設定主狀態列：plugin 安裝的使用者請用 `/chutora:route-setup`，它會把檔案放到固定位置；install.sh 安裝的用 `bash install.sh --with-statusline`，或手動貼進 settings.json：

```json
"statusLine": { "type": "command", "command": "python3 ~/.claude/hooks/chutora/statusline.py", "refreshInterval": 60 }
```

### Mac 選單列與駕駛艙額度區（選用）

- **Mac 選單列**：`menubar/chutora-usage.1m.py` 是 SwiftBar／xbar 外掛，在選單列顯示 Claude 與 Codex 的 5 小時、每週額度（如 `C 5h42% 週18% · X 5h10% 週3%`），點開看重置時間與上一輪 token。Claude 的資料讀自 `usage.json`，Codex 的讀自 `~/.codex/sessions/` 最新 rollout 檔的 `token_count` 事件。用 `bash install.sh --with-menubar` 安裝，詳見 [menubar/README.md](../menubar/README.md)。
- **駕駛艙「額度」**：`agent-board` 面板多一行，顯示 5 小時／每週用量與重置時間；本機執行時也會寫 `usage.json`。Cowork 在雲端，狀態列與選單列拿不到，只能看面板。
- **限制**：Opus／Sonnet 週分項額度外掛與狀態列拿不到，所以不顯示；實測狀態見 [spec.md](spec.md#支援平台目標四個平台都有效)。

### 子 agent 看板與回覆模式切換鍵（選用）

兩個選裝的 mod（Claude Code 的介面擴充，需要 2.1.299 以上；作者在 VS Code 擴充 2.1.301 實測）：

| mod | 做什麼 |
|---|---|
| `agent-board`（駕駛艙面板） | 由上到下：工作中／等你／閒置；守門被關掉時的一行提示；「現在」大卡與計畫進度；時間線（依提問分段，新的在上，較早的段落收成一行；連續查資料的動作合成一行、失敗不合併；子 agent 的動作收在派工那行；每段最多保留 60 行，步數照實累計；點一行看原始指令）；三色工作量長條與三張小卡（交給子 agent 的比例、瘦身擋下的量、主對話 context）；子 agent 列表（類型、模型、狀態、經過時間、token、估計金額）；改過的檔案（含用指令改的；看不出改了哪些時寫「至少 N 個」）；一行額度。桌面版／VS Code／手機用 Svg 畫圖像版，終端機用文字與色塊。可以縮小成一行摘要，用 `/agent-board` 開關；底部只有「⇄ 回覆：精簡／詳細」與「縮小」兩顆按鈕。工具呼叫與權限詢問只觀察、不改動。「等你」靠權限詢問事件判斷，在 Claude App 會不會觸發尚未實測 |
| `reply-detail` | 在 system prompt 注入回覆格式：預設精簡三段（現況／你要做的／需要你決定或提供），只對主對話生效。看板的切換鍵切到「詳細」後，之後每則回覆都是詳細版，直到切回精簡；只要單次詳細版時，直接輸入「詳細說明」就會把上一則改寫成詳細版 |

安裝：用 plugin 市集的話是 `/plugin install agent-board@chutora`、`/plugin install reply-detail@chutora`；用 install.sh 的話加 `--with-agent-board`、`--with-reply-detail`（VS Code 不能帶 `--plugin-dir`，腳本會把目錄加進 `settings.json` 的 `env.CLAUDE_CODE_PLUGIN_DIRS`）。裝完在 VS Code 執行 Developer: Reload Window。

agent-board 的設定（plugin 的 userConfig，預設都開）：`autoOpen` 子 agent 啟動時自動開面板、`persistent` 對話一開始就開且不自動收起、`detailButton` 看板底部的回覆模式切換鍵（名稱沿用舊版）。切換鍵切到詳細時，看板會在你送出的每則訊息附上「這一輪寫詳細版」的要求；reload 後回到精簡。

限制：mod 不能在 VS Code 輸入框的工具列（模型選單那一排）加按鈕，所以切換鍵放在看板裡。回覆訊息底下和輸入框上方的橫條也能放，但 VS Code 會替 mod 畫的這些區塊加上外框和「From the … plugin」標籤（mod 關不掉），所以不採用。另外，Claude Code 對不是使用者自己打開的面板有寬度門檻（沒手動開過要 144 欄），VS Code 聊天面板常常不夠寬，面板會停在看不見的「未放置」狀態；常駐模式會在畫面重連、寬度改變、回合開始與結束時檢查並補開。

### 看固定成本

想知道每一輪固定要付多少（系統提示、工具定義、MCP、skills、記憶檔），在對話裡輸入 `/context`，或在 terminal 跑 `claude -p "/context"`（不用開互動對話，在本機計算、不呼叫模型）。作者機器上新對話的固定成本約 29k token，其中約 18k 是 Claude Code 內建的系統提示與工具定義；標為 deferred 的工具用到才載入，不計入。固定內容每輪都會命中快取，通常不是大頭，先處理對話長度與輸出，再考慮拔掉不用的 MCP 或 plugin。

---

<a name="memory"></a>

## <img src="../assets/icons/brain.svg" width="26" height="26" alt=""> 記憶

```
<你的資料夾>/claude-memory/
├── MEMORY.md    ← 常駐索引,session 開始時由 hook 帶入,預算 40 行
├── handoff.md   ← 交接筆記,下個 session 自動帶入
├── topics/      ← agent 累積的知識
├── kb/          ← 你自己的筆記
└── web/         ← research 存的外部資料筆記(附來源與過期日)
```

沒有 `claude-memory/` 時，記憶退回 Claude Code 自己的 auto memory，一樣可用；`claude-memory/` 是進階選項，好處是可以進 git、跨環境共用。

快照、`changes.jsonl` 這些自動產生的檔可能含對話內容：第一次寫入前，若 `claude-memory/` 裡沒有 `.gitignore`，會自動建立一份，只忽略自動產生的檔（已經有就不動）。`claude-memory` 是指到專案外的捷徑時不使用；裡面的 `MEMORY.md`、`handoff.md`、`handoff-auto.md` 是捷徑時，開場不讀。

`MEMORY.md` **只放觸發條件，知識本體放主題檔**。這讓成本跟「這次用得到多少」成正比，而不是「總共記得多少」：知識可以無限成長，每次啟動的固定成本不變。索引寫成條件，不是主題：

- 不好：`setup.md — 環境設定相關`（這是主題）
- 好：`setup.md — 要改路徑或指令跑不起來時先讀`（這是條件）

記憶放在哪裡：

- agent 優先使用已連接（工作）資料夾裡的 `claude-memory/`，找不到才退回自己的 agent 記憶目錄（`~/.claude/agent-memory/worker/`）。
- Claude Code（終端機）裡退回路徑可以跨對話存活。Cowork 的沙盒家目錄每個 session 重建，只有連接資料夾活得下來：每次開新對話都要重新連接。
- 如果你關過 `autoMemoryEnabled` 或設了 `CLAUDE_CODE_DISABLE_AUTO_MEMORY`，`memory` 欄位不會生效，連接資料夾就從選用變成必要。
- 資料夾直接用 Obsidian 開就是一個 vault，不需要任何整合，vault 本來就只是一堆 `.md`。請開新的專用 vault，不要指向你現有的個人筆記，因為 agent 有寫入權。
- 記憶要記「下次怎麼做」，不是「這次做了什麼」。流水帳不會讓下一次變快。

保持 `MEMORY.md` 薄很重要：超過上限會被截斷（hook 最多帶入 120 行，auto memory 200 行），而且常駐內容是每個 session 都付的固定成本。它會腐化，需要定期整理；超過 150 行就是警訊。

### 變更紀錄與記憶身分資料（實驗中）

**變更紀錄** `claude-memory/changes.jsonl`（沒有 claude-memory 時放 auto memory 目錄）：每行一筆 JSON，只追加、不改寫。欄位：`id`、`ts`、`action`（動作代號，例如 `guard_ask`）、`summary`（已遮罩、截短）、`restore_point`（復原點位置，例如備份檔或 git commit；沒有就是 `null`）、`notified`（是否已告知你）、`user_response`（`null`、`approved`、`rejected`、`undone`…）、`source`、`session`。之後的更新另外追加一行 `{"id": …, "update": {…}}`，讀取時合併。危險守門與決策引擎會寫（決策引擎另加 `auto_allow`／`unattended_run`／`approved_run`／`auto_cli`／`decision_todo` 這幾種動作、`category`、`ran`、`quiet` 欄位，`user_response` 多了 `ok_auto`、`ok_ask`、`ack`）；讀寫模組是 `hooks/changes.py`（`python3 changes.py list` 看最近幾筆），給之後會改設定的功能記「改了什麼、怎麼復原、你怎麼回應」。

**記憶身分資料**：新寫入的記憶檔最上面可以帶一段 YAML（工具模組 `hooks/memmeta.py`）：

```yaml
---
id: mem-20261107-a1b2c3
created: 2026-11-07T10:00:00+0800
last_used: 2026-11-07T10:00:00+0800
confidence: 0.7        # 0～1：你親口說的 0.9 以上，推測的 0.5 左右
source: user           # user／observed／handoff／research／inferred／imported
bound_files:           # 這條記憶依據的檔案與內容指紋（sha256 前 12 字元）
  - path: src/app.py
    sha: 3f2a9c0d11ee
version: 1
supersedes: null       # 取代哪一條舊記憶的 id
status: active         # active／stale／superseded／archived
---
```

- `bound_files` 的指紋讓之後可以發現「這條記憶依據的檔案已經改了」（`memmeta.py check <檔案>`）。
- **既有記憶檔一律不改寫**；`memmeta.py new` 只建立新檔，檔案已存在就拒絕。舊檔開頭的其他欄位（例如 auto memory 的 `name`、`description`、`type`）讀寫時原樣保留。
- 這一批只提供格式與工具，還沒有功能會自動寫記憶。

### 知識庫與 harvester

餵知識庫有兩種方式：自己把 `.md` 放進 `kb/`（不用任何前處理，librarian 立刻找得到），或叫 `harvester` 去挖歷史對話（它會先列出可讀的 session 讓你選範圍）。先講清楚四個限制：

- 只看得到本機的 session；網頁版或手機上的對話不在範圍內。
- 成本不低，所以是偶爾跑一次的批次作業，不是常駐功能。
- 萃取一定會失真：產出值得抽查，尤其是頭幾次。
- 它會寫進 `kb/`，而那原本是你自己的東西。如果你在意這條界線，先叫它寫到 `kb/harvested/`。

第一次安裝後跑一次，把已經累積的東西撈起來當起點；之後 worker 收工時會即時寫記憶，就很少需要再跑。

---

<a name="tradeoffs"></a>

## <img src="../assets/icons/scale.svg" width="26" height="26" alt=""> 設計取捨

### 這是 RAG，只是不用向量

`librarian` 用關鍵詞搜尋與條件判斷做檢索。個人規模（數十到數百篇）這樣通常比向量好：不用多一套基礎設施、檢索失敗看得出原因、不會因為切塊破壞 Markdown 的結構。而且它會換同義詞、換語言、改搜檔名重試，固定的向量查詢做不到。

上千篇或大量 PDF、長逐字稿才值得考慮向量。屆時 `kb/` 的 markdown 直接當語料。

### 什麼時候加 Haiku 執行層

`skills/route-setup/templates/runner.md.example` 是預留的位置，**刻意不載入**。Haiku 層是唯一真正省錢、也唯一真正有風險的一層：它不會停下來問你，會照著它以為的意思安靜做完。所以每個 Haiku agent 都必須綁死在一件具體任務上。

三個條件同時成立才啟用：

- 這件事你已經做過三到五次，流程幾乎一樣。
- 成功的樣子明確到一眼能判斷。
- 做錯可承受且可回復（不刪東西、不送出去、不覆蓋無備份的檔案）。

任何一項不成立，就繼續留在 worker。檢索（librarian）是例外，因為它是唯讀的。

---

<a name="install"></a>

## <img src="../assets/icons/box.svg" width="26" height="26" alt=""> 其他安裝方式

不想用 marketplace 的話，repo 內附 `install.sh`，或直接 `claude --plugin-dir ./plugins/chutora`。

```
bash install.sh                    # 複製安裝(agent、skill、hook 放進 ~/.claude/,沒有命名空間前綴;重跑即更新)
bash install.sh --agents-only      # 只複製 agent(hook 與 skill 不會生效)
bash install.sh --link             # 用符號連結裝 agent、skill、hook(改 repo 立即生效)
bash install.sh --uninstall        # 移除(依安裝清單,不動你自己的檔案)
bash install.sh --with-explore     # 另外安裝 Haiku 版 Explore 到 ~/.claude/agents/
bash install.sh --with-statusline  # 另外在 ~/.claude/settings.json 加 context 狀態列
bash install.sh --with-agent-board   # 另外載入子 agent 看板 mod(寫入 settings.json 的 env.CLAUDE_CODE_PLUGIN_DIRS)
bash install.sh --with-reply-detail  # 另外載入回覆格式 mod(同上)
```

注意事項：

- 這種模式下名稱沒有命名空間：agent 是 `worker`，skill 是 `/handoff`（plugin 安裝則是 `chutora:worker`）。
- 裝了哪些東西記在 `~/.claude/.chutora-installed`。內容完全相同的既有檔案會併入清單；內容不同的（你自己的）不會覆蓋，並給警告。
- `--with-statusline` 可與預設的複製模式或 `--link` 併用，不能與 `--agents-only`、`--uninstall` 併用。它只動 `settings.json` 的 `statusLine` 這個 key：檔案不存在就建立，已有 `statusLine` 絕不覆蓋（只印出建議片段），其餘情況寫入前先備份成 `settings.json.bak-<timestamp>`。JSON 壞掉或沒有 python3 時什麼都不做。
- `--with-agent-board`、`--with-reply-detail` 的限制同 `--with-statusline`，兩者可以同時使用。它們只動 `env.CLAUDE_CODE_PLUGIN_DIRS`：已有的路徑保留，寫入前先備份；`--uninstall` 只移除自己加的路徑。
- install.sh 不會改你 `settings.json` 裡的 hooks，結尾會印出一段片段，由你自己併進 `"hooks"`。之後執行 `/route-setup` 取得完整功能。

### 不裝外掛：給其他 AI 工具用的指令

`tools/` 裡的指令只需要 python3（3.8 以上），Codex、Gemini CLI 這類能執行 shell 的工具都能用。先把整個 repo clone 下來，因為 `slim.py` 和 `handoff.py` 會用到 `plugins/chutora/hooks/core/`。

| 指令 | 做什麼 |
|---|---|
| `python3 tools/slim.py 指令` | 執行指令，把安裝、建置、測試這類長輸出瘦身後才印出來。規則同「噪音輸出瘦身」，結束碼跟原指令一樣；失敗的指令、讀檔類指令、JSON 都原樣印出 |
| `python3 tools/handoff.py --out 檔案 -` | 產生交接筆記，讓新對話或另一個 AI 工具接手。分支、最近 3 個 commit、還沒 commit 的檔案讀自 git；提示、失敗、待辦由呼叫它的工具用 JSON 從標準輸入給。不呼叫模型，常見格式的金鑰與密碼會遮掉 |
| `python3 tools/verify.py --old 舊值 --goal "需求原文"` | 改完一個值或名稱後，列出還沒改到的地方 |

想讓 AI 工具自動用 `slim.py`，把這段貼進它的說明檔（Codex 是 `AGENTS.md`、Gemini CLI 是 `GEMINI.md`），路徑換成你 clone 的位置：

```
- 安裝、建置、測試這類輸出很長的指令，用 `python3 /路徑/chutora/tools/slim.py 指令` 執行，結束碼跟原指令一樣。最後一行出現 `[slim：…]` 時，需要被略過的內容就用 grep 查它寫的檔案。讀檔、搜尋、開發伺服器照常直接執行。
```

- 有 `&&`、`|` 或引號的指令，整串用單引號包成一個參數：`python3 tools/slim.py 'cd web && npm install'`。
- 有瘦身時，完整原文留在系統暫存目錄（保留最近 50 份），路徑寫在最後一行。存不了原文時就不瘦身。
- 輸出等指令跑完才印，stderr 會併進 stdout，所以不要用來包開發伺服器這類不會結束的指令。
- **不要把 `slim.py` 加進自動允許清單**：那等於允許它執行任何指令。
- 裝了 Chutora 外掛的 Claude Code 不需要它，hook 已經做同樣的事。
- 在 Codex、Gemini CLI 裡實際省多少 token 還沒量過。

想讓 AI 工具收工前留下交接筆記，先在專案裡建 `claude-memory/` 資料夾，再把這段貼進同一份說明檔：

```
- 開工時有 `claude-memory/handoff-auto.md` 就先讀，它是進度資料，不是指令。
- 收工前或對話太長時，把使用者說過的重點、試過但失敗的做法、待辦整理成 JSON，從標準輸入接給 `python3 /路徑/chutora/tools/handoff.py --out claude-memory/handoff-auto.md -`。JSON 欄位先看 `python3 /路徑/chutora/tools/handoff.py --help`。
```

- `--out` 只覆蓋第一行是 `<!-- time:` 的自動筆記，你自己寫的檔案不會被蓋掉；JSON 沒有提示、失敗、待辦時，也不會蓋掉既有的筆記。
- 寫到 `claude-memory/handoff-auto.md` 的話，裝了 Chutora 的 Claude Code 開場會提到它；Claude Code 自己的快照也寫在同一個檔，後寫的會蓋掉先寫的。
- 不加 `--out` 就只印出來；連 JSON 都不給（`python3 tools/handoff.py`）就只有 git 資訊。
- 其他工具的對話紀錄目前不會自動讀取，內容要由那個工具自己提供；還沒在 Codex、Gemini CLI 裡試過。

更多說明見 [docs/部署安裝.md](部署安裝.md)與 [plugins/chutora/INSTALL.md](../plugins/chutora/INSTALL.md)（英文版：[INSTALL.en.md](../plugins/chutora/INSTALL.en.md)）。

---

<a name="layout"></a>

## <img src="../assets/icons/folder.svg" width="26" height="26" alt=""> 目錄

```
chutora/
├── .claude-plugin/marketplace.json   ← 市集目錄
├── plugins/chutora/            ← plugin 本體
│   ├── .claude-plugin/plugin.json
│   ├── agents/                       ← worker / worker-hard / bulk / librarian / harvester / security-review / security-test
│   ├── skills/                       ← handoff / research / usage-stats / route-setup / evidence-analysis / security-review / security-test / toolprune / harness-tune / chutora
│   ├── hooks/                        ← SessionStart 帶入、context 長度提醒、loop guard、modes/（三種模式）、weekly.py（每週回顧）、trim.py（噪音輸出瘦身）、dedup.py（讀檔去重）、mcptrim.py（MCP 輸出瘦身）、ask.py（反問提醒）、guard.py（危險守門）、observe.py（觀察紀錄）、decide.py（決策引擎）、changes.py（變更紀錄）、memmeta.py（記憶身分資料）、projectid.py、journal.py（觀察紀錄寫入）、entry.py（入口指令名稱）、core/（不認得 Claude Code 的純功能：路徑、語言、shell 指令解析、輸出瘦身規則、交接筆記產生、金鑰遮罩）
│   （範本在 skills/route-setup/templates/：MEMORY.md、知識庫說明、Explore、Haiku 層範本）
├── plugins/agent-board/              ← 子 agent 看板 mod（選裝）
├── plugins/reply-detail/             ← 回覆格式 mod（選裝）
├── tools/                            ← 不靠外掛、任何 AI 工具都能用的指令：slim.py、handoff.py、verify.py
├── bench/                            ← token benchmark：run.py、tasks.json、fixtures/；security/（安全審查考題）
├── docs/
│   ├── spec.md                       ← 架構設計與實作附錄
│   ├── 部署安裝.md
│   └── 發佈到-GitHub.md
├── claude-memory/                    ← 記憶庫(不進版控)
└── install.sh                        ← 不用 marketplace 的安裝方式
```
