import { describe, it, expect } from 'vitest'
import { resolveRunMode } from './runMode.js'

describe('运行状态标识', () => {
  it('全部走真实后端时显示已连接后端且不显示对齐提示', () => {
    const mode = resolveRunMode(false, true)
    expect(mode.badge).toBe('已连接后端')
    expect(mode.badgeType).toBe('success')
    expect(mode.alignHint).toBe('')
    expect(mode.hybrid).toBe(false)
  })

  it('混合联调时明确标出 AI 模块已联调，其余仍待对齐', () => {
    const mode = resolveRunMode(true, true)
    expect(mode.badge).toBe('AI 模块已联调')
    expect(mode.badgeType).toBe('warning')
    expect(mode.hybrid).toBe(true)
    expect(mode.alignHint).toContain('开发 B')
    expect(mode.hint).toContain('登录、知识集与闪卡管理仍为演示数据')
  })

  it('纯 mock 模式显示本地演示数据', () => {
    const mode = resolveRunMode(true, false)
    expect(mode.badge).toBe('本地演示数据')
    expect(mode.hybrid).toBe(false)
    expect(mode.alignHint).toBe('接口待与开发 B 对齐')
  })

  it('isMockMode=false 时忽略 isRealAiMode 的取值', () => {
    expect(resolveRunMode(false, false)).toEqual(resolveRunMode(false, true))
  })
})
