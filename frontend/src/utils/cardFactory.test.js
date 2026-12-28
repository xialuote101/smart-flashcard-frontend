import { describe, expect, it } from 'vitest'
import { buildChoiceOptions, buildGeneratedCard, normalizeCardType } from './cardFactory.js'
import { expectedChoice, gradeChoice, judgeOptions } from './quiz.js'

describe('cardFactory', () => {
  it('只接受三种合法题型，非法值回退问答闪卡', () => {
    expect(normalizeCardType('single')).toBe('single')
    expect(normalizeCardType('judge')).toBe('judge')
    expect(normalizeCardType('qa')).toBe('qa')
    expect(normalizeCardType('unknown')).toBe('qa')
  })

  it('判断题固定两个选项且判分与答案前缀一致', () => {
    const opts = buildChoiceOptions('任意内容', [], 'judge')
    expect(opts).toEqual(['正确', '错误'])
    const wrong = buildGeneratedCard({ type: 'judge', question: '判断', answer: '错误。不符合要求' })
    expect(expectedChoice(wrong)).toBe('错误')
    expect(gradeChoice(wrong, '错误')).toBe(true)
    expect(gradeChoice(wrong, '正确')).toBe(false)
  })

  it('单选题生成四个不重复选项且包含正确答案', () => {
    const card = buildGeneratedCard({
      type: 'single',
      question: '下列说法正确的是？',
      answer: '需求规格说明书是需求分析的产物',
      optionPool: ['详细设计说明书', '测试报告', '项目结算单', '需求规格说明书是需求分析的产物']
    })
    expect(judgeOptions(card)).toHaveLength(4)
    expect(new Set(card.options).size).toBe(4)
    expect(card.options).toContain(card.answer)
    expect(gradeChoice(card, card.answer)).toBe(true)
    expect(gradeChoice(card, card.options.find((o) => o !== card.answer))).toBe(false)
  })

  it('干扰项不足时用默认库补齐到四个选项', () => {
    const opts = buildChoiceOptions('唯一正确项', [], 'single')
    expect(opts).toHaveLength(4)
    expect(opts).toContain('唯一正确项')
    expect(new Set(opts).size).toBe(4)
  })

  it('问答闪卡不带选项', () => {
    const card = buildGeneratedCard({ type: 'qa', question: '什么是软件工程？', answer: '工程化方法开发软件' })
    expect(card.options).toBeUndefined()
    expect(judgeOptions(card)).toEqual([])
  })
})
