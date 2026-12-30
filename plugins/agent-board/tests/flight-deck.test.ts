import { expect, mock, test } from 'claude-code/testing'
import { DECK_LABELS } from '../hooks/deck-view.js'
import {
  plain, newDeck, callStart, callEnd, todoProgress, addUsage, workload, progressSvg, workloadSvg, iconSvg, normalizeLimits, applyMeasure, mergeUsageFile, resetLabel, pctColor,
  addPrompt, turnStart, turnEnd, deckState, linkAgent, itemTitle, bashWrites,
} from '../hooks/deck-logic.js'
import CASES from './plain-cases.js'

test('白話翻譯：與 chutora 狀態列同一份規則', async () => {
  expect(plain('Bash', { command: 'cd app && npm test -- checkout' }).text).toBe('跑測試')
  expect(plain('Bash', { command: 'git push' }, 'en').text).toBe('Push')
  expect(plain('Grep', { pattern: 'TypeError', path: '/a/src' })).toEqual({ text: '在 src 裡找「TypeError」', raw: 'Grep "TypeError" src', icon: 'search' })
  expect(plain('Agent', { subagent_type: 'chutora:worker', description: '修 checkout' }).text).toBe('派工給 worker：修 checkout')
  expect(plain('Read', { file_path: '/a/src/checkout.ts' }).text).toBe('讀 checkout.ts')
  expect(plain('mcp__slack__send', {}, 'en').text).toBe('Use slack: send')
  expect(plain('Unknown', {}).text).toBe('Unknown')
})

const items = (d: any) => d.turns.flatMap((t: any) => t.items)
// 跑完一個工具呼叫
function run(d: any, id: string, call: any, ran: any = { result: 'x' }, info = new Map()) {
  callStart(d, { tool_use_id: id, ...call }, 0, info, 'zh')
  return callEnd(d, id, ran, 1)
}

test('改過的檔案：Write、NotebookEdit、MultiEdit 都列入並算對行數', async () => {
  const d = newDeck()
  run(d, 'w1', { tool: 'Write', file_path: '/p/a.txt', content: 'x\ny\n' })
  run(d, 'w2', { tool: 'NotebookEdit', notebook_path: '/p/b.ipynb', new_source: 'x' })
  run(d, 'w3', { tool: 'MultiEdit', file_path: '/p/c.txt', edits: [{ old_string: 'a\nb', new_string: 'a\nc' }, { old_string: '', new_string: 'z' }] })
  run(d, 'w4', { tool: 'Write', file_path: '/p/no.txt', content: 'x' }, { isError: true })
  expect([...d.edited].map(([p, v]: any) => [p, v.plus, v.minus])).toEqual([['/p/a.txt', 2, 0], ['/p/b.ipynb', 1, 0], ['/p/c.txt', 2, 1]])
  expect(items(d).length).toBe(4)
})

test('驗收9：同一組指令的說明文字（deck.py 用同一份 plain-cases.js）', async () => {
  for (const [tool, input, lang, want] of CASES as any[]) expect([input.command, plain(tool, input, lang).text]).toEqual([input.command, want])
})

