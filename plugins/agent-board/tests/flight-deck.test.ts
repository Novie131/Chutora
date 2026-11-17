import { expect, mock, test } from 'claude-code/testing'
import { DECK_LABELS } from '../hooks/deck-view.js'
import { plain, newDeck, callStart, callEnd, todoProgress, addUsage, workload, progressSvg, workloadSvg, iconSvg, normalizeLimits, applyMeasure, recordTurn, mergeUsageFile, resetLabel, quotaSvg } from '../hooks/deck-logic.js'

test('白話翻譯：與 chutora 狀態列同一份規則', async () => {
  expect(plain('Bash', { command: 'cd app && npm test -- checkout' }).text).toBe('跑測試')
  expect(plain('Bash', { command: 'git push' }, 'en').text).toBe('Push')
  expect(plain('Grep', { pattern: 'TypeError', path: '/a/src' })).toEqual({ text: '在 src 裡找「TypeError」', raw: 'Grep "TypeError" src', icon: 'search' })
  expect(plain('Agent', { subagent_type: 'chutora:worker', description: '修 checkout' }).text).toBe('派工給 worker：修 checkout')
  expect(plain('Read', { file_path: '/a/src/checkout.ts' }).text).toBe('讀 checkout.ts')
  expect(plain('mcp__slack__send', {}, 'en').text).toBe('Use slack: send')
  expect(plain('Unknown', {}).text).toBe('Unknown')
})

test('時間線：子 agent 標名、連續相同動作合併、檔案增刪行數、待辦與工作量', async () => {
  const d = newDeck()
  const info = new Map([['a1', { type: 'worker', model: 'Sonnet' }]])
  callStart(d, { tool: 'Grep', tool_use_id: 'c1', pattern: 'TypeError', path: '/a/src' }, 0, info, 'zh')
  callEnd(d, 'c1', { result: 'x' }, 1000)
  callStart(d, { tool: 'Read', tool_use_id: 'c2', file_path: '/a/src/checkout.ts', agentId: 'a1' }, 1000, info, 'zh')
  callEnd(d, 'c2', { result: 'x' }, 1400)
  callStart(d, { tool: 'Read', tool_use_id: 'c3', file_path: '/a/src/checkout.ts', agentId: 'a1' }, 1500, info, 'zh')
  callEnd(d, 'c3', { result: 'x' }, 1600)
  callStart(d, { tool: 'Edit', tool_use_id: 'c4', file_path: '/a/src/checkout.ts', old_string: 'a', new_string: 'a\nb', agentId: 'a1' }, 2000, info, 'zh')
  callEnd(d, 'c4', { result: 'x' }, 4000)
  callStart(d, { tool: 'Bash', tool_use_id: 'c5', command: 'npm test', agentId: 'a1' }, 4000, info, 'zh')
  callEnd(d, 'c5', { isError: true, result: 'x' }, 9000)
  callStart(d, { tool: 'TodoWrite', tool_use_id: 'c6', todos: [{ content: 'a', status: 'completed' }, { content: 'b', activeForm: '補測試', status: 'in_progress' }, { content: 'c', status: 'pending' }] }, 9000, info, 'zh')
  callEnd(d, 'c6', { result: 'x' }, 9100)

  expect(d.events.map((e) => [e.who, e.text, e.status, e.count])).toEqual([
    ['main', '在 src 裡找「TypeError」', 'ok', 1],
    ['worker', '讀 checkout.ts', 'ok', 2],
    ['worker', '修改 checkout.ts', 'ok', 1],
    ['worker', '跑測試', 'error', 1],
    ['main', '更新待辦清單（1/3）', 'ok', 1],
  ])
  expect(d.edited.get('/a/src/checkout.ts')).toEqual({ plus: 2, minus: 1 })
  expect([...d.read]).toEqual(['/a/src/checkout.ts'])
  expect(todoProgress(d)).toEqual({ done: 1, total: 3, current: '補測試', next: 'c', states: ['completed', 'in_progress', 'pending'] })

  addUsage(d, { input_tokens: 1000, cache_creation_input_tokens: 0, output_tokens: 0, cache_read_input_tokens: 50000 }, 'claude-opus-5-5', true)
  addUsage(d, { input_tokens: 3000, output_tokens: 0 }, 'claude-sonnet-5-5', false)
  const wl = workload(d)
  expect([wl.opus, wl.sonnet, wl.total, wl.delegated]).toEqual([1000, 3000, 4000, 0.75])
  expect(d.mainContext).toBe(51000)
})

