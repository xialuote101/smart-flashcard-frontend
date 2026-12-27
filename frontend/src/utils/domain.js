export const TASK_STATUS_META = {
  queued: { label: '排队', type: 'info' },
  generating: { label: '生成中', type: 'primary' },
  partial: { label: '部分成功', type: 'warning' },
  completed: { label: '完成', type: 'success' },
  failed: { label: '失败', type: 'danger' }
}

export const RATING_META = {
  forgot: { label: '忘记', hint: '间隔重置，重复次数归零', type: 'danger' },
  vague: { label: '模糊', hint: '低分，进入强化队列', type: 'warning' },
  remember: { label: '记得', hint: '按记忆曲线拉长间隔', type: 'primary' },
  easy: { label: '简单', hint: '大幅拉长间隔', type: 'success' }
}

export const CARD_TYPE_META = {
  qa: { label: '问答闪卡' },
  single: { label: '单选题' },
  judge: { label: '判断题' }
}

export const SOURCE_TYPE_META = {
  text: { label: '文本粘贴' },
  document: { label: '文档 / 整书' },
  keyword: { label: '关键词检索' }
}

export const DIFFICULTY_META = {
  easy: { label: '基础' },
  medium: { label: '进阶' },
  hard: { label: '挑战' }
}

export function formatDate(value) {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function isDueToday(card, today = new Date()) {
  if (!card?.nextReviewTime) return true
  const due = new Date(card.nextReviewTime)
  if (Number.isNaN(due.getTime())) return true
  const day = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  due.setHours(0, 0, 0, 0)
  return due <= day
}

export function masteryLabel(score) {
  const n = Number(score) || 0
  if (n >= 85) return '已掌握'
  if (n >= 60) return '巩固中'
  return '需强化'
}

export function ratingIsLow(rating) {
  return rating === 'forgot' || rating === 'vague'
}