test('時間線：依提問分段、子 agent 動作收在派工行、檔案增刪行數、待辦與工作量', async () => {
  const d = newDeck()
  const info = new Map([['a1', { type: 'worker', model: 'Sonnet' }]])
  addPrompt(d, '修 checkout\n第二行不顯示', 0)
  callStart(d, { tool: 'Agent', tool_use_id: 'g1', subagent_type: 'chutora:worker', description: '修 checkout' }, 0, info, 'zh')
  linkAgent(d, 'g1', 'a1')
  run(d, 'c2', { tool: 'Read', file_path: '/a/src/checkout.ts', agentId: 'a1' }, undefined, info)
  run(d, 'c3', { tool: 'Read', file_path: '/a/src/checkout.ts', agentId: 'a1' }, undefined, info)
  run(d, 'c4', { tool: 'Edit', file_path: '/a/src/checkout.ts', old_string: 'a', new_string: 'a\nb', agentId: 'a1' }, undefined, info)
  run(d, 'c5', { tool: 'Bash', command: 'npm test', agentId: 'a1' }, { isError: true }, info)
  run(d, 'x1', { tool: 'Read', file_path: '/z', agentId: 'zz' }, undefined, info)
  run(d, 'c6', { tool: 'TodoWrite', todos: [{ content: 'a', status: 'completed' }, { content: 'b', activeForm: '補測試', status: 'in_progress' }, { content: 'c', status: 'pending' }] })

  expect(d.turns.map((t: any) => [t.text, t.steps])).toEqual([['修 checkout', 7]])
  const [dispatch, stray] = d.turns[0].items
  expect([dispatch.text, dispatch.steps]).toEqual(['worker：修 checkout', 4])
  expect(dispatch.children.map((e: any) => [itemTitle(e), e.status])).toEqual([
    ['查資料：讀 checkout.ts 等 2 步', 'ok'], ['修改 checkout.ts', 'ok'], ['跑測試', 'error'],
  ])
  // 對不到派工的子 agent 動作照一般動作列出並標執行者
  expect([stray.who, stray.text]).toEqual(['agent', '讀 z'])
  expect(d.edited.get('/a/src/checkout.ts')).toEqual({ plus: 1, minus: 0, counted: true })
  expect(todoProgress(d)).toEqual({ done: 1, total: 3, current: '補測試', next: 'c', states: ['completed', 'in_progress', 'pending'] })

  addUsage(d, { input_tokens: 1000, cache_creation_input_tokens: 0, output_tokens: 0, cache_read_input_tokens: 50000 }, 'claude-opus-5-5', true)
  addUsage(d, { input_tokens: 3000, output_tokens: 0 }, 'claude-sonnet-5-5', false)
  const wl = workload(d)
  expect([wl.opus, wl.sonnet, wl.total, wl.delegated]).toEqual([1000, 3000, 4000, 0.75])
  expect(d.mainContext).toBe(51000)
})

test('沒有提問就建無標題段；最多 10 段', async () => {
  const d = newDeck()
  run(d, 'n1', { tool: 'Read', file_path: '/a' })
  expect(d.turns.map((t: any) => t.text)).toEqual([''])
  for (let i = 0; i < 12; i++) addPrompt(d, 'p' + i, i)
  expect(d.turns.map((t: any) => t.text)).toEqual(['p2', 'p3', 'p4', 'p5', 'p6', 'p7', 'p8', 'p9', 'p10', 'p11'])
})

test('驗收1：回合中沒有工具是工作中；中斷與錯誤後回到閒置', async () => {
  const d = newDeck()
  expect(deckState(d)).toBe('idle')
  turnStart(d, 0)
  expect(deckState(d)).toBe('working')
  run(d, 'r1', { tool: 'Read', file_path: '/a' })
  expect(deckState(d)).toBe('working')
  turnEnd(d, 5)
  expect(deckState(d)).toBe('idle')
  // 中斷時還沒收尾的提問不會卡在「等你」
  turnStart(d, 6)
  callStart(d, { tool: 'AskUserQuestion', tool_use_id: 'q' }, 6, new Map(), 'zh')
  turnEnd(d, 7)
  expect(deckState(d)).toBe('idle')
})

test('驗收3：213 個動作步數顯示 213（不受保留上限與合併影響）', async () => {
  const d = newDeck()
  addPrompt(d, '很多事', 0)
  for (let i = 0; i < 213; i++) run(d, 'x' + i, i < 100 ? { tool: 'Read', file_path: '/f' + i } : { tool: 'Bash', command: 'frob ' + i, description: '第 ' + i + ' 件' })
  expect(d.turns[0].steps).toBe(213)
  expect(d.callCount).toBe(213)
  expect(d.turns[0].items.length).toBe(60)
  expect(d.turns[0].dropped > 0).toBe(true)
})

test('驗收4：update_plan 的 items、advance、done＋start', async () => {
  const d = newDeck()
  const plan = (id: string, input: any, extra: any = {}) => run(d, id, { tool: 'mcp__ccd_turn__update_plan', ...input, ...extra })
  plan('p1', { items: [{ content: '一', status: 'in_progress' }, { content: '二', status: 'pending' }, { content: '三', status: 'pending' }], scope: 'x' })
  expect(todoProgress(d)).toEqual({ done: 0, total: 3, current: '一', next: '二', states: ['in_progress', 'pending', 'pending'] })
  plan('p2', { advance: true })
  expect(todoProgress(d)?.states).toEqual(['completed', 'in_progress', 'pending'])
  plan('p3', { done: [2], start: 3 })
  expect(todoProgress(d)?.states).toEqual(['completed', 'completed', 'in_progress'])
  // 子 agent 與失敗的呼叫不算
  plan('p4', { advance: true }, { agentId: 'a1' })
  run(d, 'p5', { tool: 'mcp__ccd_turn__update_plan', advance: true }, { isError: true })
  expect(todoProgress(d)?.done).toBe(2)
  // 多種來源：用最後更新的那個
  run(d, 't1', { tool: 'TodoWrite', todos: [{ content: 'z', status: 'pending' }] })
  expect(todoProgress(d)?.total).toBe(1)
  plan('p6', { advance: true })
  expect(todoProgress(d)?.done).toBe(3)
})

