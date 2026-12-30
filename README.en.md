<p align="center">
  <img src="assets/banner.svg" alt="Chutora — Fly light. Go further." width="100%">
</p>

<p align="center">
  <a href="https://github.com/Novie131/chutora/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Novie131/chutora/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="version 0.16.0-beta.17" src="https://img.shields.io/badge/version-0.16.0--beta.17-FF6A26">
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-1B2D52">
  <img alt="VS Code supported" src="https://img.shields.io/badge/VS%20Code-supported-1B2D52">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2EA043"></a>
</p>

<p align="center"><a href="README.md"><b>繁體中文</b></a> · <b>English</b></p>

<p align="center">
  <a href="#demo"><img src="assets/icons/clapper.svg" width="18" height="18" alt=""> Demo</a> ·
  <a href="#features"><img src="assets/icons/compass.svg" width="18" height="18" alt=""> Features</a> ·
  <a href="#quick-start"><img src="assets/icons/rocket.svg" width="18" height="18" alt=""> How to use</a> ·
  <a href="#how-it-works"><img src="assets/icons/branch.svg" width="18" height="18" alt=""> How it works</a> ·
  <a href="#roadmap"><img src="assets/icons/flag.svg" width="18" height="18" alt=""> Roadmap</a> ·
  <a href="#docs"><img src="assets/icons/clipboard.svg" width="18" height="18" alt=""> Docs</a>
</p>

# Chutora

<sub>Pronounced <b>choo-TOR-a</b> · from <i>chute</i>, as in parachute</sub>

**Fly light. Go further: do the most effective work with the fewest tokens.** The main conversation does the work itself, on Sonnet day to day and Opus for hard problems, while Haiku handles retrieval and heavy reading and sends back only conclusions; when the conversation gets long it writes a handoff note first, then picks up from the note after a clear.

> **Agent = Model + Harness.** Chutora doesn't swap the model; it changes what surrounds it: who does the work, what gets into the context, and what gets remembered.

The Traditional Chinese docs are the primary version; this English version is a translation and may lag behind.

<a name="why"></a>

## <img src="assets/icons/chute.svg" width="26" height="26" alt=""> What Chutora does

**Goal**: do the most effective work with the fewest tokens. Every token in the main conversation earns its place, and long sessions don't get more expensive and messier as they grow.

| Common pain | Claude Code alone | With Chutora |
|---|---|---|
| <img src="assets/icons/money.svg" width="18" height="18" alt=""> Everything runs on the most expensive model | Reading logs, viewing screenshots and editing dozens of files all cost Opus prices | The main conversation does the work itself on Sonnet day to day, switching to Opus for hard problems; only heavy reading that boils down to a short conclusion goes to Haiku (measured: "Opus plans, Sonnet does" cost 19% more, see the [FAQ](docs/faq.en.md)) |
| <img src="assets/icons/scissors.svg" width="18" height="18" alt=""> One install or one log floods the context | Thousands of progress lines stay in the conversation and are re-read every turn | Trimmed before entering the context; unchanged re-reads get one line; huge MCP payloads are trimmed too, with the original saved |
| <img src="assets/icons/scroll.svg" width="18" height="18" alt=""> Conversations keep growing | Later turns cost more and get messier; clearing loses your progress | A script saves a handoff snapshot when the conversation is compacted or ends; after a compact, `/clear` or a new session the next day, it comes back automatically (no more reminders by default) |
| <img src="assets/icons/loop.svg" width="18" height="18" alt=""> The AI is stuck on the same error | Endless retries, burning tokens | Loop guard nudges a change of direction; failures escalate in a fixed order with no endless retries |
| <img src="assets/icons/question.svg" width="18" height="18" alt=""> Misunderstood, built, redone | Starts building on its own reading of the task | When the task is vague or you're unsure, it asks a few multiple-choice questions first |
| <img src="assets/icons/brain.svg" width="18" height="18" alt=""> "I think we noted this before" | You explain it all again | Memory is plain Markdown; librarian returns verbatim excerpts with sources; works with git and Obsidian |
| <img src="assets/icons/search.svg" width="18" height="18" alt=""> Can I trust this conclusion? | Facts and guesses are mixed together | evidence-analysis labels each conclusion as observation, inference or unknown, with sources |
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Security | Only reviewed when you remember to | security-review for static review; security-test only against authorized, isolated environments |
| <img src="assets/icons/chart.svg" width="18" height="18" alt=""> Getting better with use | You repeat the same instructions every time | harness-tune bakes lessons into the harness and records them in harness-lessons |
| <img src="assets/icons/eyes.svg" width="18" height="18" alt=""> Where the money goes | Invisible | usage-stats reports and the live agent-board |

**Works right after install**: two commands, no changes to your CLAUDE.md. Advanced setup asks one item at a time and backs up settings first; subagents must verify before reporting done and stop to ask you at forks.

**Where it runs: built for Claude Code first, and it works in Cowork too.**

| Layer | Includes | Claude Code (CLI / desktop / VS Code) | Cowork |
|---|---|---|---|
| Core | Tiered subagents, skills, hooks (danger guard, trimming, dedup; handoff snapshots are saved by a script in Code and written by Claude at wrap-up in Cowork) | Full | Works; settings last until the task ends, and memory lives in `claude-memory/` in a connected folder |
| Add-ons (optional) | Status line, `agent-board` Flight Deck panel, Mac menu bar, `route-setup`, `toolprune`, ledger | Available | Not offered; Cowork currently has no surface that can draw a panel, the menu hides `route-setup` and `toolprune`, and the ledger points you to the CLI; the core works without them |

