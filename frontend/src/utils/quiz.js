/** 测验判分与组卷纯函数（不调用后端 SM-2 评分，测验仅作自检） */

export function normalizeChoice(value) {
  return String(value ?? '').trim().toLowerCase().replace(/\s+/g, '')
}

/** 客观题候选选项：单选题取 options，判断题固定为「正确/错误」 */
export function judgeOptions(card) {
  if (card?.type === 'single' && Array.isArray(card.options) && card.options.length > 0) {
    return card.options
  }
  if (card?.type === 'judge') return ['正确', '错误']
  return []
}

/** 客观题标准答案：判断题按答案是否以「错误」开头判定 */
export function expectedChoice(card) {
  if (card?.type === 'judge') {
    return /^错误/.test(String(card?.answer || '')) ? '错误' : '正确'
  }
  return String(card?.answer || '').trim()
}

/** 客观题判分 */
export function gradeChoice(card, selected) {
  if (!selected) return false
  return normalizeChoice(selected) === normalizeChoice(expectedChoice(card))
}

/** 按知识集、题型、数量组卷 */
export function buildQuizQueue(cards, { setId = null, type = 'all', count = 10 } = {}) {
  const list = Array.isArray(cards) ? cards : []
  const filtered = list.filter((c) => {
    if (setId != null && c.setId !== setId) return false
    if (type && type !== 'all' && c.type !== type) return false
    return Boolean(c.question && c.answer)
  })
  const limit = Math.max(1, Number(count) || 10)
  return filtered.slice(0, limit)
}

/** 汇总测验结果 */
export function summarizeQuiz(results) {
  const items = Array.isArray(results) ? results : []
  const correct = items.filter((r) => r.correct).length
  const total = items.length
  return {
    total,
    correct,
    wrong: total - correct,
    accuracy: total === 0 ? 0 : Math.round((correct / total) * 100),
    wrongCards: items.filter((r) => !r.correct).map((r) => r.card)
  }
}
