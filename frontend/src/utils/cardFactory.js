/** 闪卡构造纯函数：统一生成问答、单选、判断三种题型，保证选项与答案一致 */

const FALLBACK_DISTRACTORS = [
  '仅依靠人工经验，无需工程化方法',
  '所有阶段必须一次性完成，不允许迭代',
  '只在项目结束后进行一次测试',
  '文档越简略越好，不需要记录设计决策',
  '时间复杂度恒为 O(1)',
  '数据结构的选择不影响算法效率'
]

export function normalizeCardType(type) {
  return ['qa', 'single', 'judge'].includes(type) ? type : 'qa'
}

/** 构造选择题选项：题干答案必在选项中，干扰项去重且确定性排序 */
export function buildChoiceOptions(answer, distractors = [], type = 'single') {
  if (type === 'judge') return ['正确', '错误']
  const correct = String(answer ?? '').trim()
  const candidates = [...distractors, ...FALLBACK_DISTRACTORS]
    .map((d) => String(d ?? '').trim())
    .filter((d) => d && d !== correct)
  const picked = []
  for (const item of candidates) {
    if (picked.length >= 3) break
    if (!picked.includes(item)) picked.push(item)
  }
  const options = [correct, ...picked]
  const insertAt = correct.length % options.length
  const head = options.slice(0, insertAt)
  const tail = options.slice(insertAt)
  const ordered = [...tail, ...head]
  // 选项去掉过长文本，避免卡片按钮溢出
  return ordered.map((o) => (o.length > 42 ? `${o.slice(0, 42)}…` : o))
}

/**
 * 构造一张生成闪卡
 * @param {object} params
 * @param {'qa'|'single'|'judge'} params.type 题型
 * @param {string} params.question 题面
 * @param {string} params.answer 答案（客观题须为选项文本或「正确/错误」开头）
 * @param {string[]} [params.optionPool] 干扰项候选池
 * @param {string} [params.explanation] 解析
 * @param {object|null} [params.source] 文档出处
 */
export function buildGeneratedCard({ type, question, answer, optionPool = [], explanation = '', source = null, ...rest }) {
  const normalized = normalizeCardType(type)
  const q = String(question ?? '').trim()
  const a = String(answer ?? '').trim()
  const card = {
    id: 0,
    type: normalized,
    question: q,
    answer: a,
    explanation,
    source,
    ...rest
  }
  if (normalized === 'single') {
    card.options = buildChoiceOptions(a, optionPool, 'single')
    // 答案文本若被截断，同步为展示选项中的对应文本
    const matched = card.options.find((o) => o === a || a.startsWith(o.replace(/…$/, '')))
    if (matched) card.answer = matched
  } else if (normalized === 'judge') {
    card.options = buildChoiceOptions(a, [], 'judge')
    if (!/^错误/.test(a)) card.answer = `正确。${a}`
  }
  return card
}
