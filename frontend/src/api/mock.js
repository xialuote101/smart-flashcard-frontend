/**
 * 本地模拟数据适配器（VITE_USE_MOCK=true 时启用）
 * 仅用于前端独立演示与联调前自测；数据保存在浏览器 localStorage。
 * 生成的闪卡为本地规则/预置演示数据，不代表真实大模型返回结果。
 */
import { ratingIsLow } from '../utils/domain.js'
import { validateUploadFile } from '../utils/validators.js'
import { buildGeneratedCard, normalizeCardType } from '../utils/cardFactory.js'

const STORAGE_KEY = 'smart-flashcard-mock-v2'

function daysFromNow(days) {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toISOString()
}

function seed() {
  const cards = [
    {
      id: 1, setId: 1, type: 'single',
      question: '下列关于软件工程的说法，哪一项是正确的？',
      answer: '应用工程化方法、技术与工具来开发、运行和维护软件',
      options: ['软件工程只关注编写代码，不涉及维护', '应用工程化方法、技术与工具来开发、运行和维护软件', '软件工程的目标是无限增加功能而不考虑成本', '软件工程无需度量与规范，全靠个人经验'],
      explanation: '强调工程化方法与质量、成本、进度的平衡。',
      source: { docName: '软件工程导论.pdf', chapter: '第1章 软件工程概述', excerpt: '软件工程是将系统化、规范化、可度量的方法应用于软件的开发、运行和维护。' },
      ef: 2.5, interval: 6, repetitions: 2, nextReviewTime: daysFromNow(-1), mastery: 78, isWrong: false
    },
    {
      id: 2, setId: 1, type: 'judge',
      question: '瀑布模型允许各阶段随意回退，且不要求阶段间产出文档。',
      answer: '错误。瀑布模型强调阶段顺序推进，每个阶段有明确的里程碑与文档产出。',
      options: ['正确', '错误'],
      explanation: '顺序性与文档驱动是瀑布模型的典型特征。',
      source: { docName: '软件工程导论.pdf', chapter: '第2章 软件过程模型', excerpt: '瀑布模型将软件生命周期划分为若干顺序阶段。' },
      ef: 2.1, interval: 1, repetitions: 1, nextReviewTime: daysFromNow(0), mastery: 55, isWrong: true
    },
    {
      id: 3, setId: 1, type: 'qa',
      question: '瀑布模型的主要阶段有哪些？',
      answer: '需求分析、系统设计、编码实现、测试、部署与维护。',
      explanation: '各阶段顺序推进，阶段间有明确的里程碑与文档产出。',
      source: { docName: '软件工程导论.pdf', chapter: '第2章 软件过程模型', excerpt: '瀑布模型将软件生命周期划分为若干顺序阶段。' },
      ef: 2.4, interval: 3, repetitions: 2, nextReviewTime: daysFromNow(-1), mastery: 68, isWrong: false
    },
    {
      id: 4, setId: 1, type: 'single',
      question: '下列哪一项不属于敏捷开发的核心实践？',
      answer: '完整的详细设计文档先行冻结',
      options: ['迭代与增量交付', '每日站会', '完整的详细设计文档先行冻结', '持续集成'],
      explanation: '敏捷拥抱变化，不主张前期冻结完整详细设计。',
      source: { docName: '软件工程导论.pdf', chapter: '第3章 敏捷开发', excerpt: '敏捷开发通过短迭代与持续反馈响应需求变化。' },
      ef: 1.8, interval: 0, repetitions: 0, nextReviewTime: daysFromNow(-2), mastery: 38, isWrong: true
    },
    {
      id: 5, setId: 1, type: 'judge',
      question: '黑盒测试需要了解程序内部代码结构。',
      answer: '错误。黑盒测试只依据需求规格与输入输出规格设计用例。',
      options: ['正确', '错误'],
      explanation: '了解内部结构的为白盒测试。',
      source: { docName: '复习提纲.txt', chapter: '测试方法', excerpt: '黑盒测试从用户视角验证功能是否符合需求。' },
      ef: 2.0, interval: 0, repetitions: 1, nextReviewTime: daysFromNow(0), mastery: 45, isWrong: true
    },
    {
      id: 6, setId: 2, type: 'single',
      question: '关于栈与队列，下列说法正确的是哪一项？',
      answer: '栈遵循后进先出（LIFO），队列遵循先进先出（FIFO）',
      options: ['栈与队列都遵循先进先出', '栈遵循后进先出（LIFO），队列遵循先进先出（FIFO）', '队列只能在表尾插入和删除', '栈支持随机位置出栈'],
      explanation: '栈支持入栈/出栈，队列支持入队/出队。',
      source: { docName: '数据结构教程.docx', chapter: '第3章 栈与队列', excerpt: '栈是限制仅在表尾进行插入和删除的线性表。' },
      ef: 2.5, interval: 6, repetitions: 2, nextReviewTime: daysFromNow(0), mastery: 72, isWrong: false
    },
    {
      id: 7, setId: 2, type: 'qa',
      question: '快速排序的平均时间复杂度是多少？',
      answer: 'O(n log n)；最坏情况为 O(n²)。',
      explanation: '取决于划分是否平衡。',
      source: { docName: '数据结构教程.docx', chapter: '第8章 排序', excerpt: '快速排序通过一趟划分将记录分成两部分。' },
      ef: 2.3, interval: 1, repetitions: 1, nextReviewTime: daysFromNow(1), mastery: 65, isWrong: false
    },
    {
      id: 8, setId: 1, type: 'single',
      question: '需求分析阶段最典型的交付物是什么？',
      answer: '需求规格说明书',
      options: [ '需求规格说明书', '详细设计说明书', '测试覆盖率报告', '项目结算单' ],
      explanation: '需求规格说明书明确功能、性能与约束条件，是后续设计与验收的依据。',
      source: { docName: '软件工程导论.pdf', chapter: '第1章 软件工程概述', excerpt: '需求分析输出需求规格说明书。' },
      ef: 2.6, interval: 12, repetitions: 3, nextReviewTime: daysFromNow(3), mastery: 88, isWrong: false
    }
  ]

  const stats = []
  for (let i = 13; i >= 0; i--) {
    const d = new Date()
    d.setDate(d.getDate() - i)
    stats.push({
      date: d.toISOString().slice(0, 10),
      reviewedCount: 8 + ((i * 7) % 18),
      accuracy: 0.62 + ((i * 13) % 30) / 100,
      ratings: { forgot: (i % 3), vague: (i % 4), remember: 6 + (i % 5), easy: 3 + (i % 4) }
    })
  }

  return {
    user: { id: 1, username: 'demo', nickname: '演示同学', role: 'student', email: 'demo@example.com', streak: 7 },
    users: [{ id: 1, username: 'demo', password: '123456', nickname: '演示同学', role: 'student', email: 'demo@example.com' }],
    sets: [
      { id: 1, name: '软件工程期末', category: '专业课', tags: ['期末', '软件工程'], description: '软件工程课程期末复习知识集，含教材章节出处', isPublic: true, createdAt: daysFromNow(-30) },
      { id: 2, name: '数据结构', category: '专业课', tags: ['考研', '算法'], description: '线性表、树、图与排序算法', isPublic: false, createdAt: daysFromNow(-20) }
    ],
    cards,
    tasks: [
      { id: 101, setId: 1, sourceType: 'text', status: 'completed', progress: 100, total: 8, done: 8, title: '文本粘贴生成 · 软件过程模型', createdAt: daysFromNow(-1), preview: [], error: '' },
      { id: 102, setId: 1, sourceType: 'document', status: 'generating', progress: 45, total: 20, done: 9, title: '软件工程导论.pdf · 第2章', createdAt: daysFromNow(0), preview: [], error: '' },
      { id: 103, setId: 2, sourceType: 'keyword', status: 'failed', progress: 20, total: 10, done: 2, title: '关键词：排序算法', createdAt: daysFromNow(-2), preview: [], error: '网络请求超时，请重试' }
    ],
    documents: [
      {
        id: 1, name: '软件工程导论.pdf', size: 1024 * 820, chunks: [
          { id: 11, chapter: '第1章 软件工程概述', text: '软件工程是将系统化、规范化、可度量的方法应用于软件的开发、运行和维护。' },
          { id: 12, chapter: '第2章 软件过程模型', text: '瀑布模型将软件生命周期划分为需求、设计、编码、测试、部署与维护等顺序阶段。' },
          { id: 13, chapter: '第3章 敏捷开发', text: '敏捷开发通过短迭代与持续反馈响应需求变化，强调个体交互与可运行软件。' }
        ]
      },
      {
        id: 2, name: '数据结构教程.docx', size: 1024 * 640, chunks: [
          { id: 21, chapter: '第3章 栈与队列', text: '栈是限制仅在表尾进行插入和删除的线性表，遵循后进先出原则。' },
          { id: 22, chapter: '第8章 排序', text: '快速排序通过一趟划分将记录分成两部分，平均时间复杂度为 O(n log n)。' }
        ]
      }
    ],
    stats,
    shares: [],
    keywordCache: []
  }
}

