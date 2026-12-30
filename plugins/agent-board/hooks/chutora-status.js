// 駕駛艙讀 chutora 開關狀態（面板只在守門關閉時提示）的純函式：不碰 $，方便單獨測試。
// 讀值規則與 plugins/chutora/skills/chutora/chutora.py 的 get_mode／TOGGLES／toggle_state 完全一致。

export const MODES = ['economy', 'balanced', 'quality']

// 開關：[子指令, 設定檔名, 環境變數, 中文名, 英文名]（順序即顯示順序）
export const TOGGLE_DEFS = [
  ['trim', 'trim', 'CHUTORA_TRIM', '瘦身', 'trim'],
  ['dedup', 'dedup', 'CHUTORA_DEDUP', '去重', 'dedup'],
  ['mcp-trim', 'mcp-trim', 'CHUTORA_MCP_TRIM', 'MCP 瘦身', 'mcp-trim'],
  ['guard', 'guard', 'CHUTORA_GUARD', '守門', 'guard'],
  ['observe', 'observe', 'CHUTORA_OBSERVE', '觀察紀錄', 'observe'],
]

// 模式檔內容去掉非 a-z 字元後是三種之一，否則 balanced
export function parseMode(text) {
  const m = String(text == null ? '' : text).trim().replace(/[^a-z]/g, '')
  return MODES.includes(m) ? m : 'balanced'
}

// 環境變數去空白後等於 "0" → 關；否則設定檔內容去空白、轉小寫等於 "off" → 關；其餘開
export function toggleOn(envValue, fileText) {
  if (String(envValue == null ? '' : envValue).trim() === '0') return false
  return String(fileText == null ? '' : fileText).trim().toLowerCase() !== 'off'
}

// input: { installed, modeText, env: { 子指令: 環境變數值 }, files: { 子指令: 檔案內容 }, lang }
// 沒裝 chutora 時回傳 null（整區不顯示）
export function buildStatus(input) {
  if (!input || !input.installed) return null
  const env = input.env || {}
  const files = input.files || {}
  const toggles = {}
  for (const [name] of TOGGLE_DEFS) toggles[name] = toggleOn(env[name], files[name])
  return { mode: parseMode(input.modeText), lang: input.lang === 'en' ? 'en' : 'zh', toggles }
}
