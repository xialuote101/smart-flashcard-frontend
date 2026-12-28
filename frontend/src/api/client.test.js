import { describe, it, expect, vi, afterEach } from 'vitest'

/** 让 stub 的 fetch 一直挂起，只在 signal 中止时以 AbortError 拒绝（与真实 fetch 行为一致） */
function hangingFetch() {
  return vi.fn((_url, options) => new Promise((_resolve, reject) => {
    options?.signal?.addEventListener('abort', () => {
      const err = new Error('The operation was aborted.')
      err.name = 'AbortError'
      reject(err)
    })
  }))
}

async function loadClient(env = {}) {
  vi.resetModules()
  vi.unstubAllEnvs()
  for (const [key, value] of Object.entries(env)) vi.stubEnv(key, value)
  return import('./client.js')
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

describe('client 联调开关（开发 C 改动）', () => {
  it('默认（未开启 VITE_USE_MOCK=false / VITE_USE_MOCK_AI=false）保持纯 mock 行为', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    const { api, isMockMode, isRealAiMode } = await loadClient({ VITE_USE_MOCK: '', VITE_USE_MOCK_AI: '' })
    expect(isMockMode).toBe(true)
    expect(isRealAiMode).toBe(false)
    const sets = await api.sets.list()
    expect(Array.isArray(sets)).toBe(true)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('VITE_USE_MOCK_AI=false 时仅 AI 相关模块走真实后端', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => [] }))
    vi.stubGlobal('fetch', fetchMock)
    const { api, isMockMode, isRealAiMode } = await loadClient({
      VITE_USE_MOCK: 'true',
      VITE_USE_MOCK_AI: 'false',
      VITE_API_BASE_URL: 'http://ai.test'
    })
    expect(isMockMode).toBe(true)
    expect(isRealAiMode).toBe(true)
    await api.sets.list()
    expect(fetchMock).not.toHaveBeenCalled()
    await api.generation.tasks()
    await api.stats.dashboard()
    await api.review.dailyQueue()
    await api.documents.list()
    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      'http://ai.test/api/generation/tasks',
      'http://ai.test/api/stats/dashboard',
      'http://ai.test/api/review/daily',
      'http://ai.test/api/documents'
    ])
  })

  it('VITE_USE_MOCK=false 时全部接口走真实后端', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, status: 200, json: async () => [] }))
    vi.stubGlobal('fetch', fetchMock)
    const { api, isMockMode, isRealAiMode } = await loadClient({
      VITE_USE_MOCK: 'false',
      VITE_API_BASE_URL: 'http://api.test'
    })
    expect(isMockMode).toBe(false)
    expect(isRealAiMode).toBe(true)
    await api.sets.list()
    await api.generation.tasks()
    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
      'http://api.test/api/knowledge-sets',
      'http://api.test/api/generation/tasks'
    ])
  })

  it('文本/关键词生成使用 120 秒超时，其余请求保持 30 秒', async () => {
    vi.useFakeTimers()
    const fetchMock = hangingFetch()
    vi.stubGlobal('fetch', fetchMock)
    const { api } = await loadClient({ VITE_USE_MOCK: 'false' })

    const textResult = api.generation
      .createText({ setId: 1, text: '很久才能返回的测试文本，长度需要超过十个字', count: 1, type: 'qa' })
      .catch((e) => e)
    const keywordResult = api.generation
      .createKeyword({ setId: 1, keyword: '软件工程', count: 1, type: 'qa', difficulty: 'medium' })
      .catch((e) => e)
    const normalResult = api.generation.tasks().catch((e) => e)

    await vi.advanceTimersByTimeAsync(30000)
    expect((await normalResult).message).toBe('请求超时，请检查网络或后端服务')

    // 两个同步生成请求在 30 秒时还没有超时
    let settled = false
    Promise.all([textResult, keywordResult]).then(() => { settled = true })
    await vi.advanceTimersByTimeAsync(0)
    expect(settled).toBe(false)

    await vi.advanceTimersByTimeAsync(90000)
    const [textError, keywordError] = await Promise.all([textResult, keywordResult])
    expect(textError.message).toBe('请求超时，请检查网络或后端服务')
    expect(keywordError.message).toBe('请求超时，请检查网络或后端服务')
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })
})
