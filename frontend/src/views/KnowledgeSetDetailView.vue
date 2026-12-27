<template>
  <div>
    <div class="page-header">
      <div>
        <el-button link @click="$router.push('/')">← 返回知识集</el-button>
        <h1 class="page-title">{{ setName }}</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">闪卡列表、搜索、编辑、删除与批量操作</p>
      </div>
      <div class="header-actions">
        <el-button type="primary" @click="goCreate">AI 生成闪卡</el-button>
        <el-button @click="openCardCreate">手动新增</el-button>
        <el-button @click="$router.push('/share')">导出 / 分享</el-button>
      </div>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-input v-model="keyword" placeholder="搜索题目、答案或出处章节" clearable style="width: 320px" @keyup.enter="load" />
        <el-select v-model="typeFilter" placeholder="全部题型" clearable style="width: 140px" @change="load">
          <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
        </el-select>
        <el-button type="primary" plain @click="load">搜索</el-button>
        <el-button type="danger" plain :disabled="selected.length === 0" @click="batchDelete">
          批量删除（{{ selected.length }}）
        </el-button>
      </div>

      <el-table :data="cards" v-loading="loading" stripe @selection-change="onSelect">
        <el-table-column type="selection" width="46" />
        <el-table-column label="问题（正面）" min-width="240" show-overflow-tooltip>
          <template #default="{ row }"><strong>{{ row.question }}</strong></template>
        </el-table-column>
        <el-table-column label="答案（背面）" min-width="260" show-overflow-tooltip prop="answer" />
        <el-table-column label="题型" width="105">
          <template #default="{ row }"><el-tag size="small" effect="plain">{{ CARD_TYPE_META[row.type]?.label }}</el-tag></template>
        </el-table-column>
        <el-table-column label="出处" min-width="180">
          <template #default="{ row }">
            <el-popover v-if="row.source" placement="top" :width="320" trigger="click">
              <template #reference>
                <el-link type="primary" size="small">{{ row.source.chapter }}</el-link>
              </template>
              <div class="source-detail">
                <div><strong>文档：</strong>{{ row.source.docName }}</div>
                <div><strong>章节：</strong>{{ row.source.chapter }}</div>
                <div><strong>原文片段摘要：</strong>{{ row.source.excerpt }}</div>
              </div>
            </el-popover>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="EF / 间隔" width="110">
          <template #default="{ row }">{{ row.ef ?? '—' }} / {{ row.interval ?? 0 }}天</template>
        </el-table-column>
        <el-table-column label="下次复习" width="115">
          <template #default="{ row }">{{ formatDate(row.nextReviewTime) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openCardEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="removeCard(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && cards.length === 0" description="暂无闪卡，可点击上方 AI 生成或手动新增" />
    </div>

    <el-dialog v-model="cardDialog" :title="editingCardId ? '编辑闪卡' : '新增闪卡'" width="580px">
      <el-form label-position="top" :model="cardForm" @submit.prevent="saveCard">
        <el-form-item label="题型">
          <el-radio-group v-model="cardForm.type">
            <el-radio-button v-for="(meta, key) in CARD_TYPE_META" :key="key" :value="key">{{ meta.label }}</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="问题（正面）" :error="errors.question">
          <el-input v-model="cardForm.question" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item v-if="cardForm.type === 'single'" label="选项（每行一个）" :error="errors.options">
          <el-input v-model="optionsText" type="textarea" :rows="4" placeholder="选项 A&#10;选项 B&#10;选项 C&#10;选项 D" />
        </el-form-item>
        <el-form-item label="答案（背面）" :error="errors.answer">
          <el-input v-model="cardForm.answer" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="解析">
          <el-input v-model="cardForm.explanation" type="textarea" :rows="2" />
        </el-form-item>
        <el-divider content-position="left">出处（可选）</el-divider>
        <el-form-item label="文档名">
          <el-input v-model="cardForm.source.docName" placeholder="如：软件工程导论.pdf" />
        </el-form-item>
        <el-form-item label="章节" :error="errors.source">
          <el-input v-model="cardForm.source.chapter" placeholder="如：第2章 软件过程模型" />
        </el-form-item>
        <el-form-item label="原文片段摘要">
          <el-input v-model="cardForm.source.excerpt" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="cardDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveCard">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api/client.js'
