import { describe, expect, it } from 'vitest'
import { escapeCsvCell, flattenCard, toCsv } from './export.js'
import { isDueToday, masteryLabel, ratingIsLow } from './domain.js'

describe('导出工具', () => {
  const card = {
    id: 1, question: '软件工程定义？', answer: '工程化方法开发软件', type: 'qa',
    explanation: '重点', source: { docName: '导论.pdf', chapter: '第1章', excerpt: '原文片段' },
    ef: 2.5, interval: 6, repetitions: 2, nextReviewTime: '2026-12-25T00:00:00.000Z'
  }

  it('展平卡片包含字段与出处', () => {
    const row = flattenCard(card)
    expect(row['问题']).toBe('软件工程定义？')
    expect(row['出处文档']).toBe('导论.pdf')
    expect(row['出处章节']).toBe('第1章')
    expect(row['难度因子EF']).toBe(2.5)
  })

  it('CSV 转义防公式注入并转义引号', () => {
    expect(escapeCsvCell('=1+1')).toBe('"\'=1+1"')
    expect(escapeCsvCell('含"引号"')).toBe('"含""引号"""')
    expect(escapeCsvCell('普通文本')).toBe('"普通文本"')
  })

  it('CSV 含 UTF-8 BOM 与表头', () => {
    const csv = toCsv([flattenCard(card)])
    expect(csv.startsWith('\uFEFF')).toBe(true)
    expect(csv).toContain('问题')
    expect(csv).toContain('软件工程定义？')
    expect(toCsv([])).toBe('')
  })
})

describe('状态与展示映射', () => {
  it('待复习判断基于 nextReviewTime 与当天日期', () => {
    const today = new Date(2026, 11, 25)
    expect(isDueToday({ nextReviewTime: '2026-12-24' }, today)).toBe(true)
    expect(isDueToday({ nextReviewTime: '2026-12-25' }, today)).toBe(true)
    expect(isDueToday({ nextReviewTime: '2026-12-26' }, today)).toBe(false)
    expect(isDueToday({}, today)).toBe(true)
  })

  it('掌握度分级与低分判定', () => {
    expect(masteryLabel(90)).toBe('已掌握')
    expect(masteryLabel(70)).toBe('巩固中')
    expect(masteryLabel(30)).toBe('需强化')
    expect(ratingIsLow('forgot')).toBe(true)
    expect(ratingIsLow('vague')).toBe(true)
    expect(ratingIsLow('remember')).toBe(false)
    expect(ratingIsLow('easy')).toBe(false)
  })
})