test('時間線最多保留 40 筆；SVG 圖塊在字元上限內', async () => {
  const d = newDeck()
  for (let i = 0; i < 60; i++) {
    callStart(d, { tool: 'Bash', tool_use_id: 'x' + i, command: 'echo ' + i }, i, new Map(), 'zh')
    callEnd(d, 'x' + i, { isError: i % 2 === 0, result: '' }, i + 1)
  }
  expect(d.events.length).toBe(40)
  expect(progressSvg(['completed', 'in_progress', 'pending']).length).toBeLessThan(131072)
  expect(workloadSvg({ opus: 1, sonnet: 2, haiku: 3, other: 0, total: 6 }).includes('#A78BFA')).toBe(true)
  expect(iconSvg('chute').startsWith('<svg')).toBe(true)
})

function setup(on: any) {
  mock.clock(on)
  on('session.start', () => ({ cwd: '/work' }))
  on('command.register', () => ({ value: undefined }))
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'a1' }))
  on('agent.list', () => ({ value: [{ id: 'a1', description: '修 checkout', type: 'worker', status: 'running' }] }))
  on('ui.status', () => ({ value: undefined }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.close', () => ({ value: undefined }))
  on('tool.call', () => ({ result: 'ok', text: 'ok' }))
}

for (const surface of ['terminal', 'desktop'] as const) {
  test('駕駛艙面板（' + surface + '）：現在、時間線、子 agent 縮排、檔案、按鈕', async ($, on) => {
    setup(on)
    await $.session.start({ surface, isInteractive: true, cwd: '/work' })
    await $.agent.spawn({ prompt: 'x', description: '修 checkout', subagentType: 'chutora:worker', isBackground: true, origin: { kind: 'model' } } as any)
    await $.tool.call({ tool: 'Grep', pattern: 'TypeError', path: '/a/src' } as any)
    await $.tool.call({ tool: 'Edit', file_path: '/a/src/checkout.ts', old_string: 'a', new_string: 'a\nb\nc', replace_all: false, agentId: 'a1' } as any)
    const ui = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 100, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    expect(await ui.find({ type: 'Text', text: /^駕駛艙$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /在 src 裡找「TypeError」/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /修改 checkout\.ts/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^worker$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^改過 1$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^\+3$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /估計（API 牌價）/ })).toBeDefined()
    if (surface === 'desktop') expect(await ui.find({ type: 'Svg' })).toBeDefined()
    else expect(await ui.find({ type: 'Svg' })).toBeUndefined()
    // 切到原始指令：時間線改顯示原始指令
    await ui.press({ key: 'raw' })
    expect(await ui.find({ type: 'Text', text: /^Grep "TypeError" src$/ })).toBeDefined()
    await ui.press({ key: 'plain' })
    expect(await ui.find({ type: 'Text', text: /在 src 裡找「TypeError」/ })).toBeDefined()
    await ui.unmount()

    // 窄面板（30 欄）：時間線改直排（第一行誰做的＋狀態）、「現在」卡的時間放最下面一行
    const keysOf = async (u: any) => (await u.findAll({ type: 'Box' })).map((b: any) => String(b.key ?? ''))
    const narrow = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 40, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 30, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    const nk = await keysOf(narrow)
    expect(nk.some((k: string) => k.startsWith('evh-'))).toBe(true)
    // Text 不帶 key，用文字認：窄面板是「時間 · 第 n 個動作」同一行
    expect(await narrow.find({ type: 'Text', text: / · 第 \d+ 個動作$/ })).toBeDefined()
    expect((await narrow.find({ key: 'stats' }))?.props.flexDirection).toBe('column')
    // 會換行的列只能給左右間距（columnGap）：gap 連上下一起給，換行後會多一整行空白
    const wrapKeys = (k: string) => ['hd', 'now-hd', 'legend', 'f-list', 'tk'].includes(k) || k.startsWith('qr-')
    const wraps = (await narrow.findAll({ type: 'Box' })).filter((b: any) => wrapKeys(String(b.key ?? '')))
    expect(wraps.map((b: any) => b.key)).toEqual(expect.arrayContaining(['hd', 'now-hd', 'legend', 'f-list']))
    for (const b of wraps) if (b.props.flexDirection === 'row') expect([b.key, b.props.gap]).toEqual([b.key, undefined])
    // 子 agent 列：圖形介面用可換行的分段，不會把「0s｜—」拆到兩行
    const rows = (await narrow.findAll({ type: 'Box' })).filter((b: any) => /^row-.*-0$/.test(String(b.key ?? '')))
    if (surface === 'desktop') expect(rows.length > 0 && rows.every((b: any) => b.props.flexWrap === 'wrap')).toBe(true)
    else expect(rows.length).toBe(0)
    await narrow.unmount()

    // 50 欄：時間線維持橫排，但統計卡仍直排（三張並排至少要 56 欄）
    const mid = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 60, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 50, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    expect((await keysOf(mid)).some((k: string) => k.startsWith('evh-'))).toBe(false)
    expect(await mid.find({ type: 'Text', text: / · 第 \d+ 個動作$/ })).toBeUndefined()
    expect(await mid.find({ type: 'Text', text: /^第 \d+ 個動作$/ })).toBeDefined()
    expect((await mid.find({ key: 'stats' }))?.props.flexDirection).toBe('column')
    await mid.unmount()
    // 70 欄：圖形介面統計卡並排
    const wide = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 100, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    expect((await wide.find({ key: 'stats' }))?.props.flexDirection).toBe(surface === 'desktop' ? 'row' : 'column')
    await wide.unmount()
  })
}

test('tool.call 只觀察：結果原樣回傳', async ($, on) => {
  setup(on)
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  const ran: any = await $.tool.call({ tool: 'Grep', pattern: 'x' } as any)
  expect(ran.result).toBe('ok')
})

const RL = [
  { kind: 'five_hour', percentUsed: 42, resetsAt: '2026-11-09T10:13:00.000Z' },
  { kind: 'seven_day', percentUsed: 18.5, resetsAt: '2026-11-12T06:00:00.000Z' },
  { kind: 'spend_limit', percentUsed: 5 },
]
const T0 = Date.parse('2026-11-09T08:00:00.000Z')

test('額度：讀數正規化、空讀數不清舊值、上一輪 token（cache 讀取不算進 total）', async () => {
  expect(normalizeLimits(RL)).toEqual({ five_hour: { pct: 42, resets_at: Date.parse('2026-11-09T10:13:00.000Z') / 1000 }, seven_day: { pct: 18.5, resets_at: Date.parse('2026-11-12T06:00:00.000Z') / 1000 } })
  expect(normalizeLimits([{ kind: 'five_hour', percentUsed: 'x' }, null])).toEqual({})
  const d = newDeck()
  expect(applyMeasure(d, RL)).toBe(true)
  expect(applyMeasure(d, [])).toBe(false)
  expect(d.quota.limits.five_hour.pct).toBe(42)
  expect(recordTurn(d, { input_tokens: 10, cache_creation_input_tokens: 200, cache_read_input_tokens: 5000, output_tokens: 30 })).toBe(true)
  expect(d.quota.lastTurn).toEqual({ input: 10, cache_write: 200, cache_read: 5000, output: 30, total: 240 })
  expect(recordTurn(d, undefined)).toBe(false)
})

test('額度：寫入 usage.json 只在較新時覆蓋並保留其他欄位；壞檔當空', async () => {
  const lim = { five_hour: { pct: 42, resets_at: 100 } }
  const old = JSON.stringify({ v: 1, limits: { source: 'statusline', updated_at: 1000, five_hour: { pct: 1, resets_at: 5 } }, claude: { net: -3 } })
  expect(mergeUsageFile(old, lim, 1000)).toBe(null)
  expect(mergeUsageFile(old, lim, 999)).toBe(null)
  const out = JSON.parse(mergeUsageFile(old, lim, 1001) as string)
  expect(out.limits).toEqual({ source: 'claude-mod', updated_at: 1001, five_hour: { pct: 42, resets_at: 100 } })
  expect(out.claude).toEqual({ net: -3 })
  expect(JSON.parse(mergeUsageFile('{壞掉', lim, 5) as string).limits.updated_at).toBe(5)
  expect(JSON.parse(mergeUsageFile('', lim, 5) as string).v).toBe(1)
  expect(mergeUsageFile(old, {}, 2000)).toBe(null)
})

test('額度：重置時間文字與長條圖', async () => {
  const sec = (ms: number) => Math.floor((T0 + ms) / 1000)
  expect(resetLabel(sec(2 * 3600e3 + 13 * 60e3), T0)).toBe('2h13m 後')
  expect(resetLabel(sec(45 * 60e3), T0, 'en')).toBe('in 45m')
  expect(resetLabel(sec(-1000), T0)).toBe('即將重置')
  expect(resetLabel(sec(3 * 86400e3), T0)).toMatch(/^週[日一二三四五六] \d\d:\d\d$/)
  expect(resetLabel(sec(3 * 86400e3), T0, 'en')).toMatch(/^[A-Z][a-z]{2} \d\d:\d\d$/)
  expect(quotaSvg(96, 200).includes('#F85149')).toBe(true)
  expect(quotaSvg(85, 200).includes('#E3B341')).toBe(true)
  expect(quotaSvg(10, 200).includes('#3FB950')).toBe(true)
})

function quotaSetup(on: any, writes: string[], file?: string, usage: any = { rateLimits: RL }, lang = 'zh') {
  const clock = mock.clock(on, { now: T0 })
  mock.env(on, { HOME: '/home/u', CHUTORA_LANG: lang })
  on('session.measure', () => ({ changed: ['rateLimits'] }))
  on('turn.complete', () => ({ text: '' }))
  on('session.start', () => ({ cwd: '/work' }))
  on('command.register', () => ({ value: undefined }))
  on('ui.status', () => ({ value: undefined }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('agent.list', () => ({ value: [] }))
  on('session.usage', () => ({ value: { startedAt: 0, context: {}, rateLimits: usage.rateLimits } }))
  on('fs.read', () => {
    if (file === undefined) throw new Error('ENOENT')
    return { value: file }
  })
  on('fs.write', (_$: any, e: any) => {
    writes.push(e.path + '\n' + e.text)
    return { value: undefined }
  })
  return clock
}

for (const surface of ['terminal', 'desktop'] as const) {
  test('駕駛艙額度區（' + surface + '）：5h／週、重置、上一輪 token、寫入 usage.json', async ($, on) => {
    const writes: string[] = []
    quotaSetup(on, writes, JSON.stringify({ v: 1, claude: { net: 7 } }))
    await $.session.start({ surface, isInteractive: true, cwd: '/work' })
    expect(writes.length).toBe(1)
    const [path, text] = writes[0].split('\n')
    expect(path).toBe('/home/u/.claude/chutora/usage.json')
    const j = JSON.parse(text)
    expect(j.claude).toEqual({ net: 7 })
    expect(j.limits.source).toBe('claude-mod')
    expect(j.limits.updated_at).toBe(Math.floor(T0 / 1000))
    expect(j.limits.five_hour.pct).toBe(42)

    await $.session.measure({ context: {}, rateLimits: [{ kind: 'five_hour', percentUsed: 97, resetsAt: '2026-11-09T09:30:00.000Z' }], changed: ['rateLimits'] } as any)
    await $.turn.complete({ turnId: 't1', answer: '', durationMs: 5, isAborted: false, reason: 'end_turn', usage: { model: 'claude-opus-5-5', input_tokens: 12, output_tokens: 300, cache_read_input_tokens: 90000, cache_creation_input_tokens: 1500 } } as any)
    const ui = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 100, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    expect(await ui.find({ type: 'Text', text: /^總額度（不含分模型）$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^97%$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /重置 1h30m 後/ })).toBeDefined()
    // 上一輪 token 拆成「名稱 數字」小組，窄面板才能整組換行
    expect(await ui.find({ type: 'Text', text: /^上一輪 token$/ })).toBeDefined()
    for (const s of [/^快取寫$/, /^1\.5k$/, /^快取讀$/, /^90k$/, /^300$/]) expect(await ui.find({ type: 'Text', text: s })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /沒有額度讀數/ })).toBeUndefined()
    await ui.unmount()

    // 窄面板（桌面版側欄約 30 欄）：長條不帶固定寬、統計卡直排、標題省略副標
    const narrow = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 40, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 30, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    if (surface === 'desktop') {
      // 圖示固定寬沒關係，長條（額度）不能帶固定寬
      // Svg 的 key 不會帶出來，用 alt 認：額度條 alt 是「97%」、工作量條是「workload」
      const bars = (await narrow.findAll({ type: 'Svg' })).filter(s => /%$|^workload$/.test(String(s.props.alt)))
      expect(bars.length).toBe(2)
      for (const s of bars) expect(s.props.width).toBeUndefined()
    }
    expect(await narrow.find({ type: 'Text', text: /^Flight Deck$/ })).toBeUndefined()
    // 底部按鈕列要能換行，窄面板才不會把「回覆：精簡」擠出右緣
    expect((await narrow.find({ key: 'ft' }))?.props.flexWrap).toBe('wrap')
    expect(await narrow.find({ type: 'Text', text: /^97%$/ })).toBeDefined()
    await narrow.unmount()
  })
}

test('駕駛艙額度區：沒有讀數（非訂閱）顯示「沒有額度讀數」，英文版跟 lang', async ($, on) => {
  const writes: string[] = []
  quotaSetup(on, writes, undefined, { rateLimits: [] }, 'en')
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  expect(writes.length).toBe(0)
  const mount = () => $.ui.mount({
    plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface: 'terminal',
    viewport: { columns: 100, rows: 40 },
    props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
  } as any)
  const ui = await mount()
  expect(await ui.find({ type: 'Text', text: /^No usage reading$/ })).toBeDefined()
  await ui.unmount()
  expect(DECK_LABELS.zh.noQuota).toBe('沒有額度讀數')
})

test('額度區閒置時每 60 秒對時並重讀額度（沒有子 agent 也會更新）', async ($, on) => {
  const writes: string[] = []
  const usage: any = { rateLimits: RL }
  const clock = quotaSetup(on, writes, undefined, usage)
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  const mount = () => $.ui.mount({
    plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface: 'terminal',
    viewport: { columns: 100, rows: 40 },
    props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
  } as any)
  let ui = await mount()
  expect(await ui.find({ type: 'Text', text: /重置 2h13m 後/ })).toBeDefined()
  await ui.unmount()
  // 閒置 61 分鐘，期間額度在別處用到 60%：沒有任何回合或工具呼叫，面板也要跟上
  usage.rateLimits = [{ kind: 'five_hour', percentUsed: 60, resetsAt: '2026-11-09T10:13:00.000Z' }, RL[1]]
  await clock.advance(61 * 60000)
  ui = await mount()
  expect(await ui.find({ type: 'Text', text: /重置 1h12m 後/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^60%$/ })).toBeDefined()
  await ui.unmount()
})

test('額度寫檔失敗時安靜略過，且檔案較新時不覆蓋', async ($, on) => {
  const writes: string[] = []
  quotaSetup(on, writes, JSON.stringify({ v: 1, limits: { source: 'statusline', updated_at: Math.floor(T0 / 1000) + 50 } }))
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  expect(writes.length).toBe(0)
})

// ---- Chutora 狀態區 ----
import { buildStatus, statusText, parseMode, toggleOn, isCowork } from '../hooks/chutora-status.js'

async function chutoraPane($: any, on: any, opts: { env?: Record<string, string>; files?: Record<string, string> | null; lang?: string }) {
  const files = opts.files
  mock.clock(on, { now: T0 })
  mock.env(on, { HOME: '/home/u', ...(opts.lang ? { CHUTORA_LANG: opts.lang } : {}), ...(opts.env || {}) })
  on('session.start', () => ({ cwd: '/work' }))
  on('command.register', () => ({ value: undefined }))
  on('ui.status', () => ({ value: undefined }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('agent.list', () => ({ value: [] }))
  on('session.usage', () => ({ value: { startedAt: 0, context: {}, rateLimits: [] } }))
  on('fs.exists', (_$: any, e: any) => ({ value: !!files && e.path === '/home/u/.claude/chutora' }))
  on('fs.read', (_$: any, e: any) => {
    const name = String(e.path).replace('/home/u/.claude/chutora/', '')
    if (files && name in files) return { value: files[name] }
    throw new Error('ENOENT')
  })
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  return $.ui.mount({
    plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface: 'terminal',
    viewport: { columns: 100, rows: 40 },
    props: { title: '駕駛艙', isFocused: true, bodyColumns: 70, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
  } as any)
}

test('Chutora 狀態純邏輯：讀值規則與 chutora.py 一致', async () => {
  expect(parseMode('Quality\n')).toBe('balanced') // 大寫被去掉 → 空 → balanced
  expect(parseMode(' quality\n')).toBe('quality')
  expect(parseMode('eco-nomy')).toBe('economy')
  expect(parseMode('nonsense')).toBe('balanced')
  expect(toggleOn(' 0 ', '')).toBe(false)
  expect(toggleOn('1', ' OFF \n')).toBe(false)
  expect(toggleOn(undefined, 'on')).toBe(true)
  expect(toggleOn('', '')).toBe(true)
  expect(isCowork('remote_cowork_desktop')).toBe(true)
  expect(isCowork('cli')).toBe(false)
  expect(isCowork(undefined)).toBe(false)
  expect(buildStatus({ installed: false, modeText: 'quality', env: {}, files: {}, lang: 'zh' })).toBe(null)
  expect(statusText(null, true, 'zh')).toBe(null)
})

test('Chutora 狀態區：預設值（有目錄、沒有任何檔案）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: {} })
  expect(await ui.find({ type: 'Text', text: /^Chutora 狀態$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^模式 平衡・語言 中文$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^瘦身 開・去重 開・MCP 瘦身 開・守門 開・觀察紀錄 開$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Cowork/ })).toBeUndefined()
})

test('Chutora 狀態區：trim 檔為 off → 瘦身關', async ($, on) => {
  const ui = await chutoraPane($, on, { files: { trim: 'off\n' } })
  expect(await ui.find({ type: 'Text', text: /^瘦身 關・去重 開・/ })).toBeDefined()
})

test('Chutora 狀態區：CHUTORA_GUARD=0 → 守門關（沒有目錄也顯示）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: null, env: { CHUTORA_GUARD: '0' } })
  expect(await ui.find({ type: 'Text', text: /守門 關・觀察紀錄 開$/ })).toBeDefined()
})

test('Chutora 狀態區：mode 檔為 quality（英文）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: { mode: 'quality\n' }, lang: 'en' })
  expect(await ui.find({ type: 'Text', text: /^Chutora status$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^Mode quality · Language English$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^trim on · dedup on · mcp-trim on · guard on · observe on$/ })).toBeDefined()
})

test('Chutora 狀態區：Cowork 才有提示行（中文）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: {}, env: { CLAUDE_CODE_ENTRYPOINT: 'remote_cowork_desktop' } })
  expect(await ui.find({ type: 'Text', text: /^Cowork：這些設定只到這個 task 結束$/ })).toBeDefined()
})

