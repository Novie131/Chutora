// 駕駛艙面板的畫面：桌面版／VS Code／手機用 Svg 畫進度格、工作量長條與像素圖示；終端機用文字與色塊畫同樣的區塊。
import {
  COLORS, currentEvent, familyColor, iconSvg, progressSvg, workloadSvg, todoProgress, workload, deckState, itemTitle,
  blockBar, progressCells, statusMark, statusColor, pctColor, resetLabel,
} from './deck-logic.js'
import { formatElapsed, formatTokens, truncate } from './board-logic.js'

const L = {
  zh: {
    title: '駕駛艙', working: '工作中', waiting: '等你', idle: '閒置', now: '現在', thinking: '思考或撰寫中',
    prev: '上一個動作', lastRound: '上一輪', allow: (tool) => `等你決定是否允許 ${tool}`,
    nothing: '還沒有動作', steps: (n) => `${n} 步`, more: (n) => `還有 ${n} 件`, fewer: '收起 ▾', dropped: (n) => `另有 ${n} 步較早的已省略`,
    untitled: '（沒有提問）', guard: '守門已關閉',
    todo: '計畫進度', next: '下一項', work: '這次的工作量', delegated: '交給子 agent',
    trimmed: '瘦身與去重擋下（估算）', ctx: '主對話 context', timeline: '時間線', files: '改過的檔案',
    edited: (n) => `改過 ${n}`, atLeast: (n) => `至少 ${n} 個`, read: '讀過', expand: '展開 ▸', fold: '收起 ▾',
    collapse: '▾ 縮小', none: '—', failed: '失敗',
    h5: '5 小時', wk: '每週', reset: '重置', quota: '額度', noQuota: '沒有額度讀數',
  },
  en: {
    title: 'Flight Deck', working: 'Working', waiting: 'Waiting for you', idle: 'Idle', now: 'Now', thinking: 'Thinking or writing',
    prev: 'Last action', lastRound: 'Last turn', allow: (tool) => `Waiting for your permission: ${tool}`,
    nothing: 'No actions yet', steps: (n) => `${n} steps`, more: (n) => `${n} more`, fewer: 'Show less ▾', dropped: (n) => `${n} earlier steps omitted`,
    untitled: '(no prompt)', guard: 'Guard is off',
    todo: 'Plan progress', next: 'Next', work: 'Workload this session', delegated: 'handed to subagents',
    trimmed: 'kept out by trimming (est.)', ctx: 'main context', timeline: 'Timeline', files: 'Files changed',
    edited: (n) => `Edited ${n}`, atLeast: (n) => `at least ${n}`, read: 'Read', expand: 'Show ▸', fold: 'Hide ▾',
    collapse: '▾ Collapse', none: '—', failed: 'Failed',
    h5: '5-hour', wk: 'Weekly', reset: 'resets', quota: 'Limits', noQuota: 'No usage reading',
  },
}

// 最新一段最多先顯示幾行
const SHOWN = 12
const dur = (ev, now) => formatElapsed((ev.end ?? now) - ev.start)
const base = (p) => String(p).split('/').pop()
const clock = (ms) => {
  const d = new Date(ms)
  return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0')
}

// 一個 agent 標籤：Opus 橘、Sonnet 紫、Haiku 藍
function whoTag(ev, mainModel) {
  const fam = ev.who === 'main' ? mainModel || 'Opus' : ev.model || 'Sonnet'
  return { label: ev.who === 'main' ? fam : ev.who, color: familyColor(fam) }
}