---

<a name="demo"></a>

## <img src="assets/icons/clapper.svg" width="26" height="26" alt=""> Chutora in 40 seconds

<p align="center"><a href="assets/demo.mp4"><img src="assets/demo.gif" alt="Chutora illustrative animation: the Opus main conversation delegates to Sonnet and Haiku and gets back only conclusions" width="100%"></a></p>
<p align="center"><sub>Illustrative animation, not a screen recording · <a href="assets/demo.mp4">▶ Watch the full 41-second video (Chinese and English captions)</a></sub></p>

---

<a name="features"></a>

## <img src="assets/icons/compass.svg" width="26" height="26" alt=""> Main features

The first four groups all do one thing: **the main conversation only receives the tokens it actually needs**. In the "Trigger" column, **auto** means it works once installed; **delegated** means you just talk normally and the main conversation decides whether to hand the work to it; **command** means you invoke it (`/chutora:<name>` when installed as a plugin, `/<name>` when installed with install.sh); **optional** means it needs a separate install or setting.

### 1. Tiered delegation: spend the expensive model only where it counts

| Feature | Trigger | What it does |
|---|---|---|
| `worker` (Sonnet) | delegated | Implementation once the direction is settled: writing or changing code, fixing bugs, adding tests. Must verify before reporting done |
| `worker-hard` (Opus, effort high) | delegated | Used only after worker fails, with the previous failure report attached |
| `bulk` (Haiku) | delegated | Heavy reading where only the conclusion matters: many images or frames, long logs, fetching web pages, commands with lots of output, rule-based batch edits |
| Haiku `Explore` | optional | Code and file search. The built-in Explore runs on Opus when the main conversation does; this one runs on Haiku |
| Verified reports and failure escalation | auto | Subagents report status and verification in a fixed format; failures escalate in a fixed order with no endless retries; at a fork they stop and ask you |

**How to save in each situation** (by impact; what counts is the total cost of finishing the job, and one redo costs far more than any single step saves):

| Situation | Cheapest approach | Why |
|---|---|---|
| Everyday discussion, small edits | The main conversation does it itself on Sonnet | Measured 53–63% cheaper than Opus |
| Stuck, or an architecture trade-off | Start a new conversation on Opus for that job, then go back to Sonnet in the next one; don't switch midway | A new conversation rebuilds the cache anyway, so picking a model there costs nothing extra; switching midway rewrites the whole cache, and cache reads cost the same on both, so it rarely pays back |
| A topic is finished | Write a handoff note, then `/clear` or start a new conversation | The longer the conversation, the more each turn pays to reread it |
| Long logs, many images, wide searches | Send to `bulk` / `Explore` (Haiku) and take back only the conclusion | Delegation pays off when there is a lot to read and the result is short |
| Code changes that need many rounds | The main conversation does it itself | Measured: forced delegation cost 29–62% more, "Opus plans, Sonnet does" 19% more |
| Unclear requirements | Ask first, then build | Saves the redo |

Measured 2026-11 on synthetic tasks, 2 runs per setup; long debugging sessions and large architecture work have not been tested. See the [FAQ](docs/faq.en.md).

### 2. Keep it out: trimming and dedup

| Feature | Trigger | What it does |
|---|---|---|
| <img src="assets/icons/scissors.svg" width="18" height="18" alt=""> Noisy-output trimming | auto | Long, noisy command output such as installs, builds and test runs is trimmed before it reaches the context: color codes stripped, progress bars and repeated lines collapsed, the start, the end, errors and summaries kept. File-reading commands, `git diff` and failed commands are left alone. Turn off with `/chutora trim off` or `CHUTORA_TRIM=0` |
| <img src="assets/icons/copies.svg" width="18" height="18" alt=""> Read dedup | auto | When the same conversation re-reads the same unchanged range, it gets one line ("same as read #N") instead of the whole file again. The main conversation and each subagent are counted separately; after a compact, `/clear` or `/rewind` the earlier content is gone, so files are read normally again. Steps aside when Claude Code's own equivalent already fired. Turn off with `/chutora dedup off` or `CHUTORA_DEDUP=0` |
| <img src="assets/icons/plug.svg" width="18" height="18" alt=""> MCP output trimming | auto | When MCP tools such as Slack or databases return a huge JSON payload, long lists keep the first few dozen items with a count of the rest, repeated items are merged and empty fields dropped. Plain text and Markdown (such as usage guides or document content) are left alone. `/chutora mcp-trim exclude <server>` keeps one server untouched; turn off with `/chutora mcp-trim off` or `CHUTORA_MCP_TRIM=0` |

Whatever is trimmed or deduped is always saved in full under `~/.claude/chutora/raw/` (the latest 50), and Claude reads it back with Read when needed. Thresholds depend on the mode: economy trims most, quality least.

### 3. Long-conversation management: stays under control as it grows