test('Chutora 狀態區：Cowork 提示行（英文）；非 Cowork 沒有', async ($, on) => {
  const ui = await chutoraPane($, on, { files: {}, lang: 'en', env: { CLAUDE_CODE_ENTRYPOINT: 'remote_cowork_x' } })
  expect(await ui.find({ type: 'Text', text: /^Cowork: these settings last until this task ends$/ })).toBeDefined()
  expect(statusText(buildStatus({ installed: true, modeText: '', env: {}, files: {}, lang: 'en' }), false, 'en')?.note).toBe(null)
})

test('Chutora 狀態區：非 Cowork（cli）沒有提示行', async ($, on) => {
  const ui = await chutoraPane($, on, { files: {}, env: { CLAUDE_CODE_ENTRYPOINT: 'cli' } })
  expect(await ui.find({ type: 'Text', text: /^模式 / })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Cowork/ })).toBeUndefined()
})

test('Chutora 狀態區：沒裝 chutora（沒有目錄、沒有 CHUTORA_ 環境變數）整區不顯示', async ($, on) => {
  const ui = await chutoraPane($, on, { files: null })
  expect(await ui.find({ type: 'Text', text: /Chutora 狀態/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /^模式 / })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /^駕駛艙$/ })).toBeDefined() // 面板其他部分照常
})

test('Chutora 狀態區：面板縮小時不顯示', async ($, on) => {
  const ui = await chutoraPane($, on, { files: {} })
  await ui.press({ key: 'collapse' })
  expect(await ui.find({ type: 'Text', text: /^模式 / })).toBeUndefined()
})
