<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">AI 制卡</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">三种知识输入方式 → 统一生成结构化闪卡 → 预览编辑后入库</p>
      </div>
      <el-button @click="$router.push('/tasks')">查看生成任务</el-button>
    </div>

    <div class="panel">
      <el-form label-position="top" class="set-picker">
        <el-form-item label="目标知识集">
          <el-select v-model="setId" placeholder="请选择知识集" style="width: 320px">
            <el-option v-for="s in sets" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
          <el-button link type="primary" style="margin-left: 12px" @click="$router.push('/')">新建知识集</el-button>
        </el-form-item>
      </el-form>

      <el-tabs v-model="activeTab" type="card">
        <!-- 3.1 文本粘贴生成 -->
        <el-tab-pane label="文本粘贴（主流程）" name="text">
          <el-form label-position="top" @submit.prevent="generateText">
            <el-form-item label="粘贴 PPT 文字 / 复习提纲 / 笔记" :error="errors.text">
              <el-input v-model="textForm.text" type="textarea" :rows="7" placeholder="在此粘贴课程资料文字…" />
            </el-form-item>
            <div class="param-row">
              <el-form-item label="生成数量" :error="errors.count">
                <el-input-number v-model="textForm.count" :min="1" :max="50" />
              </el-form-item>
              <el-form-item label="题型">
                <el-select v-model="textForm.type" style="width: 160px">
                  <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
                </el-select>
              </el-form-item>
            </div>
            <el-button type="primary" :loading="submitting" :disabled="submitting" @click="generateText">生成闪卡</el-button>
          </el-form>
        </el-tab-pane>

        <!-- 3.2 文档 / 整书上传生成 -->
        <el-tab-pane label="文档 / 整书导入" name="document">
          <el-upload
            class="doc-uploader"
            :auto-upload="false"
            :show-file-list="false"
            accept=".pdf,.docx,.txt"
            :on-change="onFileChange"
          >
            <el-button type="primary" plain :loading="uploading">上传 PDF / Word / TXT</el-button>
            <el-progress v-if="uploading" :percentage="uploadPercent" :stroke-width="8" style="margin-top: 12px" />
            <template #tip>
              <div class="upload-tip">仅支持文字型 PDF/Word/TXT，不做扫描件 OCR；单文件不超过 20 MB</div>
            </template>
          </el-upload>

          <el-form label-position="top" class="doc-form">
            <el-form-item label="已上传文档" :error="errors.docId">
              <el-select v-model="docForm.docId" placeholder="选择文档" style="width: 360px" @change="loadChapters">
                <el-option v-for="d in documents" :key="d.id" :label="`${d.name}（${d.chapterCount} 个章节）`" :value="d.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="生成范围" :error="errors.scope">
              <el-radio-group v-model="docForm.scope">
                <el-radio value="whole">整本书（异步分批生成）</el-radio>
                <el-radio value="chapters">指定章节</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="docForm.scope === 'chapters'" label="选择章节" :error="errors.chapterIds">
              <el-checkbox-group v-model="docForm.chapterIds">
                <el-checkbox v-for="c in chapters" :key="c.id" :value="c.id" border style="margin: 0 8px 8px 0">
                  {{ c.chapter }}
                </el-checkbox>
              </el-checkbox-group>
            </el-form-item>
            <div class="param-row">
              <el-form-item label="题型">
                <el-select v-model="docForm.type" style="width: 150px">
                  <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
                </el-select>
              </el-form-item>
              <el-form-item label="生成数量上限" :error="errors.count">
                <el-input-number v-model="docForm.count" :min="1" :max="100" />
              </el-form-item>
            </div>
            <el-button type="primary" :loading="submitting" :disabled="submitting" @click="generateDocument">开始生成</el-button>
          </el-form>
        </el-tab-pane>

        <!-- 3.3 关键词检索生成 -->
        <el-tab-pane label="关键词检索" name="keyword">
          <el-form label-position="top" @submit.prevent="generateKeyword">
            <el-form-item label="学科关键词" :error="errors.keyword">
              <el-input v-model="keywordForm.keyword" placeholder="如：软件工程、数据结构" style="width: 360px" />
            </el-form-item>
            <div class="param-row">
              <el-form-item label="难度">
                <el-select v-model="keywordForm.difficulty" style="width: 140px">
                  <el-option v-for="(meta, key) in DIFFICULTY_META" :key="key" :label="meta.label" :value="key" />
                </el-select>
              </el-form-item>
              <el-form-item label="题型">
                <el-select v-model="keywordForm.type" style="width: 150px">
                  <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
                </el-select>
              </el-form-item>
              <el-form-item label="生成数量" :error="errors.count">
                <el-input-number v-model="keywordForm.count" :min="1" :max="50" />
              </el-form-item>
            </div>
            <el-button type="primary" :loading="submitting" :disabled="submitting" @click="generateKeyword">生成闪卡</el-button>
            <span class="hint">相同关键词 + 条件会命中缓存，避免重复调用</span>
          </el-form>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 生成结果预览与入库 -->
    <div v-if="task" class="panel preview-panel">
      <div class="page-header" style="margin-bottom: 12px">
        <div>
          <h2 class="page-title" style="font-size: 18px">生成结果预览</h2>
          <p class="page-subtitle">
            {{ task.title }} ·
            <el-tag :type="TASK_STATUS_META[task.status]?.type" size="small">{{ TASK_STATUS_META[task.status]?.label }}</el-tag>
            <el-tag v-if="task.cached" type="success" size="small" style="margin-left: 8px">命中缓存</el-tag>
          </p>
        </div>
        <div class="header-actions">
          <el-button @click="regenerate">重新生成</el-button>
          <el-button type="warning" :disabled="previewCards.length === 0 || submitting" @click="confirmImport">
            确认入库（{{ previewCards.length }}）
          </el-button>
        </div>
      </div>

      <el-progress :percentage="task.progress || 0" :stroke-width="10" style="margin-bottom: 18px" />
      <el-alert v-if="task.error" :title="task.error" type="error" show-icon style="margin-bottom: 14px" />

      <div v-for="(card, index) in previewCards" :key="index" class="preview-card">
        <div class="preview-card-head">
          <strong>闪卡 {{ index + 1 }}</strong>
          <el-button link type="danger" size="small" @click="removePreview(index)">删除</el-button>
        </div>
        <div class="preview-grid">
          <el-form-item label="问题（正面）">
            <el-input v-model="card.question" size="small" />
          </el-form-item>
          <el-form-item label="答案（背面）">
            <el-input v-model="card.answer" type="textarea" :rows="2" size="small" />
          </el-form-item>
          <el-form-item label="题型">
            <el-select v-model="card.type" size="small" style="width: 150px">
              <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
            </el-select>
          </el-form-item>
          <el-form-item label="解析">
            <el-input v-model="card.explanation" size="small" />
          </el-form-item>
          <el-form-item v-if="card.options?.length" label="选项" class="preview-options">
            <div v-for="(opt, optIndex) in card.options" :key="optIndex" class="preview-option-row">
              <span class="option-index">{{ String.fromCharCode(65 + optIndex) }}</span>
              <el-input v-model="card.options[optIndex]" size="small" />
              <el-tag v-if="opt === card.answer || (card.type === 'judge' && card.answer.startsWith(opt))" type="success" size="small" effect="plain">正确答案</el-tag>
            </div>
          </el-form-item>
          <el-form-item v-if="card.source" label="出处">
            <span>{{ card.source.docName }} · {{ card.source.chapter }} · {{ card.source.excerpt?.slice(0, 40) }}</span>
          </el-form-item>
        </div>
      </div>
      <el-empty v-if="previewCards.length === 0" description="暂无可预览的闪卡" />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import { CARD_TYPE_META, DIFFICULTY_META, TASK_STATUS_META } from '../utils/domain.js'
