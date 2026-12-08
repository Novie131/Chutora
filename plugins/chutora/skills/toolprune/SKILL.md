---
name: toolprune
description: 開場盤點:列出每個新對話開場就佔 token、又沒在用的外掛/MCP/skill,建議停用
---
# Toolprune（開場盤點與工具修剪）

**第 0 步：** 先跑 `printenv CLAUDE_CODE_ENTRYPOINT`。若以 `remote_cowork` 開頭（Cowork），只回一句「這個功能要在 CLI 或桌面版 Code 用」，並說明原因：Cowork 沒有跨 task 的使用紀錄，看不到哪些東西沒用到。然後停止，不做任何事。

每開一個新對話，skill 清單、MCP 說明、延後載入工具的名稱、agent 清單、CLAUDE.md、hook 注入的文字都會先送進 context，不管這次有沒有用到。這份 skill 找出其中「佔位又沒在用」的，建議停用；關不關由使用者決定。

## 1. 跑盤點

```sh
python3 "${CLAUDE_SKILL_DIR}/startup_audit.py" --project "$PWD"
```

- 它讀這個專案最近一份對話紀錄裡的開場注入原文，逐項估 token（ASCII ÷4＋非 ASCII ×1）；再掃 `~/.claude/projects` 全部對話（含子 agent），找 Skill／Agent／MCP 工具呼叫與 `/指令`，算近 30 天次數與最後使用日期。只讀，不改任何東西。
- 外掛只能整個停用，所以同一個外掛的 skill 與 agent 併成一列。
- Claude Code 內建的 skill／agent、桌面 App 的 `ccd_*` 這類使用者關不掉的，只列總數。
- 可加 `--days 60` 改統計期間、`--top 80` 多列幾項、`--json` 給機器讀。
- 印出「找不到含開場注入紀錄的對話」就照實轉述，不要硬掰數字。紀錄格式是 Claude Code 未公開的，欄位改了會少掉某類，不會出錯。

## 2. 解讀（回報給使用者時一定要講）

- **先講占比**：拿「可處理」合計跟「第一次呼叫實際 input」比，說清楚能動的只有這部分；系統提示與內建工具改不了。
- **再講實際省多少**：開場這段在同一對話裡從第二輪起是讀快取（約 1/10 價），真正貴的是每個新對話寫入一次。所以砍掉 N token，每個新對話大約省「寫入 N」加每輪「讀 N 的 1/10」，不是每輪省 N。對話越短、開得越多，這項越值得做。
- 標「沒在用」的只代表近 N 天紀錄裡沒有呼叫過。偶爾才用但重要的（例如安全審查），標出來讓使用者判斷，不要替他決定。
- Chutora 自己的 SessionStart 注入（分工慣例＋交接筆記）也在清單裡，照樣列；handoff 太長就建議精簡，不要因為是自己的就略過。

## 3. 建議停用方式（全部可逆）

依來源欄：

- **外掛**：`/plugin` 介面停用該外掛，或 `claude plugin disable <名稱>`；從 claude.ai 同步的在 Customize → Plugins 關閉。之後要用再開。
- **設定檔 MCP**（`~/.claude.json`、專案 `.mcp.json`）：停用該 server 而不是刪掉；專案可用 `disabledMcpjsonServers`。改前先備份，照 route-setup 那套「改前備份、不覆蓋既有值」。
- **App／連接器 MCP**（例如 computer-use、Chrome、claude.ai 連接器）：在桌面 App 或 claude.ai 的設定裡關閉該連接器；這些不在使用者的設定檔裡，不要去改檔案。
- **自己的 skill／agent**：把資料夾移出 `~/.claude/skills`、`~/.claude/agents`（或專案的 `.claude/`），不要刪。
- **檔案（CLAUDE.md）與 hook 注入**：建議精簡內容，不自動改。

## 4. 回報

列出「建議停用什麼、佔多少、多久沒用、怎麼關、怎麼復原」。**不要自動改設定**，等使用者點頭；使用者要你改時才動手，並告訴他備份在哪。

## 補充：單一工具層級

PostToolUse hook（`post-tool.py`）另把每個被呼叫過的工具記在 `${CLAUDE_PLUGIN_DATA:-~/.claude/hooks}/.tool-usage.json`（`{工具名: {count, sessions, last, ...}}`）。要細到「某 MCP server 裡哪幾個工具沒用」時再讀它；一般用第 1 步的盤點就夠。
