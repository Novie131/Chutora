// 駕駛艙（Flight Deck）的純函式：白話翻譯、指令解析、回合與時間線、檔案、計畫、工作量與 SVG 圖塊。不碰 $，方便單獨測試。
// 白話翻譯規則與 plugins/chutora/hooks/deck.py 同一份（狀態列用），改一邊時另一邊要一起改。
import { ICONS } from './icons.js'

export const COLORS = {
  bg: '#0B1324', card: '#121D33', line: '#24365C', ink: '#E6ECF5', mute: '#8C9BB5',
  orange: '#FF6A26', orange2: '#FF9A4A', opus: '#FF6A26', sonnet: '#A78BFA', haiku: '#58C4DC',
  ok: '#3FB950', bad: '#F85149', run: '#E3B341', empty: '#1C2B4B',
}
export const MAX_TURNS = 10
export const MAX_ITEMS = 60
const MAX_RAWS = 20
const PLAN_TOOL = 'mcp__ccd_turn__update_plan'

// ---------------------------------------------------------------- 白話翻譯
const base = (p) => {
  const s = String(p ?? '').replace(/\/+$/, '')
  const i = s.lastIndexOf('/')
  return i >= 0 ? s.slice(i + 1) || s : s
}
const short = (s, n) => {
  const t = String(s ?? '').replace(/\s+/g, ' ').trim()
  return t.length <= n ? t : t.slice(0, n - 1) + '…'
}
function stripPrefix(cmd) {
  let c = String(cmd ?? '').trim()
  for (let i = 0; i < 6; i++) {
    const m = c.match(/^(cd\s+\S+\s*(&&|;)\s*)/) || c.match(/^([A-Za-z_][A-Za-z0-9_]*=\S*\s+)/) || c.match(/^(sudo|time|exec|command|nohup)\s+/)
    if (!m) break
    c = c.slice(m[0].length).trim()
  }
  return c
}
const BASH_RULES = [
  [/^(npm|pnpm|yarn|bun)\s+(i|install|ci|add)\b/, '安裝套件', 'Install packages', 'box'],
  [/^(npm|pnpm|yarn|bun)\s+(run\s+)?test\b/, '跑測試', 'Run tests', 'rocket'],
  [/^(npm|pnpm|yarn|bun)\s+(run\s+)?build\b/, '建置', 'Build', 'box'],
  [/^(npm|pnpm|yarn|bun)\s+(run\s+)?lint\b/, '檢查程式碼', 'Lint', 'search'],
  [/^(npm|pnpm|yarn|bun)\s+(run\s+)?(dev|start|serve)\b/, '啟動開發伺服器', 'Start dev server', 'rocket'],
  [/^(npx\s+)?(pytest|jest|vitest|mocha|ava|rspec|phpunit)\b/, '跑測試', 'Run tests', 'rocket'],
  [/^python3?\s+-m\s+(pytest|unittest)\b/, '跑測試', 'Run tests', 'rocket'],
  [/^(go|cargo|dotnet|swift|mix|deno)\s+test\b/, '跑測試', 'Run tests', 'rocket'],
  [/^(mvn|gradle|\.\/gradlew)\s+(\S+\s+)*test\b/, '跑測試', 'Run tests', 'rocket'],
  [/^make\s+(test|check)\b/, '跑測試', 'Run tests', 'rocket'],
  [/^(cargo|go|dotnet|swift)\s+build\b|^(npx\s+)?tsc\b|^make\b|^(mvn|gradle|\.\/gradlew)\b/, '建置', 'Build', 'box'],
  [/^(pip3?|uv|poetry|pipx|brew|apt(-get)?|gem|cargo)\s+(install|add|sync)\b/, '安裝套件', 'Install packages', 'box'],
  [/^(npx\s+)?(eslint|prettier|ruff|black|flake8|mypy|golangci-lint)\b/, '檢查程式碼', 'Lint', 'search'],
  [/^git\s+status\b/, '看 git 狀態', 'Check git status', 'branch', true],
  [/^git\s+diff\b/, '看修改差異', 'View changes', 'branch', true],
  [/^git\s+(log|show)\b/, '看提交紀錄', 'View history', 'branch', true],
  [/^git\s+add\b/, '暫存修改', 'Stage changes', 'branch'],
  [/^git\s+commit\b/, '提交 commit', 'Commit', 'branch'],
  [/^git\s+push\b/, '推上遠端', 'Push', 'branch'],
  [/^git\s+(pull|fetch)\b/, '拉下遠端更新', 'Pull updates', 'branch'],
  [/^git\s+(checkout|switch)\b/, '切換分支', 'Switch branch', 'branch'],
  [/^git\s+(branch)\b/, '看分支', 'List branches', 'branch', true],
  [/^git\s+(merge|rebase)\b/, '合併分支', 'Merge branches', 'branch'],
  [/^git\s+clone\b/, '下載 repo', 'Clone repo', 'branch'],
  [/^git\s+stash\b/, '暫存工作區', 'Stash work', 'branch'],
  [/^docker\s+(build|buildx)\b/, '建置容器映像', 'Build image', 'box'],
  [/^docker(-compose|\s+compose)?\s+(run|up|start)\b/, '啟動容器', 'Start containers', 'rocket'],
  [/^(ls|tree|exa|eza)\b/, '看資料夾內容', 'List files', 'folder', true],
  [/^(cat|head|tail|less|more|bat|nl)\b/, '看檔案內容', 'View a file', 'doc', true],
  [/^(grep|rg|ag|ack)\b/, '搜尋文字', 'Search text', 'search', true],
  [/^(find|fd)\b/, '找檔案', 'Find files', 'search', true],
  [/^mkdir\b/, '建立資料夾', 'Create folder', 'folder'],
  [/^(rm|rmdir|unlink)\b/, '刪除檔案', 'Delete files', 'scissors'],
  [/^mv\b/, '移動檔案', 'Move files', 'folder'],
  [/^cp\b/, '複製檔案', 'Copy files', 'copies'],
  [/^(curl|wget|http)\b/, '連網抓資料', 'Fetch from network', 'plug'],
  [/^sed\s+-i\b/, '直接改檔案', 'Edit a file in place', 'wrench'],
  [/^(chmod|chown)\b/, '改權限', 'Change permissions', 'wrench'],
  [/^(python3?|node|ruby|php|go\s+run|deno\s+run|bun\s+run|java)\b/, '執行程式', 'Run a program', 'rocket'],
  [/^(echo|printf)\b/, '輸出文字', 'Print text', 'scroll'],
]
const TOOL_PLAIN = {
  Read: ['讀 {x}', 'Read {x}', 'doc'],
  Edit: ['修改 {x}', 'Edit {x}', 'wrench'],
  MultiEdit: ['修改 {x}', 'Edit {x}', 'wrench'],
  Write: ['寫入 {x}', 'Write {x}', 'wrench'],
  NotebookEdit: ['修改筆記本 {x}', 'Edit notebook {x}', 'wrench'],
  Glob: ['找檔案 {x}', 'Find files {x}', 'search'],
  WebFetch: ['讀網頁 {x}', 'Read web page {x}', 'plug'],
  WebSearch: ['上網搜尋「{x}」', 'Search the web for “{x}”', 'search'],
  TodoWrite: ['更新待辦清單', 'Update to-do list', 'clipboard'],
  TaskCreate: ['新增待辦', 'Add a task', 'clipboard'],
  TaskUpdate: ['更新待辦', 'Update a task', 'clipboard'],
  AskUserQuestion: ['問你問題', 'Ask you a question', 'question'],
  Skill: ['載入技能 {x}', 'Load skill {x}', 'next'],
  ToolSearch: ['載入工具', 'Load tools', 'next'],
  ExitPlanMode: ['提出計畫', 'Propose a plan', 'scroll'],
  EnterPlanMode: ['進入規劃模式', 'Enter plan mode', 'scroll'],
  LSP: ['查程式碼定義', 'Look up code', 'search'],
  SendUserMessage: ['傳訊息給你', 'Message you', 'scroll'],
}

