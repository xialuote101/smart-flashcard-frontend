import { describe, expect, it } from 'vitest'
import {
  buildQuizQueue,
  expectedChoice,
  gradeChoice,
  judgeOptions,
  summarizeQuiz
} from './quiz.js'

describe('测验判分纯函数', () => {
  it('单选题渲染选项并按标准答案判分', () => {
    const card = { type: 'single', question: '哪项不属于敏捷实践？', answer: '冻结详细设计', options: ['每日站会', '冻结详细设计'] }
    expect(judgeOptions(card)).toEqual(['每日站会', '冻结详细设计'])
    expect(expectedChoice(card)).toBe('冻结详细设计')
    expect(gradeChoice(card, '冻结详细设计')).toBe(true)
    expect(gradeChoice(card, '每日站会')).toBe(false)
    expect(gradeChoice(card, '')).toBe(false)
  })

  it('判断题固定正确/错误两个选项并解析答案前缀', () => {
    const wrong = { type: 'judge', question: '黑盒测试需了解代码结构', answer: '错误。黑盒只看输入输出' }
    const right = { type: 'judge', question: 'SM-2 依据自评调整间隔', answer: '正确。按评分更新 EF 与间隔' }
    expect(judgeOptions(wrong)).toEqual(['正确', '错误'])
    expect(expectedChoice(wrong)).toBe('错误')
    expect(expectedChoice(right)).toBe('正确')
    expect(gradeChoice(wrong, '错误')).toBe(true)
    expect(gradeChoice(wrong, '正确')).toBe(false)
    expect(gradeChoice(right, '正确')).toBe(true)
  })

  it('问答闪卡没有客观选项', () => {
    const card = { type: 'qa', question: '软件工程定义？', answer: '工程化方法开发维护软件' }
    expect(judgeOptions(card)).toEqual([])
  })

  it('组卷按知识集、题型与数量过滤', () => {
    const cards = [
      { id: 1, setId: 1, type: 'qa', question: 'Q1', answer: 'A1' },
      { id: 2, setId: 1, type: 'single', question: 'Q2', answer: 'A2' },
      { id: 3, setId: 2, type: 'qa', question: 'Q3', answer: 'A3' },
      { id: 4, setId: 1, type: 'qa', question: '', answer: 'A4' }
    ]
    expect(buildQuizQueue(cards, { setId: 1, type: 'qa', count: 5 })).toHaveLength(1)
    expect(buildQuizQueue(cards, { count: 2 })).toHaveLength(2)
    expect(buildQuizQueue(cards, { type: 'single', count: 10 })).toHaveLength(1)
  })

  it('汇总正确率与错题列表', () => {
    const c1 = { id: 1 }, c2 = { id: 2 }, c3 = { id: 3 }
    const summary = summarizeQuiz([
      { card: c1, correct: true },
      { card: c2, correct: false },
      { card: c3, correct: true }
    ])
    expect(summary).toMatchObject({ total: 3, correct: 2, wrong: 1, accuracy: 67 })
    expect(summary.wrongCards).toEqual([c2])
    expect(summarizeQuiz([])).toMatchObject({ total: 0, correct: 0, accuracy: 0 })
  })
})