function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) return JSON.parse(raw)
  } catch (e) { /* 忽略损坏的本地缓存，回退到初始数据 */ }
  const data = seed()
  save(data)
  return data
}

function save(data) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)) } catch (e) { /* 忽略存储配额错误 */ }
}

function nextId(list) {
  return list.reduce((max, item) => Math.max(max, Number(item.id) || 0), 0) + 1
}

function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

function makeCardsFromChunks(chunks, count, setId, docName, type = 'qa') {
  const cardType = normalizeCardType(type)
  const allSentences = chunks.flatMap((c) => String(c.text).split(/[。！？\n]/).map((s) => s.trim()).filter((s) => s.length > 4))
  const result = []
  for (const chunk of chunks) {
    const sentences = String(chunk.text).split(/[。！？\n]/).map((s) => s.trim()).filter((s) => s.length > 4)
    for (const sentence of sentences) {
      if (result.length >= count) return result
      const base = {
        setId,
        explanation: '来自文档原文片段，请结合上下文复习。',
        source: { docName, chapter: chunk.chapter, excerpt: sentence.slice(0, 80) },
        ef: 2.5, interval: 0, repetitions: 0, nextReviewTime: daysFromNow(0), mastery: 0, isWrong: false
      }
      if (cardType === 'single') {
        result.push(buildGeneratedCard({
          ...base, type: 'single',
          question: `根据「${chunk.chapter}」，下列哪一项表述正确？`,
          answer: sentence,
          optionPool: allSentences.filter((s) => s !== sentence)
        }))
      } else if (cardType === 'judge') {
        result.push(buildGeneratedCard({
          ...base, type: 'judge',
          question: `判断下列说法是否正确：${sentence.slice(0, 42)}`,
          answer: sentence
        }))
      } else {
        result.push(buildGeneratedCard({
          ...base, type: 'qa',
          question: `请简述「${chunk.chapter}」中的要点：${sentence.slice(0, 18)}…`,
          answer: sentence
        }))
      }
    }
  }
  return result
}