// ---------------------------------------------------------------- shell 指令解析（寫檔判斷與改過的檔案；plain 用的部分與 deck.py 同步）
// heredoc 的內文不是指令，先整段拿掉
function stripHeredocs(cmd) {
  const out = []
  const wait = []
  for (const line of String(cmd ?? '').split('\n')) {
    if (wait.length) {
      if (line.replace(/^\t+/, '') === wait[0]) wait.shift()
      continue
    }
    out.push(line)
    for (const m of line.matchAll(/(?<!<)<<(?!<)-?[ \t]*["'\\]?([A-Za-z_][A-Za-z0-9_.-]*)/g)) wait.push(m[1])
  }
  return out.join('\n')
}

// 切成簡單指令：[{ args: [word], outs: [{ word, fd }] }]；word 是 { v, dyn（含變數）, glob（含萬用字元）}
export function parseShell(cmd) {
  const s = stripHeredocs(cmd)
  const cmds = []
  let cur = { args: [], outs: [] }
  let word = null
  let redir = null
  const w = () => (word || (word = { v: '', dyn: false, glob: false }))
  const endWord = () => {
    if (!word) return
    if (!redir) cur.args.push(word)
    else if (redir.out && !(redir.dup && /^(\d+|-)$/.test(word.v))) cur.outs.push({ word, fd: redir.fd })
    redir = null
    word = null
  }
  const endCmd = () => {
    endWord()
    redir = null
    if (cur.args.length || cur.outs.length) cmds.push(cur)
    cur = { args: [], outs: [] }
  }
  let i = 0
  const n = s.length
  while (i < n) {
    const c = s[i]
    if (c === ' ' || c === '\t' || c === '\r') { endWord(); i++ }
    else if (c === '\\') {
      if (i + 1 < n && s[i + 1] !== '\n') w().v += s[i + 1]
      i += 2
    } else if (c === "'") {
      let j = s.indexOf("'", i + 1)
      if (j < 0) j = n
      w().v += s.slice(i + 1, j)
      i = j + 1
    } else if (c === '"') {
      const t = w()
      for (i++; i < n && s[i] !== '"'; i++) {
        if (s[i] === '\\' && i + 1 < n) { t.v += s[++i]; continue }
        if (s[i] === '$' || s[i] === '`') t.dyn = true
        t.v += s[i]
      }
      i++
    } else if (c === '$' && s[i + 1] === '(') {
      let depth = 0
      let j = i + 1
      for (; j < n; j++) {
        if (s[j] === '(') depth++
        else if (s[j] === ')' && --depth === 0) break
      }
      w().v += s.slice(i, j + 1)
      word.dyn = true
      i = j + 1
    } else if (c === '`') {
      let j = s.indexOf('`', i + 1)
      if (j < 0) j = n
      w().v += s.slice(i, j + 1)
      word.dyn = true
      i = j + 1
    } else if (c === '#' && !word) {
      while (i < n && s[i] !== '\n') i++
    } else if (c === '>' || c === '<' || (c === '&' && s[i + 1] === '>')) {
      let fd = ''
      if (word && /^\d+$/.test(word.v)) { fd = word.v; word = null } else endWord()
      const m = s.slice(i).match(/^(&>>|&>|>>|>\||>&|>|<<<|<<-|<<|<&|<>|<)/)
      const op = m[1]
      redir = { out: op.includes('>') && op !== '<>', dup: op === '>&', fd }
      i += op.length
    } else if (';|&\n()'.includes(c)) { endCmd(); i++ }
    else {
      const t = w()
      t.v += c
      if (c === '$') t.dyn = true
      if ('*?[{'.includes(c)) t.glob = true
      i++
    }
  }
  endCmd()
  return cmds
}

const SKIP_WORDS = ['sudo', 'time', 'exec', 'command', 'nohup', 'builtin', 'env', 'do', 'then', 'else', 'elif', 'if', 'while', 'until', '{', '!']
// 拿掉開頭的環境變數與包裝字，回傳 [指令名, 其餘參數]
function commandOf(c) {
  let k = 0
  while (k < c.args.length && (/^[A-Za-z_][A-Za-z0-9_]*=/.test(c.args[k].v) || SKIP_WORDS.includes(c.args[k].v))) k++
  return [k < c.args.length ? base(c.args[k].v) : '', c.args.slice(k + 1)]
}

// cat／echo／printf 導向檔案，或 tee 檔案 → 回傳檔名；否則 ''
export function writeTarget(cmd) {
  for (const c of parseShell(cmd)) {
    const [name, args] = commandOf(c)
    let t
    if (name === 'cat' || name === 'echo' || name === 'printf') t = c.outs.filter((o) => o.fd !== '2').map((o) => o.word).find((x) => !x.v.startsWith('/dev/'))
    else if (name === 'tee') t = args.find((x) => !x.v.startsWith('-') && !x.v.startsWith('/dev/'))
    if (t && t.v) return short(base(t.v), 30)
  }
  return ''
}

// 相對路徑以 cwd 補全並整理 . 與 ..；拿不到 cwd 就用原字串
export function resolvePath(path, cwd) {
  const p = String(path)
  if (p.startsWith('~')) return p
  const full = p.startsWith('/') ? p : cwd ? cwd + '/' + p : ''
  if (!full) return p
  const out = []
  for (const seg of full.split('/')) {
    if (seg === '' || seg === '.') continue
    if (seg === '..') out.pop()
    else out.push(seg)
  }
  return (full.startsWith('/') ? '/' : '') + out.join('/')
}

const skipPath = (p) => p.startsWith('/dev/') || p.includes('scratchpad') || /^\/(private\/)?tmp(\/|$)/.test(p)

// 可能改檔、但從指令看不出改了什麼
function opaque(name, args) {
  const a = args.map((x) => x.v)
  const has = (...f) => f.some((x) => a.includes(x))
  if (/^(python[\d.]*|node|ruby|perl|bash|sh|zsh|deno|bun)$/.test(name)) return !(a.length === 1 && /^(--version|--help|-v|-V)$/.test(a[0]))
  if (name === 'git') {
    let k = 0
    while (k < a.length && a[k].startsWith('-')) k += a[k] === '-C' || a[k] === '-c' ? 2 : 1
    return ['apply', 'am', 'checkout', 'switch', 'restore', 'reset', 'stash', 'merge', 'pull', 'rebase', 'revert', 'cherry-pick', 'mv', 'rm'].includes(a[k])
  }
  if (name === 'prettier') return has('--write', '-w')
  if (name === 'eslint') return has('--fix')
  if (name === 'ruff') return (has('format') || has('--fix')) && !has('--check', '--diff')
  if (name === 'black' || name === 'rustfmt') return !has('--check', '--diff', '--version')
  if (name === 'gofmt') return has('-w')
  if (name === 'go') return a[0] === 'fmt'
  if (name === 'cargo') return a[0] === 'fmt' && !has('--check')
  if (name === 'xargs') return has('rm', 'mv', 'cp', 'sed')
  return name === 'patch'
}

// Bash 指令改了哪些檔：{ files: [路徑], partial: 有看不出的改動 }
export function bashWrites(cmd, cwd) {
  const files = new Set()
  let partial = false
  let dir = cwd || ''
  let lost = false // cd 到看不出的地方（變數等）之後，相對路徑不知道是哪裡的檔
  const add = (x, suffix) => {
    if (!x || !x.v || x.v === '-') return
    if (x.dyn || x.glob || (lost && !/^[/~]/.test(x.v))) { partial = true; return }
    const p = resolvePath(suffix ? x.v.replace(/\/+$/, '') + '/' + suffix : x.v, dir)
    if (!skipPath(p)) files.add(p)
  }
  for (const c of parseShell(cmd)) {
    let [name, args] = commandOf(c)
    for (const o of c.outs) add(o.word)
    if ((name === 'npx' || name === 'bunx') && args.length) { name = args[0].v; args = args.slice(1) }
    const plainArgs = args.filter((x) => x.v && !x.v.startsWith('-'))
    if (name === 'cd') {
      const to = plainArgs[0]
      const abs = !!to && !to.dyn && !to.glob && to.v.startsWith('/')
      lost = !abs && (lost || !dir || !to || to.dyn || to.glob || /^~/.test(to.v))
      dir = lost ? '' : resolvePath(to.v, dir)
    } else if (name === 'tee' || name === 'rm') plainArgs.forEach((x) => add(x))
    else if ((name === 'mv' || name === 'cp') && plainArgs.length > 1) {
      const dest = plainArgs[plainArgs.length - 1]
      if (/(\/|^\.\.?)$/.test(dest.v)) for (const src of plainArgs.slice(0, -1)) add(dest, base(src.v))
      else add(dest)
    } else if (name === 'sed' && args.some((x) => /^(--in-place|-[nEr]*i)/.test(x.v))) {
      let script = false
      for (let k = 0; k < args.length; k++) {
        const v = args[k].v
        if (v === '-e' || v === '-f') { script = true; k++ }
        else if (!v || v.startsWith('-') || (/^\.\w{1,5}$/.test(v) && k > 0 && args[k - 1].v === '-i')) continue
        else if (!script) script = true
        else add(args[k])
      }
    } else if (opaque(name, args)) partial = true
  }
  return { files: [...files], partial }
}

// ---------------------------------------------------------------- 白話翻譯（續）
const hasCjk = (s) => /[\u3400-\u9fff\uf900-\ufaff]/.test(s)
// Claude 附的 description：中文介面要含中文字、英文介面要不含
function usableDescription(d, zh) {
  if (typeof d !== 'string' || !d.trim()) return ''
  return hasCjk(d) === zh ? short(d, 40) : ''
}

// 查資料的小動作（時間線會合成一行）
export function isLookup(tool, input) {
  if (['Read', 'Grep', 'Glob', 'LSP', 'ToolSearch'].includes(tool)) return true
  if (tool !== 'Bash') return false
  const command = input && input.command
  const cmd = stripPrefix(command)
  const rule = BASH_RULES.find((r) => r[0].test(cmd))
  if (!rule || !rule[4] || writeTarget(command)) return false
  const w = bashWrites(command)
  return !w.files.length && !w.partial
}

// 回傳 { text, raw, icon }：text 白話、raw 原始指令（小字）、icon 像素圖示名稱
export function plain(tool, input, lang = 'zh') {
  const inp = input && typeof input === 'object' ? input : {}
  const zh = lang !== 'en'
  const t = String(tool ?? '')
  try {
    if (t === 'Bash') {
      const cmd = stripPrefix(inp.command)
      const raw = short(cmd, 60)
      const rule = BASH_RULES.find((r) => r[0].test(cmd))
      const desc = usableDescription(inp.description, zh)
      if (desc) return { text: desc, raw, icon: rule ? rule[3] : 'rocket' }
      const target = writeTarget(inp.command)
      if (target) return { text: zh ? `寫入 ${target}` : `Write ${target}`, raw, icon: 'wrench' }
      if (rule) return { text: zh ? rule[1] : rule[2], raw, icon: rule[3] }
      return { text: zh ? '執行指令' : 'Run a command', raw, icon: 'rocket' }
    }
    if (t === 'Grep') {
      const pat = short(inp.pattern, 30)
      const where = inp.path ? short(base(inp.path), 24) : inp.glob ? short(inp.glob, 24) : ''
      if (where) return { text: zh ? `在 ${where} 裡找「${pat}」` : `Search ${where} for “${pat}”`, raw: `Grep "${pat}" ${where}`, icon: 'search' }
      return { text: zh ? `找「${pat}」` : `Search for “${pat}”`, raw: `Grep "${pat}"`, icon: 'search' }
    }
    if (t === 'Agent' || t === 'Task') {
      const who = String(inp.subagent_type || 'general-purpose').split(':').pop()
      const desc = short(inp.description, 32)
      const text = zh ? (desc ? `派工給 ${who}：${desc}` : `派工給 ${who}`) : (desc ? `Delegate to ${who}: ${desc}` : `Delegate to ${who}`)
      return { text, raw: `Agent ${who}`, icon: 'branch' }
    }
    if (t.startsWith('mcp__')) {
      const parts = t.split('__')
      const server = parts[1] || 'MCP'
      const name = parts.length > 2 ? parts[parts.length - 1] : t
      return { text: zh ? `用 ${server} 的 ${name}` : `Use ${server}: ${name}`, raw: t, icon: 'plug' }
    }
    const row = TOOL_PLAIN[t]
    if (row) {
      let x = ''
      let raw = t
      if (['Read', 'Edit', 'MultiEdit', 'Write'].includes(t)) { x = base(inp.file_path); raw = `${t} ${short(inp.file_path, 60)}` }
      else if (t === 'NotebookEdit') { x = base(inp.notebook_path); raw = `${t} ${short(inp.notebook_path, 60)}` }
      else if (t === 'Glob') { x = short(inp.pattern, 30); raw = `Glob ${x}` }
      else if (t === 'WebFetch') { const m = String(inp.url ?? '').match(/^\w+:\/\/([^/]+)/); x = m ? m[1] : short(inp.url, 30); raw = short(inp.url, 60) }
      else if (t === 'WebSearch') { x = short(inp.query, 30); raw = `WebSearch ${x}` }
      else if (t === 'Skill') { x = short(inp.skill, 30); raw = `Skill ${x}` }
      let text = (zh ? row[0] : row[1]).replace('{x}', x).replace(/\s+/g, ' ').trim()
      if (t === 'TodoWrite' && Array.isArray(inp.todos) && inp.todos.length) {
        const done = inp.todos.filter((d) => d && d.status === 'completed').length
        text += zh ? `（${done}/${inp.todos.length}）` : ` (${done}/${inp.todos.length})`
      }
      return { text, raw, icon: row[2] }
    }
  } catch (err) {
    // 翻譯失敗就用工具名稱
  }
  return { text: t || '?', raw: t, icon: 'next' }
}

// ---------------------------------------------------------------- 模型與 agent
export function family(model) {
  const m = String(model ?? '').toLowerCase()
  if (m.includes('opus')) return 'Opus'
  if (m.includes('sonnet')) return 'Sonnet'
  if (m.includes('haiku')) return 'Haiku'
  return m ? 'Other' : ''
}
export function familyColor(f) {
  return f === 'Opus' ? COLORS.opus : f === 'Sonnet' ? COLORS.sonnet : f === 'Haiku' ? COLORS.haiku : COLORS.mute
}

// ---------------------------------------------------------------- 狀態：回合、時間線、檔案、計畫、工作量
export function newDeck() {
  return {
    turns: [], byId: new Map(), dispatch: new Map(), nextTurn: 1, last: undefined, callCount: 0,
    turn: { active: false, startedAt: undefined, endedAt: undefined }, waiting: { permission: null },
    edited: new Map(), editedPartial: false, cwd: '', read: new Set(), todos: [], tasks: new Map(), plan: [], planFrom: '',
    usage: {}, subTokens: 0, mainContext: 0, quota: newQuota(),
  }
}

export function turnStart(deck, now) {
  deck.turn = { active: true, startedAt: now, endedAt: undefined }
  deck.waiting.permission = null
}

export function turnEnd(deck, now) {
  deck.turn = { active: false, startedAt: deck.turn.startedAt, endedAt: now }
  deck.waiting.permission = null
  // 中斷後沒收尾的提問不再算「等你」
  for (const ev of deck.byId.values()) if (ev.status === 'running' && !ev.agentId) ev.stale = true
}

const ASKING = ['AskUserQuestion', 'ExitPlanMode']

export function deckState(deck) {
  if (deck.waiting.permission) return 'waiting'
  for (const ev of deck.byId.values()) if (ev.status === 'running' && !ev.agentId && !ev.stale && ASKING.includes(ev.tool)) return 'waiting'
  return deck.turn.active ? 'working' : 'idle'
}

export function permissionAsked(deck, tool) {
  deck.waiting.permission = String(tool || '?')
}

// 回傳是否解除了等待
export function permissionSettled(deck, tool) {
  if (deck.waiting.permission !== String(tool || '?')) return false
  deck.waiting.permission = null
  return true
}

function newTurn(deck, text, now) {
  const turn = { id: 't' + deck.nextTurn++, text, at: now, items: [], steps: 0, dropped: 0 }
  deck.turns.push(turn)
  while (deck.turns.length > MAX_TURNS) {
    for (const it of deck.turns.shift().items) forget(deck, it)
  }
  return turn
}

// 使用者的一次提問（含插話）開一段
export function addPrompt(deck, text, now) {
  const first = String(text ?? '').split('\n').find((l) => l.trim()) || ''
  return newTurn(deck, short(first, 60), now)
}

function forget(deck, it) {
  for (const c of it.children) forget(deck, c)
  if (it.status !== 'running') deck.byId.delete(it.id)
}

// 超過上限時丟最舊的已完成項目，丟掉的步數記在 owner.dropped
function cap(deck, list, owner) {
  while (list.length > MAX_ITEMS) {
    const i = list.findIndex((x) => x.status !== 'running')
    if (i < 0) return
    const [old] = list.splice(i, 1)
    owner.dropped += old.count
    forget(deck, old)
  }
}

const listOf = (deck, ev) => {
  if (ev.parentId !== undefined) {
    const p = deck.byId.get(ev.parentId)
    return p && p.children
  }
  const t = deck.turns.find((x) => x.id === ev.turnId)
  return t && t.items
}

// agent.spawn 回傳的 agentId 對到派工那個動作
export function linkAgent(deck, toolUseId, agentId) {
  if (toolUseId && agentId && deck.byId.has(toolUseId)) deck.dispatch.set(agentId, toolUseId)
}

// 一次工具呼叫開始。agents：agentId → { type, model }（agent.spawn 記下的），用來標子 agent
export function callStart(deck, e, now, agents, lang) {
  const p = plain(e.tool, e, lang)
  const a = e.agentId ? agents.get(e.agentId) : undefined
  const tool = String(e.tool)
  const isDispatch = tool === 'Agent' || tool === 'Task'
  let text = p.text
  if (isDispatch) {
    const type = String(e.subagent_type || 'general-purpose').split(':').pop()
    const desc = short(e.description, 32)
    text = desc ? type + (lang === 'en' ? ': ' : '：') + desc : type
  }
  const raw = tool === 'Bash' ? short(e.command, 300) : p.raw
  const parent = e.agentId ? deck.byId.get(deck.dispatch.get(e.agentId)) : undefined
  let turn = parent ? deck.turns.find((x) => x.id === parent.turnId) : undefined
  if (!turn) turn = deck.turns[deck.turns.length - 1] || newTurn(deck, '', now)
  const ev = {
    id: e.tool_use_id, tool, agentId: e.agentId, who: e.agentId ? (a && a.type) || 'agent' : 'main',
    model: e.agentId ? (a && a.model) || '' : '', text, raw, icon: p.icon, start: now, end: undefined,
    status: 'running', count: 1, look: isLookup(tool, e), raws: [raw], dispatch: isDispatch, children: [], steps: 0, dropped: 0,
    turnId: turn.id, parentId: parent ? parent.id : undefined, input: e,
  }
  deck.callCount++
  turn.steps++
  deck.byId.set(ev.id, ev)
  deck.last = ev
  if (parent) {
    parent.steps++
    parent.children.push(ev)
    cap(deck, parent.children, parent)
  } else {
    turn.items.push(ev)
    cap(deck, turn.items, turn)
  }
  return ev
}

// 把 list[i] 併進前一項（兩者都成功、同一個執行者，且同為查資料或說明完全相同）
function mergeAt(deck, list, i) {
  const prev = list[i - 1]
  const ev = list[i]
  if (!prev || !ev || prev.status !== 'ok' || ev.status !== 'ok' || prev.dispatch || ev.dispatch) return ev
  if (prev.who !== ev.who || prev.agentId !== ev.agentId || prev.look !== ev.look || (!ev.look && prev.text !== ev.text)) return ev
  prev.count += ev.count
  prev.end = Math.max(prev.end, ev.end)
  prev.raws = prev.raws.concat(ev.raws).slice(0, MAX_RAWS)
  list.splice(i, 1)
  deck.byId.delete(ev.id)
  if (deck.last === ev) deck.last = prev
  return prev
}

// 時間線與「現在」上顯示的文字
export function itemTitle(ev, lang = 'zh') {
  if (ev.look && ev.count > 1) return lang === 'en' ? `Looking up: ${ev.text} (${ev.count} steps)` : `查資料：${ev.text} 等 ${ev.count} 步`
  return ev.text + (ev.count > 1 ? ' ×' + ev.count : '')
}

// 一次工具呼叫結束：ran 是 next(e) 的結果
export function callEnd(deck, id, ran, now) {
  const ev = deck.byId.get(id)
  if (!ev) return undefined
  ev.end = now
  ev.status = ran && (ran.deny || ran.isError) ? 'error' : 'ok'
  permissionSettled(deck, ev.tool)
  const inp = ev.input || {}
  if (ev.status === 'ok') {
    if (ev.tool === 'Edit') addEdit(deck, inp.file_path, ...diffLines(inp.old_string, inp.new_string))
    else if (ev.tool === 'MultiEdit' && Array.isArray(inp.edits)) for (const x of inp.edits) addEdit(deck, inp.file_path, ...diffLines(x && x.old_string, x && x.new_string))
    else if (ev.tool === 'Write') addEdit(deck, inp.file_path, lines(inp.content), 0)
    else if (ev.tool === 'NotebookEdit') addEdit(deck, inp.notebook_path, lines(inp.new_source), 0)
    else if (ev.tool === 'Read' && inp.file_path) deck.read.add(String(inp.file_path))
    else if (ev.tool === 'Bash') addBash(deck, inp)
    else if (ev.tool === PLAN_TOOL && !ev.agentId) applyPlan(deck, inp)
    else if (ev.tool === 'TodoWrite' && Array.isArray(inp.todos)) {
      deck.todos = inp.todos.filter((t) => t && typeof t === 'object').map((t) => ({ text: String(t.activeForm || t.content || ''), status: String(t.status || 'pending') }))
      deck.planFrom = 'todo'
    } else if (ev.tool === 'TaskCreate') {
      const m = String((ran && ran.text) || '').match(/#(\d+)/)
      const key = m ? m[1] : 'n' + deck.tasks.size
      deck.tasks.set(key, { text: String(inp.activeForm || inp.subject || ''), status: 'pending' })
      deck.planFrom = 'task'
    } else if (ev.tool === 'TaskUpdate' && inp.taskId !== undefined) {
      const t = deck.tasks.get(String(inp.taskId))
      if (t && typeof inp.status === 'string') t.status = inp.status === 'deleted' ? 'deleted' : inp.status
      deck.planFrom = 'task'
    }
  }
  delete ev.input
  // 連續的查資料動作、或說明完全相同的動作合併成一行
  const list = listOf(deck, ev)
  if (!list) return ev
  const i = list.indexOf(ev)
  if (i < 0) return ev
  const merged = mergeAt(deck, list, i)
  // 平行呼叫時後面那項可能先結束
  mergeAt(deck, list, list.indexOf(merged) + 1)
  return merged
}

// 整份寫入的行數（結尾換行不多算一行）
const lines = (s) => (typeof s === 'string' && s.length ? s.replace(/\n$/, '').split('\n').length : 0)

// Edit 的行數：先去掉 old／new 開頭與結尾相同的行，回傳 [增, 減]
function diffLines(oldText, newText) {
  const split = (s) => (typeof s === 'string' && s.length ? s.split('\n') : [])
  const a = split(oldText)
  const b = split(newText)
  let h = 0
  while (h < a.length && h < b.length && a[h] === b[h]) h++
  let t = 0
  while (t < a.length - h && t < b.length - h && a[a.length - 1 - t] === b[b.length - 1 - t]) t++
  return [b.length - h - t, a.length - h - t]
}

// counted：有行數可顯示（用指令改的檔案沒有）
function editEntry(deck, path) {
  const k = resolvePath(path, deck.cwd)
  const cur = deck.edited.get(k) || { plus: 0, minus: 0, counted: false }
  deck.edited.set(k, cur)
  return cur
}

function addEdit(deck, path, plus, minus) {
  if (!path) return
  const cur = editEntry(deck, String(path))
  cur.plus += plus
  cur.minus += minus
  cur.counted = true
}

function addBash(deck, inp) {
  const w = bashWrites(inp.command, inp.cwd || deck.cwd)
  for (const f of w.files) editEntry(deck, f)
  if (w.partial) deck.editedPartial = true
}

// mcp__ccd_turn__update_plan：items 整份取代；done／start 是 1 起算的編號；advance 完成目前這步並開始下一步
function applyPlan(deck, inp) {
  if (Array.isArray(inp.items)) deck.plan = inp.items.map((t) => ({ text: String((t && (t.content || t.title)) || ''), status: String((t && t.status) || 'pending') }))
  const set = (n, status) => {
    const t = deck.plan[Number(n) - 1]
    if (t) t.status = status
  }
  if (Array.isArray(inp.done)) for (const n of inp.done) set(n, 'completed')
  if (inp.start !== undefined) set(inp.start, 'in_progress')
  if (inp.advance) {
    const cur = deck.plan.find((t) => t.status === 'in_progress')
    if (cur) cur.status = 'completed'
    const nxt = deck.plan.find((t) => t.status === 'pending')
    if (nxt) nxt.status = 'in_progress'
  }
  deck.planFrom = 'plan'
}

// 計畫進度：多種來源都有時用最後更新的那個。回傳 { done, total, current, next, states } 或 null
export function todoProgress(deck) {
  const tasks = () => [...deck.tasks.values()].filter((t) => t.status !== 'deleted')
  const list = deck.planFrom === 'plan' ? deck.plan : deck.planFrom === 'task' ? tasks() : deck.todos.length ? deck.todos : tasks()
  if (!list.length) return null
  const done = list.filter((t) => t.status === 'completed').length
  const cur = list.find((t) => t.status === 'in_progress')
  const nxt = list.find((t) => t.status === 'pending')
  return { done, total: list.length, current: cur ? cur.text : '', next: nxt ? nxt.text : '', states: list.map((t) => t.status) }
}

// turn.step 的 usage 依模型家族累計（input＋cache 寫入＋output，不含 cache 讀取，與狀態列同一個定義）
export function addUsage(deck, usage, model, isMain) {
  if (!usage || typeof usage !== 'object') return false
  const n = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : 0)
  const f = family(typeof usage.model === 'string' && usage.model ? usage.model : model) || 'Other'
  const tokens = n(usage.input_tokens) + n(usage.cache_creation_input_tokens) + n(usage.output_tokens)
  deck.usage[f] = (deck.usage[f] || 0) + tokens
  if (isMain) deck.mainContext = n(usage.input_tokens) + n(usage.cache_creation_input_tokens) + n(usage.cache_read_input_tokens)
  else deck.subTokens += tokens
  return true
}

// 工作量：各家族 token 與「交給子 agent」的比例
export function workload(deck) {
  const opus = deck.usage.Opus || 0
  const sonnet = deck.usage.Sonnet || 0
  const haiku = deck.usage.Haiku || 0
  const other = deck.usage.Other || 0
  const total = opus + sonnet + haiku + other
  return { opus, sonnet, haiku, other, total, delegated: total ? deck.subTokens / total : 0 }
}

// 正在跑的最後一個工具；沒有就回傳上一個動作
export function currentEvent(deck) {
  let running
  for (const ev of deck.byId.values()) if (ev.status === 'running') running = ev
  return running || deck.last
}

export function runningCount(deck) {
  let n = 0
  for (const ev of deck.byId.values()) if (ev.status === 'running') n++
  return n
}

// ---------------------------------------------------------------- 額度：5 小時／每週用量
// 資料來源：session.measure／$.session.usage() 的 rateLimits。
export function newQuota() {
  return { limits: {} }
}

const KINDS = { five_hour: 'five_hour', seven_day: 'seven_day' }

// SessionRateLimit[] → { five_hour: { pct, resets_at(秒) }, seven_day: {...} }；只收這兩種視窗，壞值略過
export function normalizeLimits(rateLimits) {
  const out = {}
  if (!Array.isArray(rateLimits)) return out
  for (const r of rateLimits) {
    const k = r && KINDS[r.kind]
    if (!k || typeof r.percentUsed !== 'number' || !Number.isFinite(r.percentUsed)) continue
    const w = { pct: r.percentUsed }
    const ms = typeof r.resetsAt === 'string' ? Date.parse(r.resetsAt) : NaN
    if (Number.isFinite(ms)) w.resets_at = Math.floor(ms / 1000)
    out[k] = w
  }
  return out
}

// 記下最新讀數；回傳是否有任何一個視窗的讀數（空陣列＝非訂閱或還沒有讀數，保留舊值不清掉）
export function applyMeasure(deck, rateLimits) {
  const lim = normalizeLimits(rateLimits)
  if (!lim.five_hour && !lim.seven_day) return false
  deck.quota.limits = lim
  return true
}

// 合併進 ~/.claude/chutora/usage.json：只在 limits 較新時覆蓋，其他欄位原樣保留；壞檔當空。
// 回傳要寫的文字；不需要寫（沒有讀數，或檔案裡的 limits 一樣新或更新）回傳 null。
export function mergeUsageFile(existingText, limits, nowSec) {
  if (!limits || (!limits.five_hour && !limits.seven_day) || !Number.isFinite(nowSec)) return null
  let cur = {}
  try {
    const j = JSON.parse(existingText)
    if (j && typeof j === 'object' && !Array.isArray(j)) cur = j
  } catch (err) {
    cur = {}
  }
  const prev = cur.limits && typeof cur.limits === 'object' ? cur.limits.updated_at : undefined
  if (typeof prev === 'number' && prev >= nowSec) return null
  cur.v = 1
  cur.limits = { source: 'claude-mod', updated_at: nowSec, ...limits }
  return JSON.stringify(cur)
}

// 重置時間：24 小時內「2h13m 後」，否則「週四 14:00」（本機時間）
export function resetLabel(resetsAtSec, nowMs, lang = 'zh') {
  if (typeof resetsAtSec !== 'number' || !Number.isFinite(resetsAtSec)) return ''
  const diff = resetsAtSec * 1000 - nowMs
  if (diff <= 0) return lang === 'en' ? 'resetting' : '即將重置'
  const mins = Math.ceil(diff / 60000)
  if (diff < 24 * 3600 * 1000) {
    const s = mins >= 60 ? Math.floor(mins / 60) + 'h' + String(mins % 60).padStart(2, '0') + 'm' : mins + 'm'
    return lang === 'en' ? 'in ' + s : s + ' 後'
  }
  const d = new Date(resetsAtSec * 1000)
  const hm = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0')
  const wd = lang === 'en' ? ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] : ['週日', '週一', '週二', '週三', '週四', '週五', '週六']
  return wd[d.getDay()] + ' ' + hm
}

// 用量顏色：≥95 紅、≥80 黃、其餘綠
export function pctColor(pct) {
  return pct >= 95 ? COLORS.bad : pct >= 80 ? COLORS.run : COLORS.ok
}

// ---------------------------------------------------------------- SVG 圖塊（桌面版、VS Code、手機）
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')

export function iconSvg(name, size = 18) {
  const body = ICONS[name] || ICONS.next
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" width="${size}" height="${size}" shape-rendering="crispEdges">${body}</svg>`
}

// 分格進度：完成綠、進行中橘、未做深藍
export function progressSvg(states, width = 400) {
  const n = Math.max(1, Math.min(states.length, 24))
  // 間隔跟寬度等比例（寬 400 時 3），長條被縮放時格子之間才看得出來
  const gap = Math.max(3, Math.round(width / 130))
  const w = (width - gap * (n - 1)) / n
  const cells = states.slice(0, n).map((s, i) => {
    const c = s === 'completed' ? COLORS.ok : s === 'in_progress' ? COLORS.orange2 : COLORS.empty
    return `<rect x="${(i * (w + gap)).toFixed(1)}" y="0" width="${w.toFixed(1)}" height="10" fill="${c}"/>`
  })
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} 10" width="${width}" height="10" preserveAspectRatio="none" shape-rendering="crispEdges">${cells.join('')}</svg>`
}

// 工作量三色長條
export function workloadSvg(wl, width = 400) {
  const segs = [[wl.opus, COLORS.opus], [wl.sonnet, COLORS.sonnet], [wl.haiku, COLORS.haiku], [wl.other, COLORS.mute]].filter(([v]) => v > 0)
  let x = 0
  const rects = wl.total
    ? segs.map(([v, c]) => {
        const w = (v / wl.total) * width
        const r = `<rect x="${x.toFixed(1)}" y="0" width="${w.toFixed(1)}" height="14" fill="${c}"/>`
        x += w
        return r
      })
    : [`<rect x="0" y="0" width="${width}" height="14" fill="${COLORS.empty}"/>`]
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} 14" width="${width}" height="14" preserveAspectRatio="none"><clipPath id="r"><rect width="${width}" height="14" rx="3"/></clipPath><g clip-path="url(#r)" shape-rendering="crispEdges">${rects.join('')}</g></svg>`
}

// ---------------------------------------------------------------- 終端機：用文字方塊畫同樣的區塊
export function blockBar(parts, width) {
  // parts: [[value, color]]，回傳 [{ text, color }]，總寬 width 欄
  const total = parts.reduce((s, [v]) => s + v, 0)
  if (!total) return [{ text: '░'.repeat(width), color: COLORS.mute }]
  let used = 0
  const out = parts.map(([v, c], i) => {
    const w = i === parts.length - 1 ? width - used : Math.round((v / total) * width)
    used += w
    return { text: '█'.repeat(Math.max(0, w)), color: c }
  })
  return out.filter((p) => p.text)
}

export function progressCells(states) {
  return states.slice(0, 24).map((s) => ({ text: '■', color: s === 'completed' ? COLORS.ok : s === 'in_progress' ? COLORS.orange2 : COLORS.empty }))
}

export function statusMark(ev) {
  return ev.status === 'ok' ? '✓' : ev.status === 'error' ? '✗' : '…'
}
export function statusColor(ev) {
  return ev.status === 'ok' ? COLORS.ok : ev.status === 'error' ? COLORS.bad : COLORS.run
}

export { esc }