| Feature | Trigger | What it does |
|---|---|---|
| Context-length reminder | on by default | Reminds once past 100k tokens and every additional 40k (adjust with `CONTEXT_REMIND_TOKENS`); adds no tokens otherwise (a backtest on 69 real conversations: starting a new conversation at 100k cost 8–15% less than waiting for auto-compact). To turn it off, set `CHUTORA_CONTEXT_REMIND=0` or write `off` into `~/.claude/chutora/remind` |
| Automatic handoff snapshot | auto | PreCompact (before a compact) and SessionEnd (when it ends) have a plain script write `handoff-auto.md`: time, branch and last 3 commits, last 5 prompts, your corrections, approaches that failed, files touched, latest to-dos; your own `handoff.md` is untouched and a new session only gets a one-line pointer |
| `handoff` | command | Writes the current task, what's done, next steps and open questions to `handoff.md`, so you can safely `/clear`. Saying "hand off" also triggers it |
| Handoff auto-restore | auto | After a new session, `/clear` or auto-compact, brings back the delegation conventions, memory index and `handoff.md` |
| Usage status line | optional | Shows `Opus │ 5h 42%(2h13m) │ wk 18%(Thu 23:15) │ ctx 95k │ last 12.3k │ net≈-1.2k │ session 12k tok`: 5-hour and weekly limits (with reset times), context, last-turn tokens, net saved, session total. "net≈" is the estimated amount saved minus the plugin's fixed overhead, shown as it is, and can be negative |
| Auto-compact threshold | optional | Set `autoCompactWindow` in `settings.json` as a safety net; `route-setup` can write it safely for you |

### 4. Clarify first: ask before building