const KEYWORD_PRESETS = {
  软件工程: [
    { question: '软件生命周期包含哪些主要阶段？', answer: '问题定义、可行性研究、需求分析、总体设计、详细设计、编码与单元测试、综合测试、运行维护。' },
    { question: '需求分析的产物通常是什么？', answer: '需求规格说明书，用于明确功能、性能与约束条件。' }
  ],
  数据结构: [
    { question: '时间复杂度 O(n log n) 常见于哪些排序算法？', answer: '归并排序、堆排序，以及平均情况下的快速排序。' },
    { question: '图的两种常用存储结构是什么？', answer: '邻接矩阵与邻接表。' }
  ]
}

function makeKeywordCards(keyword, count, setId, difficulty, type = 'qa') {
  const cardType = normalizeCardType(type)
  const preset = KEYWORD_PRESETS[keyword] || [
    { question: `请说明「${keyword}」的核心概念与适用场景。`, answer: `围绕「${keyword}」整理核心定义、关键性质与典型应用（演示数据，联调后由大模型生成）。` }
  ]
  const answerPool = preset.map((p) => p.answer)
  const result = []
  for (let i = 0; i < count; i++) {
    const item = preset[i % preset.length]
    const base = {
      setId,
      explanation: `难度：${difficulty}；来源：大模型自身知识（本地演示数据）`,
      source: null, ef: 2.5, interval: 0, repetitions: 0,
      nextReviewTime: daysFromNow(0), mastery: 0, isWrong: false
    }
    if (cardType === 'single') {
      result.push(buildGeneratedCard({
        ...base, type: 'single',
        question: `关于「${keyword}」，下列哪一项说法正确？`,
        answer: item.answer,
        optionPool: answerPool.filter((a) => a !== item.answer)
      }))
    } else if (cardType === 'judge') {
      result.push(buildGeneratedCard({
        ...base, type: 'judge',
        question: `判断下列说法是否正确：${item.answer.slice(0, 42)}`,
        answer: item.answer
      }))
    } else {
      result.push(buildGeneratedCard({
        ...base, type: 'qa',
        question: i < preset.length ? item.question : `${item.question}（巩固 ${i + 1}）`,
        answer: item.answer
      }))
    }
  }
  return result
}

