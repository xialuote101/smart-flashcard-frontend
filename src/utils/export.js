import { CARD_TYPE_META, formatDate } from './domain.js'

export function flattenCard(card) {
  return {
    题号: card.id ?? '',
    问题: card.question || '',
    答案: card.answer || '',
    题型: CARD_TYPE_META[card.type]?.label || card.type || '',
    选项: Array.isArray(card.options) ? card.options.join(' / ') : '',
    解析: card.explanation || '',
    出处文档: card.source?.docName || '',
    出处章节: card.source?.chapter || '',
    原文片段摘要: card.source?.excerpt || '',
    难度因子EF: card.ef ?? '',
    复习间隔天数: card.interval ?? '',
    重复次数: card.repetitions ?? '',
    下次复习时间: formatDate(card.nextReviewTime)
  }
}

/** 防止 CSV 单元格被 Excel 当作公式执行 */
export function escapeCsvCell(value) {
  const text = String(value ?? '')
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
  return `"${safe.replace(/"/g, '""')}"`
}

export function toCsv(rows) {
  if (!rows || rows.length === 0) return ''
  const headers = Object.keys(rows[0])
  const lines = [headers.map(escapeCsvCell).join(',')]
  for (const row of rows) {
    lines.push(headers.map((h) => escapeCsvCell(row[h])).join(','))
  }
  // UTF-8 BOM 保证 Excel 正确识别中文
  return '\uFEFF' + lines.join('\r\n')
}

export function downloadText(filename, content, mime) {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export function exportJson(cards, setName = 'flashcards') {
  downloadText(`${setName}.json`, JSON.stringify(cards, null, 2), 'application/json;charset=utf-8')
}

export function exportExcelCsv(cards, setName = 'flashcards') {
  downloadText(`${setName}.csv`, toCsv(cards.map(flattenCard)), 'text/csv;charset=utf-8')
}
