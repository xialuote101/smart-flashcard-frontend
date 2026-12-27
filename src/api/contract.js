/**
 * 接口契约（前端侧约定，需与开发 B 的正式接口文档逐项核对后调整）
 * 依据《基于大模型与间隔重复的智能闪卡学习系统》设计文档的实体与业务流程定义，
 * 此处不是已确认的线上接口地址。
 */

export const SOURCE_TYPES = ['text', 'document', 'keyword']
export const TASK_STATUSES = ['queued', 'generating', 'partial', 'completed', 'failed']
export const CARD_TYPES = ['qa', 'single', 'judge']
export const DIFFICULTIES = ['easy', 'medium', 'hard']
export const RATINGS = ['forgot', 'vague', 'remember', 'easy']
export const ROLES = ['student', 'admin']

/** 与开发 B 对齐用的接口清单 */
export const API_ENDPOINTS = {
  auth: {
    login: 'POST /api/auth/login',
    register: 'POST /api/auth/register',
    profile: 'GET /api/auth/profile',
    updateProfile: 'PUT /api/auth/profile'
  },
  knowledgeSets: {
    list: 'GET /api/knowledge-sets',
    create: 'POST /api/knowledge-sets',
    update: 'PUT /api/knowledge-sets/:id',
    remove: 'DELETE /api/knowledge-sets/:id'
  },
  flashcards: {
    list: 'GET /api/knowledge-sets/:id/flashcards',
    create: 'POST /api/knowledge-sets/:id/flashcards',
    update: 'PUT /api/flashcards/:id',
    remove: 'DELETE /api/flashcards/:id',
    batchRemove: 'POST /api/flashcards/batch-delete'
  },
  generation: {
    text: 'POST /api/generation/text',
    document: 'POST /api/generation/document',
    keyword: 'POST /api/generation/keyword',
    tasks: 'GET /api/generation/tasks',
    task: 'GET /api/generation/tasks/:id',
    retry: 'POST /api/generation/tasks/:id/retry',
    confirm: 'POST /api/generation/tasks/:id/confirm'
  },
  documents: {
    upload: 'POST /api/documents/upload',
    chapters: 'GET /api/documents/:id/chunks'
  },
  review: {
    dailyQueue: 'GET /api/review/daily',
    submitRating: 'POST /api/review/:cardId/rating',
    wrongQueue: 'GET /api/review/wrong',
    regenerateChapter: 'POST /api/review/regenerate-chapter'
  },
  stats: {
    dashboard: 'GET /api/stats/dashboard'
  },
  share: {
    create: 'POST /api/knowledge-sets/:id/share',
    export: 'GET /api/knowledge-sets/:id/export'
  }
}

/** 闪卡字段契约（含出处与 SM-2 复习字段，算法由开发 C 提供） */
export const FLASHCARD_FIELDS = {
  id: 'number',
  setId: 'number',
  question: 'string',
  answer: 'string',
  type: 'qa | single | judge',
  options: 'string[]（单选/判断可选）',
  explanation: 'string（解析）',
  source: 'string（大模型 JSON 示例的出处描述）或 { docName, chapter, excerpt }（文档来源闪卡需含文档名与章节）',
  ef: 'number（难度因子，由后端维护）',
  interval: 'number（复习间隔天数，由后端维护）',
  repetitions: 'number（重复次数，由后端维护）',
  nextReviewTime: 'string（下次复习时间，由后端维护）'
}