import {
  validateDocumentSelection, validateKeywordGenParams,
  validateTextGenParams, validateUploadFile
} from '../utils/validators.js'

const route = useRoute()
const router = useRouter()
const sets = ref([])
const documents = ref([])
const chapters = ref([])
const setId = ref(Number(route.query.setId) || null)
const activeTab = ref(route.query.setId ? 'text' : 'text')
const submitting = ref(false)
const uploading = ref(false)
const uploadPercent = ref(0)
let uploadTimer = null
const task = ref(null)
const previewCards = ref([])
const errors = reactive({})
const pollTimer = ref(null)

const textForm = reactive({ text: '', count: 5, type: 'qa' })
const docForm = reactive({ docId: null, scope: 'whole', chapterIds: [], count: 10, type: 'qa' })
const keywordForm = reactive({ keyword: '', count: 5, type: 'qa', difficulty: 'medium' })

function clearErrors() { Object.keys(errors).forEach((k) => delete errors[k]) }
function stopPoll() { if (pollTimer.value) { clearInterval(pollTimer.value); pollTimer.value = null } }
function stopUploadProgress() { if (uploadTimer) { clearInterval(uploadTimer); uploadTimer = null } }

function startPoll(taskId) {
  stopPoll()
  pollTimer.value = setInterval(async () => {
    try {
      const latest = await api.generation.task(taskId)
      task.value = latest
      if (latest.preview?.length) previewCards.value = JSON.parse(JSON.stringify(latest.preview))
      if (latest.status !== 'queued' && latest.status !== 'generating') stopPoll()
    } catch (e) { stopPoll() }
  }, 700)
}

async function checkSet() {
  clearErrors()
  if (!setId.value) { errors.set = '请选择知识集'; ElMessage.warning('请先选择目标知识集'); return false }
  return true
}

