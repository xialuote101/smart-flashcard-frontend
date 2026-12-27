<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">生成任务管理</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">统一跟踪文本、文档与关键词来源的生成进度、失败重试与结果入库</p>
      </div>
      <el-button type="primary" @click="$router.push('/create')">新建生成任务</el-button>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-select v-model="statusFilter" placeholder="全部状态" clearable style="width: 150px">
          <el-option v-for="(meta, key) in TASK_STATUS_META" :key="key" :label="meta.label" :value="key" />
        </el-select>
        <el-select v-model="sourceFilter" placeholder="全部来源" clearable style="width: 150px">
          <el-option v-for="(meta, key) in SOURCE_TYPE_META" :key="key" :label="meta.label" :value="key" />
        </el-select>
        <el-button @click="load">刷新</el-button>
      </div>
      <el-table :data="filtered" v-loading="loading" stripe>
        <el-table-column prop="title" label="任务" min-width="220" show-overflow-tooltip />
        <el-table-column label="来源" width="120">
          <template #default="{ row }">{{ SOURCE_TYPE_META[row.sourceType]?.label }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="TASK_STATUS_META[row.status]?.type" size="small">{{ TASK_STATUS_META[row.status]?.label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="180">
          <template #default="{ row }">
            <el-progress :percentage="row.progress || 0" :stroke-width="8" />
          </template>
        </el-table-column>
        <el-table-column label="已生成 / 总数" width="120">
          <template #default="{ row }">{{ row.done || 0 }} / {{ row.total || 0 }}</template>
        </el-table-column>
        <el-table-column label="创建时间" width="120">
          <template #default="{ row }">{{ formatDate(row.createdAt) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :disabled="!row.preview?.length" @click="openPreview(row)">预览入库</el-button>
            <el-button link type="warning" size="small" :disabled="row.status !== 'failed' || retryingId === row.id" @click="retry(row)">
              重试
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && filtered.length === 0" description="暂无生成任务" />
    </div>

    <el-dialog v-model="previewVisible" title="生成结果预览" width="680px">
      <el-alert v-if="currentTask?.error" :title="currentTask.error" type="error" show-icon style="margin-bottom: 12px" />
      <div v-for="(card, i) in currentPreview" :key="i" class="preview-item">
        <div><strong>{{ i + 1 }}. {{ card.question }}</strong></div>
        <div class="answer">{{ card.answer }}</div>
        <div v-if="card.source" class="source">出处：{{ card.source.docName }} · {{ card.source.chapter }}</div>
      </div>
      <el-empty v-if="currentPreview.length === 0" description="暂无可预览卡片" />
      <template #footer>
        <el-button @click="previewVisible = false">关闭</el-button>
        <el-button type="warning" :disabled="currentPreview.length === 0" @click="confirmCurrent">确认入库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import { formatDate, SOURCE_TYPE_META, TASK_STATUS_META } from '../utils/domain.js'

const loading = ref(false)
const tasks = ref([])
const statusFilter = ref('')
const sourceFilter = ref('')
const retryingId = ref(null)
const previewVisible = ref(false)
const currentTask = ref(null)
const currentPreview = ref([])
const pollTimer = ref(null)

const filtered = computed(() => tasks.value.filter((t) =>
  (!statusFilter.value || t.status === statusFilter.value) &&
  (!sourceFilter.value || t.sourceType === sourceFilter.value)
))

async function load() {
  loading.value = true
  try { tasks.value = await api.generation.tasks() } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

function openPreview(row) {
  currentTask.value = row
  currentPreview.value = JSON.parse(JSON.stringify(row.preview || []))
  previewVisible.value = true
}

async function confirmCurrent() {
  try {
    const res = await api.generation.confirm(currentTask.value.id, currentPreview.value)
    ElMessage.success(`已入库 ${res.count} 张闪卡`)
    previewVisible.value = false
    await load()
  } catch (e) { ElMessage.error(e.message) }
}

async function retry(row) {
  retryingId.value = row.id
  try {
    await api.generation.retry(row.id)
    ElMessage.success('任务已重新排队')
    await load()
    pollTimer.value = setInterval(async () => {
      const latest = await api.generation.task(row.id)
      const idx = tasks.value.findIndex((t) => t.id === row.id)
      if (idx >= 0) tasks.value.splice(idx, 1, latest)
      if (latest.status !== 'queued' && latest.status !== 'generating') { clearInterval(pollTimer.value); pollTimer.value = null }
    }, 800)
  } catch (e) { ElMessage.error(e.message) }
  finally { retryingId.value = null }
}

onMounted(load)
onBeforeUnmount(() => { if (pollTimer.value) clearInterval(pollTimer.value) })
</script>

<style scoped>
.toolbar { display: flex; gap: 10px; margin-bottom: 16px; }
.preview-item { border-bottom: 1px solid #E4E9F0; padding: 10px 0; font-size: 13px; line-height: 1.7; }
.answer { color: #475569; margin-top: 4px; }
.source { color: #B89A6A; font-size: 12px; margin-top: 4px; }
</style>
