import { describe, expect, it } from 'vitest'
import {
  MAX_UPLOAD_SIZE, parseGeneratedJson, validateDocumentSelection,
  validateFlashcard, validateKnowledgeSet, validateKeywordGenParams,
  validateLogin, validateProfile, validateRating, validateRegister,
  validateTextGenParams, validateUploadFile
} from './validators.js'

describe('账号表单校验', () => {
  it('登录缺少用户名或密码时返回对应错误', () => {
    expect(validateLogin({ username: '', password: '' })).toEqual({
      username: '请输入用户名', password: '请输入密码'
    })
    expect(validateLogin({ username: 'demo', password: '123456' })).toEqual({})
  })

  it('注册校验用户名格式、密码长度与两次密码一致', () => {
    const errors = validateRegister({ username: 'a!', password: '123', confirmPassword: '456' })
    expect(errors.username).toBeTruthy()
    expect(errors.password).toBeTruthy()
    expect(errors.confirmPassword).toBeTruthy()
    expect(validateRegister({ username: 'student_01', password: '123456', confirmPassword: '123456' })).toEqual({})
  })

  it('个人信息校验昵称长度与邮箱格式', () => {
    expect(validateProfile({ nickname: 'x'.repeat(21), email: 'bad-email' })).toMatchObject({
      nickname: '昵称不超过 20 个字符', email: '邮箱格式不正确'
    })
    expect(validateProfile({ nickname: '小明', email: 'a@b.com' })).toEqual({})
  })
})

describe('知识集与制卡参数校验', () => {
  it('知识集名称必填且不超过 40 字符', () => {
    expect(validateKnowledgeSet({ name: '  ' }).name).toBeTruthy()
    expect(validateKnowledgeSet({ name: 'n'.repeat(41) }).name).toBeTruthy()
    expect(validateKnowledgeSet({ name: '软件工程期末', tags: ['期末'], description: '描述' })).toEqual({})
  })

  it('文本粘贴校验文本长度、数量范围和题型', () => {
    expect(validateTextGenParams({ text: '短', count: 0, type: 'invalid' })).toMatchObject({
      text: '文本至少 10 个字符', count: '生成数量需为 1–50 之间的整数', type: '请选择有效的题型'
    })
    expect(validateTextGenParams({ text: '软件工程是应用工程化方法开发软件的学科', count: 5, type: 'qa' })).toEqual({})
  })

  it('关键词生成校验关键词、难度、数量和题型', () => {
    expect(validateKeywordGenParams({ keyword: '', count: 51, type: 'qa', difficulty: 'unknown' })).toMatchObject({
      keyword: '请输入学科关键词', count: '生成数量需为 1–50 之间的整数', difficulty: '请选择有效的难度'
    })
    expect(validateKeywordGenParams({ keyword: '软件工程', count: 10, type: 'single', difficulty: 'medium' })).toEqual({})
  })

  it('文档生成校验章节选择与数量', () => {
    expect(validateDocumentSelection({ docId: 1, scope: 'chapters', chapterIds: [], count: 10 }).chapterIds).toBeTruthy()
    expect(validateDocumentSelection({ docId: 1, scope: 'whole', count: 10 })).toEqual({})
    expect(validateDocumentSelection({ docId: 1, scope: 'chapters', chapterIds: [11], count: 10 })).toEqual({})
  })
})

describe('文件与闪卡校验', () => {
  it('上传文件仅允许 pdf/docx/txt，校验大小与空文件', () => {
    expect(validateUploadFile({ name: 'a.png', size: 100 }).valid).toBe(false)
    expect(validateUploadFile({ name: 'a.pdf', size: MAX_UPLOAD_SIZE + 1 }).valid).toBe(false)
    expect(validateUploadFile({ name: 'a.txt', size: 0 }).valid).toBe(false)
    expect(validateUploadFile({ name: 'a.docx', size: 1024 })).toEqual({ valid: true, error: '' })
  })

  it('闪卡校验题面、答案、单选题选项与出处章节', () => {
    expect(validateFlashcard({ question: '', answer: '', type: 'single', options: ['A'], source: { docName: '导论.pdf', chapter: '' } }))
      .toMatchObject({ question: '请输入问题（正面）', answer: '请输入答案（背面）', options: '单选题至少需要 2 个选项', source: '文档来源闪卡需标注章节' })
    expect(validateFlashcard({ question: 'Q', answer: 'A', type: 'qa' })).toEqual({})
  })

  it('四档评分校验仅接受合法值', () => {
    expect(validateRating('forgot')).toBe(true)
    expect(validateRating('easy')).toBe(true)
    expect(validateRating('unknown')).toBe(false)
  })
})

describe('大模型返回 JSON 解析', () => {
  it('非法 JSON 与非数组返回错误', () => {
    expect(parseGeneratedJson('not json').ok).toBe(false)
    expect(parseGeneratedJson('{"question":"q"}').errors[0]).toContain('JSON 数组')
    expect(parseGeneratedJson('[]').errors[0]).toContain('未生成任何闪卡')
  })

  it('逐张校验字段，缺字段时列出卡序号', () => {
    const result = parseGeneratedJson(JSON.stringify([
      { question: 'Q1', answer: 'A1', type: 'qa' },
      { question: '', answer: 'A2' }
    ]))
    expect(result.ok).toBe(false)
    expect(result.errors[0]).toContain('第 2 张卡')
    expect(result.errors[0]).toContain('请输入问题（正面）')
    // 部分成功语义：仅保留通过校验的卡片，错误卡由 errors 指出
    expect(result.cards).toHaveLength(1)
    expect(result.cards[0].question).toBe('Q1')
  })

  it('合法数组返回规范化卡片', () => {
    const result = parseGeneratedJson(JSON.stringify([
      { question: 'Q1', answer: 'A1', type: 'qa', source: '教材' }
    ]))
    expect(result.ok).toBe(true)
    expect(result.cards).toHaveLength(1)
    expect(result.cards[0].type).toBe('qa')
  })
})