test('驗收5：heredoc 寫檔列入改過的檔案；讀取與轉向丟棄不算', async () => {
  const d = newDeck()
  d.cwd = '/work'
  const ev = run(d, 'h', { tool: 'Bash', command: "cat > a.txt <<'EOF'\nrm b.txt > c.txt\nEOF" })
  expect(ev.text).toBe('寫入 a.txt')
  expect([...d.edited.keys()]).toEqual(['/work/a.txt'])
  for (const [i, c] of ['cat a.txt', 'cmd 2>&1', 'cmd >/dev/null', 'grep "a > b" x', 'echo x > /tmp/t', 'echo x > /private/tmp/x/scratchpad/t'].entries()) run(d, 'n' + i, { tool: 'Bash', command: c })
  expect([...d.edited.keys()]).toEqual(['/work/a.txt'])
  expect(d.editedPartial).toBe(false)
  // 相對與絕對路徑的同一個檔只算一次
  run(d, 'e', { tool: 'Edit', file_path: '/work/a.txt', old_string: 'x\ny\nz', new_string: 'x\nY\nz' })
  expect([...d.edited]).toEqual([['/work/a.txt', { plus: 1, minus: 1, counted: true }]])
})

test('改過的檔案：各種指令的目標，看不出的標成部分', async () => {
  const files = (c: string) => bashWrites(c, '/w').files
  expect(files("sed -i '' 's/a/b/' src/x.js")).toEqual(['/w/src/x.js'])
  expect(files("sed -i -e 's/a/b/' x y")).toEqual(['/w/x', '/w/y'])
  expect(files('mv a.js lib/b.js')).toEqual(['/w/lib/b.js'])
  expect(files('cp a.js b.js dist/')).toEqual(['/w/dist/a.js', '/w/dist/b.js'])
  expect(files('cd sub && rm -f old.js; ls | tee ../n.txt')).toEqual(['/w/sub/old.js', '/w/n.txt'])
  expect(files('rm "app/[id]/page.tsx"')).toEqual(['/w/app/[id]/page.tsx'])
  // cd 到變數之後位置不明：相對路徑不列、標成部分；再 cd 到絕對路徑就恢復
  expect(bashWrites('cd $D && echo x > a.txt && rm b.txt', '/w')).toEqual({ files: [], partial: true })
  expect(bashWrites('cd "$D"; cd sub; echo x > a.txt; echo y > /w/c.txt', '/w')).toEqual({ files: ['/w/c.txt'], partial: true })
  expect(bashWrites('cd $D; cd /w/lib; echo x > a.txt', '/w')).toEqual({ files: ['/w/lib/a.txt'], partial: false })
  expect(bashWrites('cd $D && cat a.txt', '/w')).toEqual({ files: [], partial: false })
  expect(bashWrites('rm *.log; echo > "$OUT"', '/w')).toEqual({ files: [], partial: true })
  for (const c of ['python3 gen.py', 'git checkout -- x', 'git apply p.diff', 'npx prettier --write .']) expect([c, bashWrites(c, '/w').partial]).toEqual([c, true])
  for (const c of ['git status', 'git diff', 'npm test', 'node --version', 'ls -la']) expect([c, bashWrites(c, '/w').partial]).toEqual([c, false])
})

test('驗收6：主對話全是 Sonnet、沒有子 agent，委派 0%', async () => {
  const d = newDeck()
  addUsage(d, { input_tokens: 5000, output_tokens: 100 }, 'claude-sonnet-5-6', true)
  expect(workload(d).delegated).toBe(0)
})