const db = load()

function persist() { save(db) }

export const mockApi = {
  auth: {
    async login({ username, password }) {
      const user = db.users.find((u) => u.username === String(username).trim())
      if (!user || user.password !== password) throw new Error('用户名或密码错误')
      db.user = { id: user.id, username: user.username, nickname: user.nickname, role: user.role, email: user.email, streak: db.user.streak || 0 }
      persist()
      return { token: 'mock-token', user: clone(db.user) }
    },
    async register({ username, password, nickname }) {
      const name = String(username).trim()
      if (db.users.some((u) => u.username === name)) throw new Error('用户名已存在')
      const user = { id: nextId(db.users), username: name, password, nickname: nickname || name, role: 'student', email: '' }
      db.users.push(user)
      db.user = { ...user, streak: 0 }
      delete db.user.password
      persist()
      return { token: 'mock-token', user: clone(db.user) }
    },
    async getProfile() { return clone(db.user) },
    async updateProfile(payload) {
      db.user = { ...db.user, ...payload }
      const raw = db.users.find((u) => u.id === db.user.id)
      if (raw) Object.assign(raw, { nickname: db.user.nickname, email: db.user.email })
      persist()
      return clone(db.user)
    }
  },
  sets: {
    async list() { return clone(db.sets) },
    async create(payload) {
      const set = { id: nextId(db.sets), ...payload, createdAt: new Date().toISOString() }
      db.sets.push(set); persist(); return clone(set)
    },
    async update(id, payload) {
      const set = db.sets.find((s) => s.id === id)
      if (!set) throw new Error('知识集不存在')
      Object.assign(set, payload); persist(); return clone(set)
    },
    async remove(id) {
      db.sets = db.sets.filter((s) => s.id !== id)
      db.cards = db.cards.filter((c) => c.setId !== id)
      persist()
    }
  },
  cards: {
    async list(setId, { keyword = '', type = '' } = {}) {
      return clone(db.cards.filter((c) =>
        (!setId || c.setId === Number(setId)) &&
        (!type || c.type === type) &&
        (!keyword || (c.question + c.answer + (c.source?.chapter || '')).toLowerCase().includes(String(keyword).toLowerCase()))
      ))
    },
    async create(setId, payload) {
      const card = { id: nextId(db.cards), setId: Number(setId), ef: 2.5, interval: 0, repetitions: 0, nextReviewTime: daysFromNow(0), mastery: 0, isWrong: false, ...payload }
      db.cards.push(card); persist(); return clone(card)
    },
    async update(id, payload) {
      const card = db.cards.find((c) => c.id === id)
      if (!card) throw new Error('闪卡不存在')
      Object.assign(card, payload); persist(); return clone(card)
    },
    async remove(id) { db.cards = db.cards.filter((c) => c.id !== id); persist() },
    async batchRemove(ids) {
      const set = new Set(ids.map(Number))
      db.cards = db.cards.filter((c) => !set.has(c.id)); persist()
    }
  },
  generation: {
    async createText({ setId, text, count, type }) {
      const cardType = normalizeCardType(type)
      const sentences = String(text).split(/[。！？\n]/).map((s) => s.trim()).filter((s) => s.length > 4)
      const preview = sentences.slice(0, count).map((s, i) => {
        const base = { setId: Number(setId), explanation: '来自粘贴文本', source: null }
        if (cardType === 'single') {
          return buildGeneratedCard({
            ...base, type: 'single',
            question: '根据所粘贴资料，下列哪一项表述正确？',
            answer: s,
            optionPool: sentences.filter((x) => x !== s)
          })
        }
        if (cardType === 'judge') {
          return buildGeneratedCard({
            ...base, type: 'judge',
            question: `判断下列说法是否正确：${s.slice(0, 42)}`,
            answer: s
          })
        }
        return buildGeneratedCard({
          ...base, type: 'qa',
          question: `请阐述要点 ${i + 1}：${s.slice(0, 16)}…`,
          answer: s
        })
      })
      const task = { id: nextId(db.tasks), setId: Number(setId), sourceType: 'text', status: 'partial', progress: 100, total: preview.length, done: preview.length, title: `文本粘贴生成 · ${String(text).slice(0, 14)}…`, createdAt: new Date().toISOString(), preview, error: '' }
      db.tasks.unshift(task); persist(); return clone(task)
    },
    async createDocument({ setId, docId, scope, chapterIds, count, type }) {
      const doc = db.documents.find((d) => d.id === Number(docId))
      if (!doc) throw new Error('文档不存在')
      const chunks = scope === 'whole' ? doc.chunks : doc.chunks.filter((c) => chapterIds.includes(c.id))
      const preview = makeCardsFromChunks(chunks, count, Number(setId), doc.name, type)
      const task = { id: nextId(db.tasks), setId: Number(setId), sourceType: 'document', status: 'generating', progress: 10, total: Math.max(preview.length, 1), done: 0, title: `${doc.name} · ${scope === 'whole' ? '整本书' : chunks.map((c) => c.chapter).join('、')}`, createdAt: new Date().toISOString(), preview, error: '' }
      db.tasks.unshift(task); persist(); return clone(task)
    },
    async createKeyword({ setId, keyword, count, type, difficulty }) {
      const key = `${keyword}|${count}|${type}|${difficulty}`
      const cached = db.keywordCache.find((c) => c.key === key)
      const preview = cached ? clone(cached.cards) : makeKeywordCards(keyword, count, Number(setId), difficulty, type)
      if (!cached) db.keywordCache.push({ key, cards: clone(preview) })
      const task = { id: nextId(db.tasks), setId: Number(setId), sourceType: 'keyword', status: 'partial', progress: 100, total: preview.length, done: preview.length, title: `关键词：${keyword}${cached ? '（命中缓存）' : ''}`, createdAt: new Date().toISOString(), preview, cached: Boolean(cached), error: '' }
      db.tasks.unshift(task); persist(); return clone(task)
    },
    async tasks() { return clone(db.tasks) },
    async task(id) {
      const task = db.tasks.find((t) => t.id === Number(id))
      if (!task) throw new Error('任务不存在')
      if (task.status === 'generating') {
        task.progress = Math.min(100, task.progress + 25)
        task.done = Math.round(task.total * task.progress / 100)
        if (task.progress >= 100) { task.status = 'partial'; task.preview = task.preview || [] }
        persist()
      }
      return clone(task)
    },
    async retry(id) {
      const task = db.tasks.find((t) => t.id === Number(id))
      if (!task) throw new Error('任务不存在')
      Object.assign(task, { status: 'generating', progress: 10, done: 0, error: '' })
      persist(); return clone(task)
    },
    async confirm(id, cards) {
      const task = db.tasks.find((t) => t.id === Number(id))
      if (!task) throw new Error('任务不存在')
      const inserted = cards.map((c) => ({ ...c, id: nextId(db.cards), setId: task.setId, ef: 2.5, interval: 0, repetitions: 0, nextReviewTime: daysFromNow(0), mastery: 0, isWrong: false }))
      db.cards.push(...inserted)
      task.status = 'completed'
      persist()
      return { count: inserted.length }
    }
  },
  documents: {
    async upload(file) {
      const check = validateUploadFile(file)
      if (!check.valid) throw new Error(check.error)
      const doc = { id: nextId(db.documents), name: file.name, size: Number(file.size) || 0, chunks: [{ id: nextId(db.documents.flatMap((d) => d.chunks)), chapter: '第1章 自动识别章节（演示）', text: '此处为文档解析后的章节文本示例；联调后由开发 C 的解析服务提供真实章节切块。' }] }
      db.documents.push(doc); persist(); return clone(doc)
    },
    async chapters(docId) {
      const doc = db.documents.find((d) => d.id === Number(docId))
      return doc ? clone(doc.chunks) : []
    },
    async list() { return clone(db.documents.map(({ id, name, size, chunks }) => ({ id, name, size, chapterCount: chunks.length }))) }
  },
  review: {
    async dailyQueue() { return clone(db.cards.filter((c) => new Date(c.nextReviewTime) <= new Date())) },
    async submitRating(cardId, rating) {
      const card = db.cards.find((c) => c.id === Number(cardId))
      if (!card) throw new Error('闪卡不存在')
      // 演示用：实际 EF 与间隔由开发 C 的 SM-2 算法服务计算并返回
      if (rating === 'forgot') { card.interval = 0; card.repetitions = 0; card.ef = Math.max(1.3, card.ef - 0.2) }
      else if (rating === 'vague') { card.interval = Math.max(1, Math.round(card.interval / 2)); card.ef = Math.max(1.3, card.ef - 0.1) }
      else if (rating === 'remember') { card.repetitions += 1; card.interval = card.repetitions === 1 ? 1 : card.repetitions === 2 ? 6 : Math.round(card.interval * card.ef) }
      else { card.repetitions += 1; card.interval = card.repetitions === 1 ? 4 : Math.round(card.interval * card.ef * 1.3) }
      const days = rating === 'forgot' ? 0 : card.interval
      card.nextReviewTime = daysFromNow(days)
      card.isWrong = ratingIsLow(rating)
      card.mastery = Math.min(100, Math.max(10, (card.mastery || 50) + (rating === 'forgot' ? -20 : rating === 'vague' ? -5 : rating === 'remember' ? 10 : 18)))
      persist()
      return { card: clone(card), nextReviewTime: card.nextReviewTime, low: ratingIsLow(rating) }
    },
    async wrongQueue() { return clone(db.cards.filter((c) => c.isWrong)) },
    async regenerateChapter({ setId, chapter, count }) {
      const task = { id: nextId(db.tasks), setId: Number(setId), sourceType: 'document', status: 'partial', progress: 100, total: count, done: count, title: `薄弱章节再次出题：${chapter}`, createdAt: new Date().toISOString(), preview: [], error: '' }
      db.tasks.unshift(task); persist(); return clone(task)
    }
  },
  stats: {
    async dashboard() {
      const perSet = db.sets.map((s) => {
        const list = db.cards.filter((c) => c.setId === s.id)
        const avg = list.length ? Math.round(list.reduce((sum, c) => sum + (c.mastery || 0), 0) / list.length) : 0
        return { id: s.id, name: s.name, mastery: avg, count: list.length, wrongCount: list.filter((c) => c.isWrong).length }
      })
      const total = db.cards.length || 1
      const today = new Date().toISOString().slice(0, 10)
      const todayStat = db.stats.find((s) => s.date === today)
      return {
        streak: db.user.streak || 0,
        dueCount: db.cards.filter((c) => new Date(c.nextReviewTime) <= new Date()).length,
        wrongRatio: Math.round(db.cards.filter((c) => c.isWrong).length / total * 100),
        todayReviewed: todayStat?.reviewedCount || 0,
        todayAccuracy: todayStat ? Math.round(todayStat.accuracy * 100) : 0,
        daily: clone(db.stats),
        perSet,
        chapters: [
          { set: '软件工程期末', chapter: '第1章 概述', mastery: 78 },
          { set: '软件工程期末', chapter: '第2章 过程模型', mastery: 55 },
          { set: '软件工程期末', chapter: '第3章 敏捷开发', mastery: 88 },
          { set: '数据结构', chapter: '第3章 栈与队列', mastery: 72 },
          { set: '数据结构', chapter: '第8章 排序', mastery: 65 }
        ]
      }
    }
  },
  share: {
    async create(setId) {
      let record = db.shares.find((s) => s.setId === Number(setId))
      if (!record) {
        record = { id: nextId(db.shares), setId: Number(setId), code: 'FC-' + Math.random().toString(36).slice(2, 8).toUpperCase() }
        db.shares.push(record)
        const set = db.sets.find((s) => s.id === Number(setId))
        if (set) set.isPublic = true
        persist()
      }
      return clone(record)
    },
    async export(setId) { return clone(db.cards.filter((c) => c.setId === Number(setId))) }
  }
}
