/**
 * 统一请求入口。
 * VITE_USE_MOCK=true 时使用 mockApi；改为 false 后走 HTTP 适配器。
 * HTTP 适配器的路径映射来自 src/api/contract.js（前端草案），
 * 联调前必须与开发 B 的正式接口文档逐项核对，不得直接假定线上路径正确。
 *
 * 联调开关（开发 C 改动，详见 backend/docs/github-issue-开发B对齐.md）：
 * - VITE_USE_MOCK=false：全部接口走真实后端（等开发 B 的接口就绪后使用）；
 * - VITE_USE_MOCK=true 且 VITE_USE_MOCK_AI=false：仅生成任务、文档解析、复习队列、
 *   统计看板（开发 C 负责的生成任务/文档解析/复习/统计）走真实后端，登录、知识集、
 *   闪卡管理等仍走前端 mock，用于开发 B 的接口未就绪时单独联调开发 C 的模块；
 * - VITE_AI_SYNC_TIMEOUT_MS：文本/关键词生成是同步调用大模型，超时默认 120 秒；
 *   其他请求沿用默认 30 秒（可用 VITE_REQUEST_TIMEOUT_MS 覆盖）。
 */
import { mockApi } from './mock.js'

const USE_MOCK = import.meta.env?.VITE_USE_MOCK !== 'false'
const USE_REAL_AI = USE_MOCK && import.meta.env?.VITE_USE_MOCK_AI === 'false'
const BASE_URL = import.meta.env?.VITE_API_BASE_URL || 'http://localhost:8000'
const DEFAULT_TIMEOUT_MS = Number(import.meta.env?.VITE_REQUEST_TIMEOUT_MS) || 30000
const AI_SYNC_TIMEOUT_MS = Number(import.meta.env?.VITE_AI_SYNC_TIMEOUT_MS) || 120000

async function request(method, path, body, isForm = false, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const headers = {}
    const token = localStorage.getItem('flashcard_token')
    if (token) headers.Authorization = `Bearer ${token}`
    if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
    const res = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : (isForm ? body : JSON.stringify(body)),
      signal: controller.signal
    })
    if (!res.ok) {
      let message = `请求失败（HTTP ${res.status}）`
      try {
        const data = await res.json()
        if (data?.detail || data?.message) message = data.detail || data.message
      } catch (e) { /* 忽略非 JSON 错误体 */ }
      throw new Error(message)
    }
    if (res.status === 204) return null
    return await res.json()
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('请求超时，请检查网络或后端服务')
    throw e
  } finally {
    clearTimeout(timer)
  }
}

const httpApi = {
  auth: {
    login: (payload) => request('POST', '/api/auth/login', payload),
    register: (payload) => request('POST', '/api/auth/register', payload),
    getProfile: () => request('GET', '/api/auth/profile'),
    updateProfile: (payload) => request('PUT', '/api/auth/profile', payload)
  },
  sets: {
    list: () => request('GET', '/api/knowledge-sets'),
    create: (payload) => request('POST', '/api/knowledge-sets', payload),
    update: (id, payload) => request('PUT', `/api/knowledge-sets/${id}`, payload),
    remove: (id) => request('DELETE', `/api/knowledge-sets/${id}`)
  },
  cards: {
    list: (setId, params = {}) => {
      const q = new URLSearchParams()
      if (params.keyword) q.set('keyword', params.keyword)
      if (params.type) q.set('type', params.type)
      const suffix = q.toString() ? `?${q}` : ''
      return request('GET', `/api/knowledge-sets/${setId}/flashcards${suffix}`)
    },
    create: (setId, payload) => request('POST', `/api/knowledge-sets/${setId}/flashcards`, payload),
    update: (id, payload) => request('PUT', `/api/flashcards/${id}`, payload),
    remove: (id) => request('DELETE', `/api/flashcards/${id}`),
    batchRemove: (ids) => request('POST', '/api/flashcards/batch-delete', { ids })
  },
  generation: {
    createText: (payload) => request('POST', '/api/generation/text', payload, false, AI_SYNC_TIMEOUT_MS),
    createDocument: (payload) => request('POST', '/api/generation/document', payload),
    createKeyword: (payload) => request('POST', '/api/generation/keyword', payload, false, AI_SYNC_TIMEOUT_MS),
    tasks: () => request('GET', '/api/generation/tasks'),
    task: (id) => request('GET', `/api/generation/tasks/${id}`),
    retry: (id) => request('POST', `/api/generation/tasks/${id}/retry`),
    confirm: (id, cards) => request('POST', `/api/generation/tasks/${id}/confirm`, { cards })
  },
  documents: {
    upload: (file) => {
      const form = new FormData()
      form.append('file', file)
      return request('POST', '/api/documents/upload', form, true)
    },
    chapters: (docId) => request('GET', `/api/documents/${docId}/chunks`),
    list: () => request('GET', '/api/documents')
  },
  review: {
    dailyQueue: () => request('GET', '/api/review/daily'),
    submitRating: (cardId, rating) => request('POST', `/api/review/${cardId}/rating`, { rating }),
    wrongQueue: () => request('GET', '/api/review/wrong'),
    regenerateChapter: (payload) => request('POST', '/api/review/regenerate-chapter', payload)
  },
  stats: {
    dashboard: () => request('GET', '/api/stats/dashboard')
  },
  share: {
    create: (setId) => request('POST', `/api/knowledge-sets/${setId}/share`),
    export: (setId) => request('GET', `/api/knowledge-sets/${setId}/export`)
  }
}

// 开发 C 负责的模块；混合联调时只把这些模块切到真实后端，其余仍用前端 mock
const AI_MODULES = ['generation', 'documents', 'review', 'stats']

function realAiApi() {
  const merged = { ...mockApi }
  for (const name of AI_MODULES) merged[name] = httpApi[name]
  return merged
}

export const api = USE_MOCK ? (USE_REAL_AI ? realAiApi() : mockApi) : httpApi
export const isMockMode = USE_MOCK
// 是否正在使用真实后端（含混合联调模式下仅 AI 模块走真实后端的情况）
export const isRealAiMode = USE_MOCK ? USE_REAL_AI : true