test('驗收8：失敗的動作不會被合併掉', async () => {
  const d = newDeck()
  run(d, '1', { tool: 'Read', file_path: '/a' })
  run(d, '2', { tool: 'Read', file_path: '/b' }, { isError: true })
  run(d, '3', { tool: 'Read', file_path: '/c' })
  run(d, '4', { tool: 'Grep', pattern: 'x' })
  run(d, '5', { tool: 'Bash', command: 'git status' })
  run(d, '6', { tool: 'Bash', command: 'npm test' })
  run(d, '7', { tool: 'Bash', command: 'npm test' })
  run(d, '8', { tool: 'Bash', command: 'npm test' }, { deny: 'no' })
  expect(items(d).map((e: any) => [itemTitle(e), e.status])).toEqual([
    ['讀 a', 'ok'], ['讀 b', 'error'], ['查資料：讀 c 等 3 步', 'ok'], ['跑測試 ×2', 'ok'], ['跑測試', 'error'],
  ])
  expect(items(d)[2].raws).toEqual(['Read /c', 'Grep "x"', 'git status'])
})

test('SVG 圖塊在字元上限內', async () => {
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
  test('駕駛艙面板（' + surface + '）：現在、時間線、子 agent、檔案、按鈕', async ($, on) => {
    setup(on)
    await $.session.start({ surface, isInteractive: true, cwd: '/work' })
    await $.agent.spawn({ prompt: 'x', description: '修 checkout', subagentType: 'chutora:worker', isBackground: true, origin: { kind: 'model' } } as any)
    await $.tool.call({ tool: 'Grep', tool_use_id: 'g', pattern: 'TypeError', path: '/a/src' } as any)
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
    expect(await ui.find({ type: 'Text', text: /^\+2$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /估計（API 牌價）/ })).toBeDefined()
    if (surface === 'desktop') expect(await ui.find({ type: 'Svg' })).toBeDefined()
    else expect(await ui.find({ type: 'Svg' })).toBeUndefined()
    // 底部只有回覆模式與縮小；點一行展開原始指令
    for (const key of ['plain', 'raw']) expect(await ui.find({ key })).toBeUndefined()
    expect(await ui.find({ type: 'Text', text: /^Grep "TypeError" src$/ })).toBeUndefined()
    await ui.press({ key: 'ev-g' })
    expect(await ui.find({ type: 'Text', text: /^Grep "TypeError" src$/ })).toBeDefined()
    await ui.press({ key: 'ev-g' })
    expect(await ui.find({ type: 'Text', text: /^Grep "TypeError" src$/ })).toBeUndefined()
    await ui.unmount()

    // 窄面板（30 欄）：時間線改直排（第一行時間＋狀態）
    const keysOf = async (u: any) => (await u.findAll({ type: 'Box' })).map((b: any) => String(b.key ?? ''))
    const narrow = await $.ui.mount({
      plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface,
      viewport: { columns: 40, rows: 40 },
      props: { title: '駕駛艙', isFocused: true, bodyColumns: 30, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
    } as any)
    const nk = await keysOf(narrow)
    expect(nk.some((k: string) => k.startsWith('evh-'))).toBe(true)
    expect(await narrow.find({ type: 'Text', text: /個動作/ })).toBeUndefined()
    expect((await narrow.find({ key: 'stats' }))?.props.flexDirection).toBe('column')
    // 會換行的列只能給左右間距（columnGap）：gap 連上下一起給，換行後會多一整行空白
    const wrapKeys = (k: string) => ['hd', 'now-hd', 'legend', 'f-list', 'quota'].includes(k) || k.startsWith('qr-')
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

test('額度：讀數正規化、空讀數不清舊值', async () => {
  expect(normalizeLimits(RL)).toEqual({ five_hour: { pct: 42, resets_at: Date.parse('2026-11-09T10:13:00.000Z') / 1000 }, seven_day: { pct: 18.5, resets_at: Date.parse('2026-11-12T06:00:00.000Z') / 1000 } })
  expect(normalizeLimits([{ kind: 'five_hour', percentUsed: 'x' }, null])).toEqual({})
  const d = newDeck()
  expect(applyMeasure(d, RL)).toBe(true)
  expect(applyMeasure(d, [])).toBe(false)
  expect(d.quota.limits.five_hour.pct).toBe(42)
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
  expect([pctColor(96), pctColor(85), pctColor(10)]).toEqual(['#F85149', '#E3B341', '#3FB950'])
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
  test('駕駛艙額度區（' + surface + '）：5h／週、重置、沒有上一輪 token、寫入 usage.json', async ($, on) => {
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
    expect(await ui.find({ type: 'Text', text: /^額度$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /^97%$/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /重置 1h30m 後/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /上一輪 token|快取寫|快取讀/ })).toBeUndefined()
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
      // Svg 的 key 不會帶出來，用 alt 認：工作量條 alt 是「workload」；額度是一行文字
      const bars = (await narrow.findAll({ type: 'Svg' })).filter(s => /^workload$/.test(String(s.props.alt)))
      expect(bars.length).toBe(1)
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

// ---- chutora 守門提示 ----
import { buildStatus, parseMode, toggleOn } from '../hooks/chutora-status.js'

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
  expect(buildStatus({ installed: false, modeText: 'quality', env: {}, files: {}, lang: 'zh' })).toBe(null)
})

const guardLine = /守門已關閉|Guard is off/

test('驗收7：守門開著（預設、其他開關關閉、quality、Cowork）沒有任何 Chutora 區', async ($, on) => {
  const ui = await chutoraPane($, on, { files: { trim: 'off\n', mode: 'quality\n' }, env: { CLAUDE_CODE_ENTRYPOINT: 'remote_cowork_desktop' } })
  expect(await ui.find({ type: 'Text', text: /Chutora 狀態|^模式 |瘦身 |Cowork/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: guardLine })).toBeUndefined()
})

test('驗收7：守門關閉時只有一行提示（沒有目錄也顯示）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: null, env: { CHUTORA_GUARD: '0' } })
  expect(await ui.find({ type: 'Text', text: /^守門已關閉$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^模式 |瘦身 /  })).toBeUndefined()
})

test('驗收7：守門檔為 off（英文）', async ($, on) => {
  const ui = await chutoraPane($, on, { files: { guard: 'off\n' }, lang: 'en' })
  expect(await ui.find({ type: 'Text', text: /^Guard is off$/ })).toBeDefined()
})

test('驗收7：沒裝 chutora 不顯示；沒有子 agent 就沒有子 agent 區；底部只有兩顆按鈕', async ($, on) => {
  const ui = await chutoraPane($, on, { files: null })
  expect(await ui.find({ type: 'Text', text: guardLine })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /^駕駛艙$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^子 agent$|估計（API 牌價）/ })).toBeUndefined()
  expect((await ui.findAll({ type: 'Button' })).map((b: any) => b.key).sort()).toEqual(['collapse', 'mode'])
})

test('驗收7：detailButton 關閉時底部只有縮小', { options: { detailButton: false } }, async ($, on) => {
  const ui = await chutoraPane($, on, { files: {} })
  expect((await ui.findAll({ type: 'Button' })).map((b: any) => b.key)).toEqual(['collapse'])
})

test('守門提示：面板縮小時不顯示', async ($, on) => {
  const ui = await chutoraPane($, on, { files: null, env: { CHUTORA_GUARD: '0' } })
  await ui.press({ key: 'collapse' })
  expect(await ui.find({ type: 'Text', text: guardLine })).toBeUndefined()
})

// ---- 回合、等你與展開（經由 hooks） ----
async function deckPane($: any, columns = 70) {
  return $.ui.mount({
    plugin: 'agent-board', component: 'Pane', requestId: 'agent-board', surface: 'terminal',
    viewport: { columns: 100, rows: 40 },
    props: { title: '駕駛艙', isFocused: true, bodyColumns: columns, placement: 'inline', scroll: { offset: 0, bodyRows: 30 }, view: {} },
  } as any)
}
const has = async ($: any, text: RegExp) => {
  const ui = await deckPane($)
  const found = !!(await ui.find({ type: 'Text', text }))
  await ui.unmount()
  return found
}
function turnSetup(on: any) {
  setup(on)
  on('turn.start', (_$: any, e: any) => ({ turnId: e.turnId }))
  on('turn.complete', () => ({ text: '' }))
  on('prompt.submit', (_$: any, e: any) => ({ text: e.text }))
}
const done = (reason: string, extra: any = {}) => ({ turnId: 't', answer: '', durationMs: 1, isAborted: reason === 'aborted', reason, ...extra }) as any

test('驗收1：turn 事件：工作中、中斷與錯誤後閒置、子 agent 的 turn 事件不影響', async ($, on) => {
  turnSetup(on)
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  expect(await has($, /^閒置$/)).toBe(true)
  await $.turn.start({ text: 'x', turnId: 's', agentId: 'a1' } as any)
  expect(await has($, /^思考或撰寫中$/)).toBe(false)
  for (const reason of ['aborted', 'error', 'refusal', 'answer']) {
    await $.turn.start({ text: 'x', turnId: 't' } as any)
    expect(await has($, /^工作中 /)).toBe(true)
    expect(await has($, /^思考或撰寫中$/)).toBe(true)
    await $.turn.complete(done('answer', { agentId: 'a1' }))
    expect(await has($, /^工作中 /)).toBe(true)
    await $.turn.complete(done(reason))
    expect([reason, await has($, /^閒置$/), await has($, /^工作中 |待命/)]).toEqual([reason, true, false])
  }
})

test('驗收2：AskUserQuestion 執行中顯示等你', async ($, on) => {
  let release: any
  on('tool.call', () => new Promise((r) => { release = r }))
  mock.clock(on)
  on('session.start', () => ({ cwd: '/work' }))
  on('command.register', () => ({ value: undefined }))
  on('ui.status', () => ({ value: undefined }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.close', () => ({ value: undefined }))
  on('agent.list', () => ({ value: [] }))
  on('turn.start', (_$: any, e: any) => ({ turnId: e.turnId }))
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await $.turn.start({ text: 'x', turnId: 't' } as any)
  const call = $.tool.call({ tool: 'AskUserQuestion', questions: [] } as any)
  for (let i = 0; i < 20 && !release; i++) await Promise.resolve()
  expect(await has($, /^等你/)).toBe(true)
  release({ result: 'ok' })
  await call
  expect(await has($, /^工作中 /)).toBe(true)
})

test('驗收2：權限詢問後顯示等你，工具開始執行後回到工作中；兩個 hook 回傳值原封不動', async ($, on) => {
  turnSetup(on)
  const asked = { decision: { behavior: 'deny', message: 'm' } }
  const seen: any[] = []
  on('classic.PermissionRequest', (_$: any, e: any) => { seen.push(e); return asked })
  on('tool.run', (_$: any, e: any) => { seen.push(e); return { result: 'ran' } })
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await $.turn.start({ text: 'x', turnId: 't' } as any)
  const answer = await $.classic.PermissionRequest({ tool_name: 'Bash', tool_input: { command: 'rm x' } } as any)
  expect(answer).toEqual(asked)
  expect(seen[0].tool_input).toEqual({ command: 'rm x' })
  expect(await has($, /^等你 /)).toBe(true)
  expect(await has($, /等你決定是否允許 Bash/)).toBe(true)
  const ran = await $.tool.run({ tool: 'Bash', tool_use_id: 'b', command: 'rm x' } as any)
  expect(ran).toEqual({ result: 'ran' })
  expect(seen[1].command).toBe('rm x')
  expect(await has($, /^工作中 /)).toBe(true)
})

test('提問分段與展開：插話另開一段、超過 12 行收起、較早段點了展開', async ($, on) => {
  turnSetup(on)
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await $.prompt.submit({ text: '第一個問題' } as any)
  await $.tool.call({ tool: 'Read', tool_use_id: 'old', file_path: '/a/old.ts' } as any)
  await $.prompt.submit({ text: '第二個問題' } as any)
  for (let i = 0; i < 15; i++) await $.tool.call({ tool: 'Bash', tool_use_id: 'b' + i, command: 'frob', description: '第 ' + i + ' 件' } as any)
  const ui = await deckPane($)
  const lines = async () => (await ui.findAll({ type: 'Button' })).map((b: any) => String(b.key)).filter((k: string) => k.startsWith('ev-'))
  expect((await lines()).length).toBe(12)
  expect((await lines())[0]).toBe('ev-b14')
  expect(await ui.find({ type: 'Text', text: /^還有 3 件$/ })).toBeDefined()
  const more = (await ui.findAll({ type: 'Button' })).find((b: any) => String(b.key).startsWith('more-'))
  await ui.press({ key: more!.key! })
  expect((await lines()).length).toBe(15)
  const older = (await ui.findAll({ type: 'Button' })).find((b: any) => String(b.key).startsWith('turn-'))
  expect(older?.props.label).toBe('第一個問題')
  await ui.press({ key: older!.key! })
  expect(await lines()).toEqual(expect.arrayContaining(['ev-old']))
})

test('驗收8：點開一行看得到原始指令', async ($, on) => {
  turnSetup(on)
  await $.session.start({ surface: 'terminal', isInteractive: true, cwd: '/work' })
  await $.tool.call({ tool: 'Bash', tool_use_id: 'r', command: 'frob --all', description: '整理資料' } as any)
  const ui = await deckPane($)
  expect(await ui.find({ type: 'Text', text: /^frob --all$/ })).toBeUndefined()
  await ui.press({ key: 'ev-r' })
  expect(await ui.find({ type: 'Text', text: /^frob --all$/ })).toBeDefined()
})