export function renderDeck(el, ctx) {
  const { Box, Text, Button, Svg } = el
  const { deck, now, lang, surface, columns, showRead, mainModel, savedTokens, subagentSection, footer, opened, toggle, guardOff } = ctx
  const t = L[lang] || L.zh
  const graphic = surface !== 'terminal' && typeof Svg === 'function'
  const cols = typeof columns === 'number' && columns > 0 ? columns : 60
  // 窄面板（桌面版側欄常在 30 欄上下）：統計卡改直排、長條不給固定寬，交給容器縮放
  const narrow = cols < 44
  // 統計卡三張並排至少要 56 欄，否則說明文字被擠成兩三行
  const stackStats = cols < 56
  // 長條：不指定寬度時 Svg 取 SVG 自身寬度、上限是容器寬，所以畫得比任何面板都寬（BAR），讓它被夾成剛好填滿容器
  //（SVG 已設 preserveAspectRatio="none"，高度固定）
  const BAR = 2400
  const fluid = (key, source, alt, height) => Box({ key: key + '-w', flexGrow: 1, flexShrink: 1, minWidth: 0, children: [Svg({ key, source, alt, height })] })
  const keep = (key, children) => Box({ key, flexDirection: 'row', alignItems: 'center', gap: 1, flexShrink: 0, children })
  const cur = currentEvent(deck)
  const state = deckState(deck)
  const stateColor = state === 'working' ? COLORS.ok : state === 'waiting' ? COLORS.run : COLORS.mute
  const prog = todoProgress(deck)
  const wl = workload(deck)
  const label = (s) => Text({ size: 'caption', dimColor: true, children: [s] })
  const section = (key, children) => Box({ key, flexDirection: 'column', gap: graphic ? 1 : 0, paddingY: graphic ? 1 : 0, children })

  // 頂端：工作中／等你／閒置，時間只算這一輪
  const turnMs = deck.turn.startedAt === undefined ? undefined : (deck.turn.endedAt ?? now) - deck.turn.startedAt
  const header = Box({
    key: 'hd', flexDirection: 'row', alignItems: 'center', columnGap: 1, flexWrap: 'wrap',
    children: [
      keep('hd-l', [
        graphic ? Svg({ key: 'logo', source: iconSvg('chute', 22), alt: 'Chutora', width: 22, height: 22 }) : Text({ color: COLORS.orange, children: ['▲'] }),
        Text({ bold: true, weight: 'bold', size: 'heading', children: [t.title] }),
        lang === 'zh' && !narrow ? Text({ dimColor: true, size: 'caption', children: ['Flight Deck'] }) : null,
      ].filter(Boolean)),
      Box({ flexGrow: 1, children: [] }),
      keep('hd-r', [
        Text({ color: stateColor, children: ['■'] }),
        Text({ color: stateColor, mono: true, children: [t[state] + (state !== 'idle' && turnMs !== undefined ? ' ' + formatElapsed(turnMs) : '')] }),
      ]),
    ],
  })

  // 現在：有工具在跑就顯示它；回合中沒有是思考或撰寫；閒置顯示上一輪花的時間
  const running = cur && cur.status === 'running' ? cur : undefined
  const headline = (text, color) => Text({ bold: true, weight: 'bold', color, children: [text] })
  let now1
  let sub1
  if (running) {
    const tag = whoTag(running, mainModel)
    now1 = [Text({ color: tag.color, bold: true, children: [tag.label + (running.model && running.who !== 'main' ? ' · ' + running.model : '')] }), headline(itemTitle(running, lang))]
    sub1 = [deck.waiting.permission ? t.allow(deck.waiting.permission) : state === 'waiting' ? t.waiting : '', dur(running, now)].filter(Boolean).join(' · ')
  } else if (state === 'waiting') {
    now1 = [headline(t.allow(deck.waiting.permission), COLORS.run)]
  } else if (state === 'working') {
    now1 = [headline(t.thinking)]
    sub1 = cur ? t.prev + '：' + itemTitle(cur, lang) : ''
  } else {
    now1 = [headline(t.idle, COLORS.mute)]
    sub1 = turnMs !== undefined ? t.lastRound + ' ' + formatElapsed(turnMs) : ''
  }
  const nowCard = Box({
    key: 'now', flexDirection: 'row', alignItems: 'center', gap: 1, paddingX: 1, paddingY: graphic ? 1 : 0,
    borderStyle: 'round', borderColor: state === 'idle' ? COLORS.line : COLORS.orange2,
    children: [
      graphic && running ? Svg({ key: 'nowicon', source: iconSvg(running.icon, 28), alt: running.text, width: 28, height: 28 }) : null,
      Box({
        flexDirection: 'column', flexGrow: 1, flexShrink: 1, minWidth: 0, children: [
          // 會換行的列只給左右間距：gap 會連上下一起給，換行後多出一整行空白
          Box({ key: 'now-hd', flexDirection: 'row', columnGap: 1, flexWrap: 'wrap', children: now1 }),
          sub1 ? Text({ key: 'now-meta', dimColor: true, size: 'caption', children: [sub1] }) : null,
        ].filter(Boolean),
      }),
    ].filter(Boolean),
  })

  const parts = [header]
  if (guardOff) parts.push(Text({ key: 'guard', color: COLORS.bad, bold: true, children: [t.guard] }))

  // 計畫進度併在「現在」底下
  const plan = []
  if (prog) {
    plan.push(
      Box({ flexDirection: 'row', children: [label(t.todo), Box({ flexGrow: 1, children: [] }), Text({ mono: true, children: [`${prog.done} / ${prog.total}`] })] }),
      graphic
        ? fluid('prog', progressSvg(prog.states, BAR), `${prog.done}/${prog.total}`, 10)
        : Box({ flexDirection: 'row', children: progressCells(prog.states).map((c, i) => Text({ key: 'c' + i, color: c.color, children: [c.text + ' '] })) }),
    )
    if (prog.current || prog.next) plan.push(Text({ wrap: 'truncate-end', children: [(prog.current ? '▸ ' + prog.current : '') + (prog.next ? (prog.current ? ' · ' : '') + t.next + '：' + prog.next : '')] }))
  }
  parts.push(section('s-now', [label(t.now), nowCard, ...plan]))

  // 時間線：依提問分段，新的在上；一行一件事，點一下看原始指令
  const press = (key, text, color, dim) => Button({
    key, label: text, plain: true, onPress: () => toggle(key),
    children: [Text({ color, dimColor: dim, wrap: 'truncate-end', children: [text] })],
  })
  const line = (ev, depth) => {
    const open = opened.has('ev-' + ev.id)
    const tag = whoTag(ev, mainModel)
    const meta = [
      Text({ dimColor: true, mono: true, children: [clock(ev.start)] }),
      Text({ color: statusColor(ev), mono: true, children: [statusMark(ev)] }),
      ev.who !== 'main' && depth === 0 ? Text({ color: tag.color, bold: true, children: [truncate(tag.label, 10)] }) : null,
    ].filter(Boolean)
    const title = (ev.status === 'error' ? t.failed + ' · ' : '') + itemTitle(ev, lang) + (ev.dispatch && ev.steps ? ' · ' + t.steps(ev.steps) : '')
    const body = Box({ flexDirection: 'column', flexGrow: 1, flexShrink: 1, minWidth: 0, children: [press('ev-' + ev.id, title, ev.status === 'error' ? COLORS.bad : undefined)] })
    // 窄面板：時間與狀態放第一行，動作文字獨占下一行
    const row = narrow
      ? Box({ key: 'evr-' + ev.id, flexDirection: 'column', paddingLeft: depth * 2, children: [
          Box({ key: 'evh-' + ev.id, flexDirection: 'row', gap: 1, children: meta }),
          body,
        ] })
      : Box({ key: 'evr-' + ev.id, flexDirection: 'row', gap: 1, paddingLeft: depth * 2, children: [keep('m-' + ev.id, meta), body] })
    if (!open) return [row]
    const raws = ev.raws.map((r, i) => Box({ key: 'raw-' + ev.id + '-' + i, paddingLeft: depth * 2 + 2, children: [
      Text({ mono: true, dimColor: true, size: 'caption', wrap: 'wrap', children: [r] }),
    ] }))
    const kids = ev.children.slice().reverse().flatMap((c) => line(c, depth + 1))
    const gone = ev.dropped ? [Text({ dimColor: true, size: 'caption', children: [t.dropped(ev.dropped)] })] : []
    return [row, ...raws, ...kids, ...gone]
  }
  const rows = deck.turns.slice().reverse().flatMap((turn, k) => {
    const open = k === 0 || opened.has('turn-' + turn.id)
    const head = [clock(turn.at), turn.text || t.untitled, t.steps(turn.steps)]
    const title = Box({ key: 'turnr-' + turn.id, flexDirection: 'row', gap: 1, children: [
      Text({ dimColor: true, mono: true, children: [head[0]] }),
      Box({ flexGrow: 1, flexShrink: 1, minWidth: 0, children: [
        k === 0 ? Text({ bold: true, wrap: 'truncate-end', children: [head[1]] }) : press('turn-' + turn.id, head[1], undefined, true),
      ] }),
      keep('steps-' + turn.id, [Text({ dimColor: true, children: [head[2]] })]),
    ] })
    if (!open) return [title]
    const all = opened.has('more-' + turn.id)
    const items = turn.items.slice().reverse()
    const shown = all ? items : items.slice(0, SHOWN)
    const rest = items.length - SHOWN
    return [
      title,
      ...shown.flatMap((ev) => line(ev, 0)),
      rest > 0 ? press('more-' + turn.id, all ? t.fewer : t.more(rest), undefined, true) : null,
      turn.dropped ? Text({ dimColor: true, size: 'caption', children: [t.dropped(turn.dropped)] }) : null,
    ].filter(Boolean)
  })
  parts.push(section('s-tl', [label(t.timeline), ...(rows.length ? rows : [Text({ dimColor: true, children: [t.nothing] })])]))

  // 工作量
  const legend = Box({ key: 'legend', flexDirection: 'row', columnGap: 2, rowGap: 'xs', flexWrap: 'wrap', children: [
    ['Opus', wl.opus], ['Sonnet', wl.sonnet], ['Haiku', wl.haiku], ...(wl.other > 0 ? [['Other', wl.other]] : []),
  ].map(([n, v]) => Box({ key: 'lg' + n, flexDirection: 'row', gap: 1, children: [
    Text({ color: familyColor(n), children: ['■'] }), Text({ dimColor: true, children: [n] }), Text({ bold: true, children: [formatTokens(v)] }),
  ] })) })
  const bar = graphic
    ? fluid('wl', workloadSvg(wl, BAR), 'workload', 14)
    : Box({ flexDirection: 'row', children: blockBar([[wl.opus, COLORS.opus], [wl.sonnet, COLORS.sonnet], [wl.haiku, COLORS.haiku], [wl.other, COLORS.mute]].filter(([v]) => v > 0), Math.max(10, Math.min(cols - 2, 48))).map((p, i) => Text({ key: 'b' + i, color: p.color, children: [p.text] })) })
  // 統計卡：寬面板三張並排；窄面板改成一張一列、數字和說明同一行
  const stat = (key, big, small) => Box({
    key, flexDirection: stackStats ? 'row' : 'column', alignItems: stackStats ? 'center' : undefined, gap: stackStats ? 1 : 0,
    flexGrow: 1, flexShrink: 1, minWidth: 0, paddingX: 1, borderStyle: graphic ? 'round' : undefined, borderColor: COLORS.line,
    children: [
      keep(key + '-n', [Text({ bold: true, weight: 'bold', size: graphic ? (stackStats ? 'heading' : 'title') : undefined, children: [big] })]),
      Text({ dimColor: true, size: 'caption', children: [small] }),
    ],
  })
  const stats = [
    stat('st1', wl.total ? Math.round(wl.delegated * 100) + '%' : t.none, t.delegated),
    stat('st2', savedTokens > 0 ? '≈' + formatTokens(savedTokens) : t.none, t.trimmed),
    stat('st3', deck.mainContext ? formatTokens(deck.mainContext) : t.none, t.ctx),
  ]
  parts.push(section('s-work', [label(t.work), bar, legend, Box({ key: 'stats', flexDirection: graphic && !stackStats ? 'row' : 'column', gap: 1, children: stats })]))

  if (subagentSection) parts.push(section('s-sub', subagentSection))

  // 改過的檔案（含用指令改的；抓不全時寫「至少 N 個」），沒有就不顯示
  if (deck.edited.size) {
    const n = deck.edited.size
    const edited = [...deck.edited].slice(-8).map(([p, d]) => Box({ key: 'f-' + p, flexDirection: 'row', gap: 1, children: [
      Text({ mono: true, children: [truncate(base(p), 30)] }),
      d.counted ? Text({ color: COLORS.ok, mono: true, children: ['+' + d.plus] }) : null,
      d.counted && d.minus ? Text({ color: COLORS.bad, mono: true, children: ['−' + d.minus] }) : null,
    ].filter(Boolean) }))
    const readList = showRead ? [...deck.read].slice(-12).map((p) => Text({ key: 'r-' + p, mono: true, dimColor: true, children: [truncate(base(p), 36)] })) : []
    parts.push(section('s-files', [
      label(t.files),
      Text({ dimColor: true, size: 'caption', children: [deck.editedPartial ? t.atLeast(n) : t.edited(n)] }),
      Box({ key: 'f-list', flexDirection: graphic ? 'row' : 'column', flexWrap: 'wrap', ...(graphic ? { columnGap: 3 } : { gap: 1 }), children: edited }),
      deck.read.size ? Box({ flexDirection: 'row', gap: 1, alignItems: 'center', children: [
        Text({ dimColor: true, size: 'caption', children: [`${t.read} ${deck.read.size}`] }),
        ctx.toggleRead ? Button({ key: 'readtoggle', label: showRead ? t.fold : t.expand, onPress: ctx.toggleRead }) : null,
      ].filter(Boolean) }) : null,
      ...readList,
    ].filter(Boolean)))
  }

  // 額度一行：5 小時、每週與各自的重置時間（窄面板整組換行）
  {
    const lim = (deck.quota && deck.quota.limits) || {}
    const win = (key, name, w) => keep('qr-' + key, [
      Text({ dimColor: true, children: [name] }),
      Text({ bold: true, mono: true, color: pctColor(w.pct), children: [Math.round(w.pct) + '%'] }),
      resetLabel(w.resets_at, now, lang) ? Text({ dimColor: true, size: 'caption', children: [t.reset + ' ' + resetLabel(w.resets_at, now, lang)] }) : null,
    ].filter(Boolean))
    const wins = [lim.five_hour ? win('h5', t.h5, lim.five_hour) : null, lim.seven_day ? win('wk', t.wk, lim.seven_day) : null].filter(Boolean)
    parts.push(Box({ key: 'quota', flexDirection: 'row', flexWrap: 'wrap', columnGap: 2, children: [
      keep('q-h', [label(t.quota)]),
      ...(wins.length ? wins : [Text({ dimColor: true, children: [t.noQuota] })]),
    ] }))
  }

  if (footer) parts.push(footer)
  return Box({ flexDirection: 'column', gap: graphic ? 1 : 0, padding: graphic ? 1 : 0, backgroundColor: graphic ? COLORS.bg : undefined, children: parts })
}

export { L as DECK_LABELS }