import { CARD_TYPE_META, formatDate } from '../utils/domain.js'
import { validateFlashcard } from '../utils/validators.js'

const route = useRoute()
const router = useRouter()
const setId = computed(() => Number(route.params.id))
const loading = ref(false)
const saving = ref(false)
const cards = ref([])
const sets = ref([])
const keyword = ref('')
const typeFilter = ref('')
const selected = ref([])
const cardDialog = ref(false)
const editingCardId = ref(null)
const optionsText = ref('')
const errors = reactive({})
const cardForm = reactive(emptyCard())

function emptyCard() {
  return {
    question: '', answer: '', type: 'qa', explanation: '',
    source: { docName: '', chapter: '', excerpt: '' }
  }
}

const setName = computed(() => sets.value.find((s) => s.id === setId.value)?.name || '知识集闪卡')

async function load() {
  loading.value = true
  try {
    sets.value = await api.sets.list()
    cards.value = await api.cards.list(setId.value, { keyword: keyword.value, type: typeFilter.value })
  } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

function goCreate() { router.push({ name: 'create', query: { setId: setId.value } }) }

function onSelect(rows) { selected.value = rows }

function resetCard() {
  Object.keys(errors).forEach((k) => delete errors[k])
  Object.assign(cardForm, emptyCard())
  optionsText.value = ''
}

function openCardCreate() { editingCardId.value = null; resetCard(); cardDialog.value = true }
function openCardEdit(row) {
  editingCardId.value = row.id
  resetCard()
  Object.assign(cardForm, {
    question: row.question, answer: row.answer, type: row.type, explanation: row.explanation || '',
    source: { docName: row.source?.docName || '', chapter: row.source?.chapter || '', excerpt: row.source?.excerpt || '' }
  })
  optionsText.value = Array.isArray(row.options) ? row.options.join('\n') : ''
  cardDialog.value = true
}

function buildPayload() {
  const source = cardForm.source.docName || cardForm.source.chapter || cardForm.source.excerpt
    ? {
        docName: cardForm.source.docName.trim(),
        chapter: cardForm.source.chapter.trim(),
        excerpt: cardForm.source.excerpt.trim()
      }
    : null
  return {
    question: cardForm.question.trim(),
    answer: cardForm.answer.trim(),
    type: cardForm.type,
    explanation: cardForm.explanation.trim(),
    options: cardForm.type === 'single' ? optionsText.value.split('\n').map((s) => s.trim()).filter(Boolean) : undefined,
    source
  }
}

async function saveCard() {
  Object.keys(errors).forEach((k) => delete errors[k])
  const payload = buildPayload()
  Object.assign(errors, validateFlashcard(payload))
  if (Object.keys(errors).length > 0) return
  saving.value = true
  try {
    if (editingCardId.value) await api.cards.update(editingCardId.value, payload)
    else await api.cards.create(setId.value, payload)
    ElMessage.success('已保存')
    cardDialog.value = false
    await load()
  } catch (e) { ElMessage.error(e.message) }
  finally { saving.value = false }
}

async function removeCard(row) {
  try {
    await ElMessageBox.confirm('确认删除这张闪卡？', '确认删除', { type: 'warning' })
    await api.cards.remove(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e.message || '删除失败') }
}

async function batchDelete() {
  try {
    await ElMessageBox.confirm(`确认删除选中的 ${selected.value.length} 张闪卡？`, '批量删除', { type: 'warning' })
    await api.cards.batchRemove(selected.value.map((c) => c.id))
    ElMessage.success('已批量删除')
    selected.value = []
    await load()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e.message || '删除失败') }
}

onMounted(load)
</script>

<style scoped>
.header-actions { display: flex; gap: 10px; }
.toolbar { display: flex; gap: 10px; margin-bottom: 16px; flex-wrap: wrap; }
.muted { color: #94A3B8; }
.source-detail { font-size: 13px; line-height: 1.8; color: #232B34; }
</style>