async function generateText() {
  if (!(await checkSet())) return
  clearErrors()
  Object.assign(errors, validateTextGenParams(textForm))
  if (Object.keys(errors).length > 0) return
  submitting.value = true
  try {
    task.value = await api.generation.createText({ setId: setId.value, ...textForm })
    previewCards.value = JSON.parse(JSON.stringify(task.value.preview || []))
    ElMessage.success('已生成，请预览后确认入库')
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

async function onFileChange(file) {
  const check = validateUploadFile(file.raw || file)
  if (!check.valid) { ElMessage.error(check.error); return }
  uploading.value = true
  uploadPercent.value = 10
  // 演示进度反馈；接入真实上传接口后可替换为 XMLHttpRequest 的 onprogress
  stopUploadProgress()
  uploadTimer = setInterval(() => {
    if (uploadPercent.value < 90) uploadPercent.value += 15
  }, 120)
  try {
    const doc = await api.documents.upload(file.raw || file)
    stopUploadProgress()
    uploadPercent.value = 100
    ElMessage.success(`已上传：${doc.name}`)
    await loadDocuments()
    docForm.docId = doc.id
    await loadChapters()
  } catch (e) { ElMessage.error(e.message) }
  finally {
    stopUploadProgress()
    uploading.value = false
    setTimeout(() => { uploadPercent.value = 0 }, 400)
  }
}

async function loadChapters() {
  if (!docForm.docId) { chapters.value = []; return }
  chapters.value = await api.documents.chapters(docForm.docId)
}

async function generateDocument() {
  if (!(await checkSet())) return
  clearErrors()
  Object.assign(errors, validateDocumentSelection(docForm))
  if (Object.keys(errors).length > 0) return
  submitting.value = true
  try {
    task.value = await api.generation.createDocument({ setId: setId.value, ...docForm })
    previewCards.value = JSON.parse(JSON.stringify(task.value.preview || []))
    if (task.value.status === 'queued' || task.value.status === 'generating') startPoll(task.value.id)
    ElMessage.success('异步生成任务已提交')
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

async function generateKeyword() {
  if (!(await checkSet())) return
  clearErrors()
  Object.assign(errors, validateKeywordGenParams(keywordForm))
  if (Object.keys(errors).length > 0) return
  submitting.value = true
  try {
    task.value = await api.generation.createKeyword({ setId: setId.value, ...keywordForm })
    previewCards.value = JSON.parse(JSON.stringify(task.value.preview || []))
    if (task.value.cached) ElMessage.success('命中缓存，已快速返回结果')
    else ElMessage.success('已生成，请预览后确认入库')
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

function removePreview(index) { previewCards.value.splice(index, 1) }

function regenerate() {
  if (activeTab.value === 'text') generateText()
  else if (activeTab.value === 'document') generateDocument()
  else generateKeyword()
}

async function confirmImport() {
  if (!task.value) return
  const invalid = previewCards.value.filter((c) => !String(c.question || '').trim() || !String(c.answer || '').trim())
  if (invalid.length > 0) { ElMessage.warning('存在空白题面或答案，请补全后再入库'); return }
  submitting.value = true
  try {
    const res = await api.generation.confirm(task.value.id, previewCards.value)
    ElMessage.success(`已入库 ${res.count} 张闪卡`)
    task.value = null
    previewCards.value = []
    router.push({ name: 'set-detail', params: { id: setId.value } })
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

async function loadDocuments() {
  try { documents.value = await api.documents.list() } catch (e) { ElMessage.error(e.message) }
}

onMounted(async () => {
  try {
    sets.value = await api.sets.list()
    await loadDocuments()
  } catch (e) { ElMessage.error(e.message) }
})
onBeforeUnmount(() => { stopPoll(); stopUploadProgress() })
</script>

<style scoped>
.set-picker { margin-bottom: 4px; }
.param-row { display: flex; gap: 20px; flex-wrap: wrap; }
.upload-tip { font-size: 12px; color: #64748B; margin-top: 8px; }
.doc-uploader { margin-bottom: 18px; }
.doc-form { max-width: 720px; }
.hint { font-size: 12px; color: #64748B; margin-left: 12px; }
.preview-panel { margin-top: 20px; }
.header-actions { display: flex; gap: 10px; }
.preview-card {
  border: 1px solid #E4E9F0; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px;
  background: #FBFCFE;
}
.preview-card-head { display: flex; justify-content: space-between; align-items: center; color: #16324F; font-size: 13px; }
.preview-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 4px 20px; margin-top: 8px; }
.preview-options { grid-column: 1 / -1; }
.preview-option-row { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.option-index { width: 22px; height: 22px; border-radius: 50%; background: #16324F; color: #fff; display: inline-flex; align-items: center; justify-content: center; font-size: 11px; flex: none; }
</style>
