import { CARD_TYPES, DIFFICULTIES, RATINGS } from '../api/contract.js'

export const MAX_UPLOAD_SIZE = 20 * 1024 * 1024
export const ALLOWED_EXTENSIONS = ['pdf', 'docx', 'txt']

export function isBlank(value) {
  return value === undefined || value === null || String(value).trim() === ''
}

export function validateLogin(form) {
  const errors = {}
  if (isBlank(form?.username)) errors.username = '请输入用户名'
  if (isBlank(form?.password)) errors.password = '请输入密码'
  return errors
}

export function validateRegister(form) {
  const errors = validateLogin(form)
  if (!isBlank(form?.username) && !/^[a-zA-Z0-9_]{3,20}$/.test(form.username.trim())) {
    errors.username = '用户名需为 3–20 位字母、数字或下划线'
  }
  if (!isBlank(form?.password) && (form.password.length < 6 || form.password.length > 32)) {
    errors.password = '密码长度需为 6–32 位'
  }
  if (form?.confirmPassword !== form?.password) {
    errors.confirmPassword = '两次输入的密码不一致'
  }
  return errors
}

export function validateProfile(form) {
  const errors = {}
  if (!isBlank(form?.nickname) && form.nickname.trim().length > 20) {
    errors.nickname = '昵称不超过 20 个字符'
  }
  if (!isBlank(form?.email) && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
    errors.email = '邮箱格式不正确'
  }
  return errors
}

export function validateKnowledgeSet(form) {
  const errors = {}
  if (isBlank(form?.name)) errors.name = '请输入知识集名称'
  else if (form.name.trim().length > 40) errors.name = '知识集名称不超过 40 个字符'
  if (!isBlank(form?.description) && form.description.trim().length > 300) {
    errors.description = '描述不超过 300 个字符'
  }
  if (Array.isArray(form?.tags) && form.tags.length > 8) {
    errors.tags = '标签最多 8 个'
  }
  return errors
}

export function validateCount(count, min = 1, max = 50) {
  const n = Number(count)
  if (!Number.isInteger(n) || n < min || n > max) {
    return `生成数量需为 ${min}–${max} 之间的整数`
  }
  return ''
}

export function validateTextGenParams(params) {
  const errors = {}
  if (isBlank(params?.text)) errors.text = '请粘贴 PPT 文字、复习提纲或笔记'
  else if (String(params.text).trim().length < 10) errors.text = '文本至少 10 个字符'
  const countError = validateCount(params?.count)
  if (countError) errors.count = countError
  if (!CARD_TYPES.includes(params?.type)) errors.type = '请选择有效的题型'
  return errors
}

export function validateKeywordGenParams(params) {
  const errors = {}
  if (isBlank(params?.keyword)) errors.keyword = '请输入学科关键词'
  else if (String(params.keyword).trim().length > 50) errors.keyword = '关键词不超过 50 个字符'
  const countError = validateCount(params?.count)
  if (countError) errors.count = countError
  if (!CARD_TYPES.includes(params?.type)) errors.type = '请选择有效的题型'
  if (!DIFFICULTIES.includes(params?.difficulty)) errors.difficulty = '请选择有效的难度'
  return errors
}

export function validateDocumentSelection(params) {
  const errors = {}
  if (isBlank(params?.docId)) errors.docId = '请先上传并选定文档'
  if (!['whole', 'chapters'].includes(params?.scope)) errors.scope = '请选择整本书或指定章节'
  if (params?.scope === 'chapters' && (!Array.isArray(params?.chapterIds) || params.chapterIds.length === 0)) {
    errors.chapterIds = '请至少选择一个章节'
  }
  const countError = validateCount(params?.count, 1, 100)
  if (countError) errors.count = countError
  return errors
}

export function validateUploadFile(file) {
  if (!file) return { valid: false, error: '请选择文件' }
  const name = String(file.name || '')
  const ext = name.includes('.') ? name.split('.').pop().toLowerCase() : ''
  if (!ALLOWED_EXTENSIONS.includes(ext)) {
    return { valid: false, error: '仅支持 PDF、Word（docx）与 TXT 文字型文件' }
  }
  if (Number(file.size) > MAX_UPLOAD_SIZE) {
    return { valid: false, error: '文件大小不能超过 20 MB' }
  }
  if (Number(file.size) === 0) {
    return { valid: false, error: '文件内容为空' }
  }
  return { valid: true, error: '' }
}

export function validateFlashcard(card) {
  const errors = {}
  if (isBlank(card?.question)) errors.question = '请输入问题（正面）'
  if (isBlank(card?.answer)) errors.answer = '请输入答案（背面）'
  if (!CARD_TYPES.includes(card?.type)) errors.type = '请选择有效的题型'
  if (card?.type === 'single' && (!Array.isArray(card.options) || card.options.length < 2)) {
    errors.options = '单选题至少需要 2 个选项'
  }
  if (card?.source && typeof card.source === 'object' && !isBlank(card.source.docName) && isBlank(card.source.chapter)) {
    errors.source = '文档来源闪卡需标注章节'
  }
  return errors
}

export function validateRating(rating) {
  return RATINGS.includes(rating)
}

/** 解析大模型返回的严格 JSON 数组，逐张校验字段 */
export function parseGeneratedJson(text) {
  let data
  try {
    data = JSON.parse(String(text || ''))
  } catch (e) {
    return { ok: false, cards: [], errors: ['返回内容不是合法 JSON：' + e.message] }
  }
  if (!Array.isArray(data)) {
    return { ok: false, cards: [], errors: ['返回内容必须是 JSON 数组'] }
  }
  if (data.length === 0) {
    return { ok: false, cards: [], errors: ['未生成任何闪卡'] }
  }
  const errors = []
  const cards = []
  data.forEach((item, index) => {
    // 设计文档 Prompt 示例中 source 为字符串；文档导入时 source 为 { docName, chapter, excerpt }
    const normalized = { ...item, type: item?.type || 'qa' }
    if (typeof normalized.source === 'string') {
      normalized.source = normalized.source.trim() ? { excerpt: normalized.source.trim() } : null
    }
    const errs = validateFlashcard(normalized)
    const detail = Object.values(errs).join('；')
    if (detail) errors.push(`第 ${index + 1} 张卡：${detail}`)
    else cards.push(normalized)
  })
  return { ok: errors.length === 0, cards, errors }
}