Misunderstanding the task and redoing it is the biggest token waste of all. A lightweight take on the clarify step in [github/spec-kit](https://github.com/github/spec-kit):

| Feature | Trigger | What it does |
|---|---|---|
| <img src="assets/icons/question.svg" width="18" height="18" alt=""> Clarify | auto / command | When you say "ask me first", run `/chutora ask`, or say you're not sure ("not sure", "what do you think"), or when a big task is vague (several files, unclear scope, several approaches), the main conversation first asks 3 to 5 multiple-choice questions (economy 3, balanced 4, quality 5), the recommended option first, with "use the defaults, stop asking" always available. It only asks about scope, what counts as done, constraints, edge cases and trade-offs. Small or already-clear tasks are not questioned; subagents never ask |
| Task brief | auto | The answers go into `claude-memory/briefs/<date>-<slug>.md` (or the auto memory folder) and are attached when delegating to worker; "what counts as done" becomes the acceptance criteria |

`/chutora ask off` or `CHUTORA_ASK=0` turns off the automatic reminder when you say you're unsure; asking on big vague tasks is part of the delegation conventions and always applies.

### 5. Measurement and waste protection

| Feature | Trigger | What it does |
|---|---|---|
| Loop guard | auto | Reminds you to change direction when the same error keeps repeating (reminds, never blocks); when the main conversation runs on Sonnet it also suggests typing `/model opus` right in that conversation (nothing to re-explain; a mid-conversation switch measured about $0.14 on average), and only past 150k of context "write a handoff → new conversation → `/model opus`"; also records per-tool usage counts |
| Delegate nudge | auto | When the main conversation runs on Opus with 60k+ context and makes its 3rd own edit or write command in one prompt (with no subagent called yet), it reminds once: hand settled implementation to the worker, finish small edits itself; reminds, never blocks; turn off with `/chutora delegate off`; part of the effect experiments |
| Effect experiments | auto | Each token-saving mechanism (output trimming, MCP trimming, read dedup, context reminder, clarify reminder, loop guard, delegate nudge) runs normally half the time and acts as a control the other half, at random, in your own daily use; `/chutora ab report` compares cost, re-fetch rate and corrections between the two and says "cheaper / more expensive / no difference / still collecting". The danger guard, the decision engine and your explicit "ask me first" are never part of it. No experiments while the observation log is off; turn off with `/chutora ab off`, or leave out single mechanisms with `CHUTORA_AB_SKIP=trim,dedup` |
| `toolprune` | command | Startup audit: how many tokens each plugin, MCP server, skill, CLAUDE.md and hook injection adds to every new conversation, and when each was last used; lists the unused ones that could be turned off. Suggests only, never changes settings; one step to undo |
| Weekly recap | auto | The first conversation each week shows one estimated line: the model-price difference delegation saved, plus the tokens trimming and dedup kept out of the context; turn off with `CHUTORA_WEEKLY=0` |
| `usage-stats` | command | Measures main-conversation context length, per-agent delegation counts, token usage and estimated cost; `--html` outputs a report with daily charts |

### 6. Memory and knowledge base: accumulates across conversations

| Feature | Trigger | What it does |
|---|---|---|
| `claude-memory/` | optional | Plain Markdown: `MEMORY.md` index, `topics/` knowledge agents accumulate, `kb/` your notes, `web/` external sources, `briefs/` clarify task briefs. Works with git and opens in Obsidian |
| `librarian` (Haiku) | delegated | Searches memory and the knowledge base when you ask "did we note this before?". Read-only; returns verbatim excerpts with sources |
| `research` | delegated / command | Looks up official docs, API usage, version differences and other facts that may have changed; answers cite sources and official material is saved to `web/` |
| `harvester` (Sonnet) | only when you explicitly ask | Mines past conversation transcripts into knowledge-base notes. Costly; run occasionally |
| micro-skills | built-in template | A convention in the `MEMORY.md` template and delegation guide: record a project's fixed commands and facts as short, condition-triggered memories, read only when needed |
| Change log (experimental) | auto | `claude-memory/changes.jsonl` records what was done, where the restore point is, whether you were told and how you responded; written by the danger guard and the decision engine; decisions themselves go in `~/.claude/chutora/projects/<project id>/<local repo id>/decisions.jsonl` in your home folder |
| Memory identity (experimental) | on new writes | New memory files start with an id, created and last-used times, confidence, source, the files they rely on with fingerprints, version, what they supersede and a status; existing memory files are never rewritten. Format in the [advanced guide](docs/advanced.en.md#memory) |

### 7. Analysis quality and security

| Feature | Trigger | What it does |
|---|---|---|
| `evidence-analysis` | delegated / command | For investigations, root-causing and reviewing conclusions. Labels every conclusion as observation, inference or unknown with sources, goes from overview to detail, and leaves a traceable finding ledger |
| `security-review` (Sonnet) | delegated | Static review: lists the guarantees the project makes and tries to break each one, then checks OWASP categories for unsafe patterns and leaked keys or tokens. Read-only; reports with evidence, severity and fixes. Only for your own or authorized code |
| `security-test` (Sonnet) | delegated | Dynamic testing against your own authorized, isolated dev/test environment to verify vulnerabilities. Always confirms scope first; never touches production or sends data out |
| Danger guard (experimental) | auto | Checks an always-ask list before a tool runs: force push, pushing to main, deleting files outside the project, touching `.env` or key files, `DROP TABLE`, `terraform destroy`, `kubectl delete`, changing Claude Code or Chutora settings, `git reset --hard` and `git clean -f` ask you first; `rm -rf ~`, `rm -rf /` and the like are blocked. In bypass-permissions mode (`--dangerously-skip-permissions`) a confirmation prompt may be skipped, so the ones a backup can't undo (force push, deleting outside the project or in your home folder, `DROP TABLE`, `terraform destroy`, `kubectl delete`) are blocked instead. `/chutora:route-setup` has already asked you item by item, so running its own settings script isn't asked about a second time. `git push origin feat/x` and `rm -rf node_modules` pass. Edit the list in `~/.claude/chutora/always-ask`; turn off with `/chutora guard off` or `CHUTORA_GUARD=0` |
| Decision engine (experimental) | auto | When you have said "this kind may be automatic" and it is recoverable (inside the project, restore point saved), it saves a restore point, does it, and adds one line at the end of the reply plus a "to confirm" count in the status line until you answer `/chutora ok <id> auto|ask` or `/chutora undo <id>`; confidence is computed locally (similar records + smoothing + calibration), no model calls. The always-ask list, your rules and the bypass-mode denies are never relaxed, and pushes are never automatic; turn off with `/chutora decide off` or `CHUTORA_DECIDE=0` |

### 8. Self-improvement: gets smoother with use

| Feature | Trigger | What it does |
|---|---|---|
| `harness-tune` | command | For a kind of task that keeps going badly: reads past lessons, proposes one to three small adjustments, and after you confirm changes one thing at a time, with a backup and rollback |
| `harness-lessons.md` | auto (written by harness-tune) | Records each adjustment's result (worked, didn't, rolled back) so the next tune starts from the last conclusion |
| Observation log (experimental) | auto | The groundwork for learning: tool successes and failures, repeating errors, subagent results, your corrections ("that's wrong", "not what I asked") and choices, plus which output keeps getting trimmed and which files keep being re-read, go to `~/.claude/chutora/projects/<project id>/observations.jsonl`. It prints nothing, so it costs no tokens; only short summaries are kept, never tool output, keys are masked, and it rotates past 5 MB. `/chutora observe privacy strict` keeps only the length of your corrections and choices. Turn off with `/chutora observe off` or `CHUTORA_OBSERVE=0` |

### 9. Entry point, interface and setup

| Feature | Trigger | What it does |
|---|---|---|
| `/chutora` | command | Single entry point: status overview (version, mode, context, loop guard, each switch and how much it has saved) plus a menu; reply with a number to run it |
| `/chutora doctor` | command | Read-only install check: python3, hooks, status line, memory store, auto-compact, Haiku Explore, old-version leftovers, your danger-guard rules and the observation log, with a fix for each problem |
| `/chutora changes` / `ok` / `undo` | command | Decision engine (experimental): list automatic actions waiting for you; `ok <id|all> auto` (may be automatic) / `ask` (ask me next time); `undo <id>` restores from the restore point |
| Three modes | command | `/chutora mode economy` / `balanced` / `quality`: changes the delegation conventions injected at session start, the trimming thresholds and how many clarify questions are asked; does not change any agent's model |
| Chinese and English | auto | Reminders, the status line and `/chutora` follow the system language; pin it with `/chutora lang zh` / `en` / `auto` |
| Flight Deck status line | auto (once the status line is set up) | While Claude works, the status line shows the current action: `▶ worker·Sonnet Run tests npm test · 12s │ 5h 42%(2h13m) │ wk 18%(Thu 23:15) │ ctx 95k/120k │ last 12.3k │ net saved≈+3k │ session 42k tok`; when idle it keeps the compact layout above. Uses only the official status line and standard hooks; `CHUTORA_ACTIVITY=0` turns it off |
| Flight Deck panel (`agent-board`) | optional | A persistent panel above the prompt or beside the chat: working / waiting for you / idle, a "Now" card with plan progress, a timeline grouped by your prompts (subagent actions folded under the dispatch line; open a line for the raw command), a three-colour workload bar (share handed to subagents, tokens kept out by trimming, main context), the subagent list, files changed, and one line of limits; an extra line appears only when the guard is off. Graphic on desktop, VS Code and mobile; text in the terminal. Toggle with `/agent-board` |
| `reply-detail` | optional | Replies default to three short parts (status / what you need to do / what needs your decision or input); switch with the board's reply-mode switch ("⇄ 回覆：精簡／詳細"), or type 「詳細說明」 for a one-off detailed rewrite |
| `route-setup` | command | One-time full setup: memory folder, Haiku Explore, auto-compact threshold, status line. Asks one item at a time and backs up settings before changing them |

**Command names per platform**: the entry point is `/chutora` everywhere; only a CLI plugin install puts the plugin name in front. Other skills follow the table below.

| Platform / install | Entry point | Other skills (example) |
|---|---|---|
| CLI (plugin install) | `/chutora:chutora` | `/chutora:handoff` |
| CLI (install.sh copy) | `/chutora` | `/handoff` |
| Cowork | `/chutora` | just say "hand off" (the `/` list is built by the platform) |

### 10. Usage meter: limits and net saved at a glance

| Feature | Trigger | What it does |
|---|---|---|
| Status-line limits and net saved | optional (once the status line is set up) | See "Usage status line" above; limits come from the data Claude Code passes to the status line and are shown only when it has a reading |
| Mac menu bar | optional | A SwiftBar / xbar plugin showing Claude's and Codex's 5-hour and weekly limits in the menu bar; open it for reset times and last-turn tokens. Install with `bash install.sh --with-menubar`; details in [menubar/README.md](menubar/README.md) (Chinese) |
| Flight Deck "limits" area | optional (`agent-board`) | The panel shows 5-hour / weekly usage and reset times on one line; shown in Claude Code only (Cowork currently cannot draw the panel) |

Limits: the per-model Opus / Sonnet weekly split is not available to plugins, so it is not shown; the fixed overhead (SessionStart injection plus skills / agents descriptions) is counted into "net", so net saved≈ can be negative.

---

<a name="quick-start"></a>

## <img src="assets/icons/rocket.svg" width="26" height="26" alt=""> Three-minute start

**1. Install**: inside Claude Code, run

```
/plugin install chutora --marketplace Novie131/chutora
/reload-plugins
/model sonnet
```

(Claude Code 2.1.275 and earlier: first `/plugin marketplace add Novie131/chutora`, then `/plugin install chutora@chutora`. To install without the marketplace, see [Other ways to install](docs/advanced.en.md#install). For everyday work Sonnet is recommended for the main conversation, with `/model opus` for hard problems; see the [FAQ](docs/faq.en.md) for the measurements. The plugin never changes it for you.)

> **Version requirement**: two decision-engine features, the suggestion added next to a multiple-choice question based on your past choices and the "nobody is watching" detection, were verified on Claude Code **2.1.319**. Older versions may not support them; nothing breaks, you just get no suggestion, or unattended runs are not detected. Everything else works as before. Updating to 2.1.319 or later is recommended.

**2. Type `/chutora`**

It's the only command you need to remember. It shows the current status — version, mode, context usage, whether you're stuck on a repeating error — and lists what you can do; just reply with a number. Handoff, usage report, install check, mode and language switching, and full setup are all in there.

If nothing seems to happen after installing, run `/chutora doctor` first; it checks each piece and tells you how to fix it.

**3. Talk normally**

The main conversation decides whether to delegate: "do what we just discussed" goes to worker, "why did this log fail" goes to bulk, "did I note X before" goes to librarian. When the task is unclear it asks you a few multiple-choice questions first; you can also say "ask me first" or type `/chutora ask`. A handoff snapshot is saved automatically when the conversation is compacted or ends, and after a `/clear` or a new conversation the next day your progress comes back automatically.

**4. When you get stuck**

- When the same error keeps repeating, loop guard nudges Claude to change direction; if the main conversation runs on Sonnet it also suggests typing `/model opus` (past 150k of context: write a handoff, start a new conversation, then switch). You can also just say "try a different approach" or "stop and summarize what we've tried".
- To go back to an earlier state: Claude Code's built-in `/rewind` (or Esc twice) restores files the main conversation edited directly; files changed by subagents or Bash commands are outside its reach, so use git for those.
- To start over with a clean conversation: say "hand off" to write `handoff.md`, then `/clear`.

**For the full feature set**: run `/chutora:route-setup`. It walks you through the status line, the auto-compact threshold, the Haiku-based Explore and a `claude-memory/` store one item at a time, explains the impact and how to undo each, and backs up settings before changing them. The reminder features need `python3`; without it they quietly turn themselves off.

---

<a name="how-it-works"></a>

## <img src="assets/icons/branch.svg" width="26" height="26" alt=""> How it works

```mermaid
flowchart LR
  U([You]) --> O{{"Main conversation · Sonnet / Opus<br/>understands, decides, delegates"}}
  O --> W["worker · Sonnet<br/>implements, verifies before reporting"]
  W -. escalate on failure .-> WH["worker-hard · Opus"]
  O --> B["bulk · Haiku<br/>heavy reading, returns conclusions"]
  O --> L["librarian · Haiku<br/>searches memory, read-only"]
  O --> HV["harvester · Sonnet<br/>mines past sessions, manual"]
  O --> SR["security-review · Sonnet<br/>static review, read-only"]
  O --> ST["security-test · Sonnet<br/>authorized dynamic testing"]
  L --- M[("claude-memory<br/>MEMORY.md · handoff.md · kb/ · web/")]
  HK[["hooks<br/>conventions & memory · auto handoff snapshot · loop guard"]] -.-> O
  classDef lead fill:#FF6A26,stroke:#C2410C,color:#fff
  classDef mem fill:#1B2D52,stroke:#0E1A31,color:#fff
  class O lead
  class M,HK mem
```

| Component | Model | What it does |
|---|---|---|
| worker | Sonnet, effort medium | Work whose direction is already decided: writing code, fixing bugs, adding tests. It must verify before reporting done |
| worker-hard | Opus, effort high | Only used after worker fails; the delegation must include the previous failure report |
| bulk | Haiku | Reads large amounts of material and returns only conclusions: many images, long logs, web pages, commands with huge output, and mechanical batch edits |
| librarian | Haiku, effort low | Searches the knowledge base and memory. It has only `Read`, `Glob`, and `Grep`, so it cannot modify anything; it returns verbatim excerpts with their sources, plus which terms it searched and what it did not find |
| harvester | Sonnet | Mines past conversation transcripts into knowledge-base notes. Only runs when you explicitly ask; it is costly |
| security-review | Sonnet, effort medium | Static security review of your own code (the project's own guarantees first, then OWASP categories; evidence and remediation, severity). Read-only; only for code you own or are authorized to test |
| security-test | Sonnet, effort medium | Dynamic security testing against your own, authorized, isolated dev environment to confirm whether findings are exploitable. Confirms the authorization scope first, never touches production, never exfiltrates data |
| Explore (optional) | Haiku | The built-in Explore runs on Opus when the main conversation is Opus. A plugin cannot override it (only a user- or project-level agent named `Explore` can), so route-setup or `bash install.sh --with-explore` installs a Haiku version into `~/.claude/agents/` |

- **Skills**: `handoff` writes `handoff.md`; `research` looks up external information and cites sources; `usage-stats` measures main-conversation context length and, per agent, dispatch counts, token usage, and estimated cost (read-only; add `--html` for a report with charts); `route-setup` is the one-time full setup.
- **Hooks**: SessionStart injects the delegation guide, the memory index, and the handoff note; PreCompact and SessionEnd write the automatic handoff snapshot; UserPromptSubmit suggests a new conversation once context passes 100k (on by default).
- **Analysis & security**: `evidence-analysis` (separates observation / inference / unknown and cites sources); `security-review` / `security-test` (defensive security: static review plus authorized dynamic testing). The security capabilities apply only to your own or explicitly authorized code and environments; dynamic testing runs only in an isolated environment, never touches production, and never exfiltrates data.
- **Saving tokens & self-improvement**: `toolprune` (flags long-unused tools and suggests disabling them, reversibly); `harness-tune` (adjusts the harness for a recurring task type, confirmed before changing and roll-back-able, from harness2); a PostToolUseFailure `loop guard` hook (nudges you to change course when the same error repeats, nudge-only, never interrupts, from TokenEconomizer); micro-skills (records this repo's fixed command facts into memory).

How the main conversation delegates does not depend on your CLAUDE.md: the SessionStart hook injects the delegation table at the start of every session (see `hooks/guide.md`). Design rationale and trade-offs are in [docs/spec.md](docs/spec.md) (Traditional Chinese).

---

<a name="benchmark"></a>

## <img src="assets/icons/stopwatch.svg" width="26" height="26" alt=""> Benchmark

"The fewest tokens" should be backed by numbers, so the repo ships a repeatable measurement tool, `bench/run.py`.

**What it measures**: three small fixed tasks (fix a bug, find and fix why a build fails from a long, noisy log, find a function among many files), each run N times without Chutora and with Chutora. Every run records total tokens (cache reads and writes included), the cost `claude -p` reports, the number of turns, and whether the task's acceptance command passes; the summary uses medians.

**How to run it**:

```
python3 bench/run.py --dry-run                              # preview what would run, no model calls
ANTHROPIC_API_KEY=... python3 bench/run.py --runs 3 --model opus
```

- Every run uses a fresh temp folder, a temp HOME and a temp `CLAUDE_CONFIG_DIR`, so your `~/.claude` is never read; the "with Chutora" arm loads the repo's `plugins/chutora` with `--plugin-dir`.
- It needs an API key and **costs money**. Each run is capped at $1 by default (`--max-budget-usd`).
- Results go to `bench/results/` (a Markdown table and JSON), which is not under version control.

**No numbers have been published yet.** Nothing goes here until a real run has been done and checked. Limits up front: the tasks are small and the sample is small, so results only show direction; cost is the client-side estimate from `claude -p`, not your bill.

**Security review evals**: `bench/security/` tests `security-review` with the built-in `claude plugin eval`, reporting catch rate, false-alarm rate and file modifications separately from the efficiency numbers above. Preview with `python3 bench/security/run.py --dry-run`; details in [bench/security/README.md](bench/security/README.md) (Traditional Chinese).

---

<a name="roadmap"></a>

## <img src="assets/icons/flag.svg" width="26" height="26" alt=""> Roadmap

| Status | Item | What it does |
|---|---|---|
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Done (0.12) | Easier to use | `/chutora` entry point, `/chutora doctor` install check, Chinese/English messages, three modes, weekly recap, docs split into a three-minute start and an advanced guide |
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Done (0.13) | Noisy-output trimming | Long, noisy command output is trimmed before it reaches the main conversation, keeping errors, summaries and key lines; can be turned off, and the original stays readable |
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Done (0.13) | Token benchmark tool | `bench/run.py` measures tokens, cost and completion rate on fixed tasks with and without Chutora; **no numbers published yet**, see [Benchmark](#benchmark) |
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Done (0.14) | Read dedup, MCP output trimming, clarify | Unchanged re-reads in the same conversation get one line; huge MCP payloads are trimmed first; vague tasks or "not sure" get a few multiple-choice questions first, with the answers saved as a task brief |
| <img src="assets/icons/shield.svg" width="18" height="18" alt=""> Done (0.15) | Flight Deck | The status line shows what Claude is doing right now (stable path, official mechanisms only); agent-board becomes a full panel: now, to-do progress, workload, timeline, files |
| <img src="assets/icons/clipboard.svg" width="18" height="18" alt=""> Planned | Code map and blast radius | A compact symbol index saved to memory; before changing a function, list what it affects; warns when the index is stale |
| <img src="assets/icons/eyes.svg" width="18" height="18" alt=""> Experimental: feat/v2-batch1 | Dangerous-action guard | Force push, pushing to main, deleting files outside the project, touching `.env`, `DROP TABLE` and the like ask you first; `rm -rf ~` and the like are blocked; in bypass-permissions mode the ones a backup can't undo are blocked too; the list is yours to edit |
| <img src="assets/icons/eyes.svg" width="18" height="18" alt=""> Experimental: feat/v2-batch1 | Groundwork for learning | A token-free observation log (with trimmed / re-read signals and a strict privacy switch), a change log and memory identity data; MCP trimming no longer cuts plain-text guides |
| <img src="assets/icons/eyes.svg" width="18" height="18" alt=""> Experimental: feat/v2-batch2 | Decision engine | Confidence for bounded choices computed locally (similar records, smoothing, cold start, bucketed calibration, Brier); actions you agreed to and that are recoverable run automatically after a restore point, with notifications until you answer; `/chutora ok` / `undo` feedback; safety rules never relaxed |
| <img src="assets/icons/clipboard.svg" width="18" height="18" alt=""> Planned | Routing that learns from outcomes | Record how each delegation turned out and suggest delegation-table fixes, applied only after you confirm |
| <img src="assets/icons/clipboard.svg" width="18" height="18" alt=""> Planned | Stuck rescue | When the AI keeps failing and every fix makes it worse: gather evidence, stop the bleeding, offer two or three ways out, and record the lesson |
| <img src="assets/icons/clipboard.svg" width="18" height="18" alt=""> Planned | Project checkup | Beyond the `/chutora doctor` install check: test gaps, stale memory, unused tools and a quick security sweep in one go |

Every new feature follows the same principle: **lightweight, manual, reversible** — no extra token burn for the sake of automation.

**Open-source methodologies absorbed** (Chutora takes only the methods and implements them itself; it contains none of their code):

- [rea](https://github.com/morluto/rea): evidence-based analysis (evidence-analysis: observed / inferred / unknown and the finding ledger)
- [strix](https://github.com/usestrix/strix): security review and authorized testing (security-review, security-test)
- [TokenEconomizer](https://github.com/microsoft/TokenEconomizer): token-saving practices (toolprune, micro-skills, hooks that act only through context)
- [google-research/harness2](https://github.com/google-research/harness2): self-improvement (harness-tune and harness-lessons)
- [github/spec-kit](https://github.com/github/spec-kit): the clarify step (clarify-first)
- [colbymchenry/codegraph](https://github.com/colbymchenry/codegraph): a single entry point and the benchmark approach (`/chutora`, `bench/`), and the reference for the planned code map
- [rtk](https://github.com/rtk-ai/rtk): how to trim command output (noisy-output trimming)
- [affaan-m/ECC](https://github.com/affaan-m/everything-claude-code): the confidence-score intuition of continuous-learning-v2 and its observation hook (the observation log)
- Cloudflare [Clef](https://blog.cloudflare.com/clef-decision-models/) and [Laya](https://huggingface.co/convaiinnovations/laya): decision models' bounded choices, calibration and thresholds (multiple-choice clarify questions, the guard's ask / deny, the decision engine's confidence and automation thresholds); only the method, these models are never called
- Docker's collection of [AI coding agent incidents](https://www.docker.com/blog/ai-coding-agent-horror-stories/) (for example [the rm -rf incident](https://www.docker.com/blog/coding-agent-horror-stories-the-rm-rf-incident/)): the basis for the danger guard's rules

Planned items also draw on [ruflo](https://github.com/ruvnet/ruflo).

---

<a name="docs"></a>

## <img src="assets/icons/clipboard.svg" width="26" height="26" alt=""> More docs

| Doc | What's in it |
|---|---|
| [Advanced guide](docs/advanced.en.md) | What problem this solves, usage and glossary, modes / language / weekly recap, how it works in detail, advanced settings, memory, design trade-offs, other ways to install, layout |
| [FAQ](docs/faq.en.md) | Does it cost anything, does it change my settings, how is it different from `/rewind`, does economy mode hurt quality |
| [Troubleshooting](docs/troubleshooting.en.md) | Nothing happens after install, messages are in the wrong language, no status line, agents show up twice |
| [Deployment notes](docs/%E9%83%A8%E7%BD%B2%E5%AE%89%E8%A3%9D.md) (Chinese) | install.sh, uninstalling, upgrading from old versions |
| [Architecture](docs/spec.md) (Chinese) | Design rationale and implementation notes |

---

<a name="status"></a>

## <img src="assets/icons/pin.svg" width="26" height="26" alt=""> Status

**v0.16.0-beta.17, early version (experimental: main).** Versions up to 0.10.0 were named smart-agent-route, and up to 0.7.0 tiered-agents; to upgrade, remove the old version first (see the section on upgrading from tiered-agents (0.7.0 and earlier) in the [deployment notes](docs/%E9%83%A8%E7%BD%B2%E5%AE%89%E8%A3%9D.md)). The context reminder (on by default again since 12/08), handoff, bulk, and the Explore override were ported from the author's personal setup: the hook has fired in real conversations and Explore and bulk are confirmed to run on Haiku, but all are still being validated. The worker-hard escalation chain, the research skill, and the plugin form of the hooks have not been used in practice yet. agent-board and reply-detail have been tested in the VS Code extension 2.1.301 for the board; persistent mode, the button in the board, and the reply-format injection are still being validated. The `/chutora` entry point, doctor, modes, bilingual messages and weekly recap added in 0.12 have unit tests but haven't been validated in long real-world use yet. Noisy-output trimming (0.13) and read dedup, MCP output trimming and clarify (0.14) have unit tests, but the format for replacing tool output was inferred from Claude Code's type definitions and docs and has not yet been confirmed in a real session. The 0.16 danger guard, observation log and MCP trimming fix have unit tests and were tested with `claude -p` (Claude Code 2.1.319): the guard stopped the commands it should ask about, without running them, in default mode and with `--dangerously-skip-permissions`, while ordinary commands ran; the observation log added no tokens; long plain-text MCP output came through in full while a long JSON list was still trimmed. The 0.16.0-beta.2 bypass-mode blocking, route-setup asking only once, the observation privacy switch and the trimmed / re-read signals have unit tests and were tested with `claude -p --dangerously-skip-permissions` (Claude Code 2.1.319): the hook received `permission_mode` `bypassPermissions`, a force push to a nonexistent remote was blocked with the right message, `git reset --hard` still behaved as ask (not run, since nobody can confirm in a non-interactive run), ordinary commands ran, and the observation log got `trimmed` and `reread` records. The confirmation prompt the guard triggers in an interactive session has not been tested yet; you can check it yourself with the steps in [troubleshooting](docs/troubleshooting.en.md#check-the-danger-guard-in-your-own-interactive-claude-code). The 0.16.0-beta.3 decision engine has unit tests (formula, smoothing, cold start, similarity, calibration, thresholds and modes, restore points and undo, notifications and feedback, guard integration) and was tested with `claude -p` (Claude Code 2.1.319, Sonnet): in a scratch project, `rm -rf build/` first ran in bypass-permissions mode with a restore point saved first and one line at the end of the reply; after answering `/chutora:chutora ok <id> auto` (handled directly by the UserPromptSubmit hook), `claude -p` in the default permission mode also ran the same command automatically and said so, while `rm -rf dist/` was not automatic (denied); `/chutora:chutora undo <id>` restored `build/`; a force push to a non-existent remote was blocked in bypass mode and asked in default mode, and answering `ok … auto` could not make it automatic; `permissions.deny` in settings still wins over the hook's allow. A normal session costs about 320 extra input tokens per request (two more lines in the conventions). Notifications and feedback in an interactive session have not been tested yet. The 0.16.0-beta.8 usage meter (limits / last turn / net saved≈ on the status line, the Mac menu bar, the panel's limits area, the PreCompact / SessionEnd automatic handoff snapshot, reminders off by default) has unit tests; the status line was run in a cloud container with fake stdin JSON, the menu-bar script on Linux with a fake usage.json and fake Codex files, and the panel mod mounted with `claude plugin test`. A real subscription account in an interactive CLI, macOS with SwiftBar, the real Desktop / VS Code panel and real Codex files have not been tested yet; see [supported platforms](docs/spec.md) (Chinese). Net saved≈ is an estimate, shown as it is and possibly negative; it is not a promise of any fixed saving. 0.16.0-beta.11 changed the conventions based on `claude -p` measurements (2 runs per setup, synthetic tasks): the main conversation makes small edits itself and only large changes go to worker, with Sonnet suggested for daily use and Opus for hard problems; long debugging sessions and architecture design have not been tested. 0.16.0-beta.14 adds the cache expiry time to the status line (measured on 7,892 local calls: the main conversation caches for 1 hour, subagents for 5 minutes) and the `toolprune` startup audit; both have unit tests and were run in the author's desktop Code, not yet in other setups. 0.16.0-beta.14 turns the context reminder back on by default, based on a backtest (69 real conversations: starting a new conversation at 100k cost 8–15% less than waiting for auto-compact, API-equivalent, quality loss not counted); loop guard suggests writing a handoff, starting a new conversation and typing `/model opus` when the main conversation runs on Sonnet; worker-hard now uses Opus. All have unit tests; the reminder and the new loop guard hint have not fired in a real conversation yet. 0.16.0-beta.15 adds the delegate nudge: based on a month of local logs (Opus doing edits itself in the main conversation was 57% of cost), when the Opus main conversation has 60k+ context and makes its 3rd own write in one prompt, it suggests handing off to the worker; for now a random half of such turns get it and the other half are only logged, to compare cost over the same period, and no effect is claimed until then. Unit-tested; not yet fired in a real conversation. 0.16.0-beta.16 adds effect experiments: trimming, MCP trimming, read dedup, the context reminder, the clarify reminder, loop guard and the delegate nudge run normally half the time and act as a control the other half, at random, in daily use; `/chutora ab report` compares the two and says cheaper / more expensive / no difference / still collecting. The analysis was A/A-checked on 391 of the author's real turns (neither arm acted, and it correctly found no difference); no per-feature results yet.

Known rough edges:

- Delegation relies on `description` matching and is not guaranteed. To be sure, use `@agent-chutora:worker`.
- Hook behavior in Cowork is unverified.
- `MEMORY.md` decays and needs periodic tidying (over 150 lines is the signal).
- The Haiku execution layer is empty by default; see the enabling conditions in `plugins/chutora/skills/route-setup/templates/runner.md.example`.
- `harvester` only reads local sessions.
- The mod API is marked early access; Claude Code updates may require adjustments.

Issues are welcome.

---

<a name="license"></a>

## <img src="assets/icons/doc.svg" width="26" height="26" alt=""> License

MIT
