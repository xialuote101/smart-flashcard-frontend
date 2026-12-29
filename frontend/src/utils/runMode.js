/**
 * 运行状态标识（纯函数，供顶栏与侧栏展示）。
 * 数据来源为 src/api/client.js 导出的 isMockMode 与 isRealAiMode：
 * - isMockMode=false：全部接口走真实后端；
 * - isMockMode=true 且 isRealAiMode=true：混合联调，仅生成/文档/复习/统计走真实后端；
 * - 其余：纯本地演示数据。
 */
export function resolveRunMode(isMockMode, isRealAiMode) {
  if (!isMockMode) {
    return {
      badge: '已连接后端',
      badgeType: 'success',
      hint: '',
      alignHint: '',
      hybrid: false
    }
  }
  if (isRealAiMode) {
    return {
      badge: 'AI 模块已联调',
      badgeType: 'warning',
      hint: '生成 / 文档 / 复习 / 统计已连真实后端，登录、知识集与闪卡管理仍为演示数据',
      alignHint: 'AI 模块已联调 · 其余待与开发 B 对齐',
      hybrid: true
    }
  }
  return {
    badge: '本地演示数据',
    badgeType: 'warning',
    hint: '当前使用本地模拟数据，接口待与开发 B 对齐',
    alignHint: '接口待与开发 B 对齐',
    hybrid: false
  }
}
