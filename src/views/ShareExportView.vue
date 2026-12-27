<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">分享与导出</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">知识集公开与分享码、导出 JSON / Excel（CSV 兼容）/ 打印版闪卡</p>
      </div>
    </div>

    <div class="panel">
      <el-form label-position="top">
        <el-form-item label="选择知识集">
          <el-select v-model="setId" placeholder="请选择知识集" style="width: 320px" @change="onSetChange">
            <el-option v-for="s in sets" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
      </el-form>

      <el-divider content-position="left">公开与分享</el-divider>
      <div class="share-row">
        <div>
          <div class="share-label">公开状态</div>
          <el-tag :type="currentSet?.isPublic ? 'success' : 'info'">
            {{ currentSet?.isPublic ? '已公开' : '私有' }}
          </el-tag>
          <span class="hint">公开内容需管理员审核</span>
        </div>
        <div>
          <div class="share-label">分享码</div>
          <el-input v-model="shareCode" readonly style="width: 220px" placeholder="尚未生成" />
        </div>
        <div class="share-actions">
          <el-button type="primary" :disabled="!setId" @click="createShare">生成 / 获取分享码</el-button>
          <el-button :disabled="!shareCode" @click="copyShare">复制分享码</el-button>
        </div>
      </div>

      <el-divider content-position="left">导出闪卡</el-divider>
      <div class="export-row">
        <el-button type="primary" :disabled="!setId || cards.length === 0" @click="exportJson(cards, setName)">
          导出 JSON
        </el-button>
        <el-button type="warning" :disabled="!setId || cards.length === 0" @click="exportExcelCsv(cards, setName)">
          导出 Excel（CSV）
        </el-button>
        <el-button :disabled="!setId || cards.length === 0" @click="printMode = !printMode">
          {{ printMode ? '收起打印版' : '预览打印版' }}
        </el-button>
        <el-button v-if="printMode" type="primary" plain @click="print">打印</el-button>
        <span class="hint">共 {{ cards.length }} 张闪卡</span>
      </div>
    </div>

    <div v-if="printMode" class="panel print-area">
      <h2 class="print-title">{{ setName }} · 闪卡打印版</h2>
      <div v-for="(card, i) in cards" :key="card.id" class="print-card">
        <div class="print-head">
          <strong>{{ i + 1 }}. {{ card.question }}</strong>
          <el-tag size="small" effect="plain">{{ CARD_TYPE_META[card.type]?.label }}</el-tag>
        </div>
        <div class="print-answer">答案：{{ card.answer }}</div>
        <div v-if="card.explanation" class="print-extra">解析：{{ card.explanation }}</div>
        <div v-if="card.source" class="print-extra">出处：{{ card.source.docName }} · {{ card.source.chapter }} · {{ card.source.excerpt }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import { CARD_TYPE_META } from '../utils/domain.js'
import { exportExcelCsv, exportJson } from '../utils/export.js'

const sets = ref([])
const setId = ref(null)
const cards = ref([])
const shareCode = ref('')
const printMode = ref(false)

const currentSet = computed(() => sets.value.find((s) => s.id === setId.value))
const setName = computed(() => currentSet.value?.name || 'flashcards')

async function onSetChange() {
  shareCode.value = ''
  printMode.value = false
  if (!setId.value) { cards.value = []; return }
  cards.value = await api.share.export(setId.value)
}

async function createShare() {
  try {
    const res = await api.share.create(setId.value)
    shareCode.value = res.code
    const list = await api.sets.list()
    sets.value = list
    ElMessage.success('分享码已生成')
  } catch (e) { ElMessage.error(e.message) }
}

async function copyShare() {
  try {
    await navigator.clipboard.writeText(shareCode.value)
    ElMessage.success('已复制分享码')
  } catch (e) { ElMessage.warning('复制失败，请手动选中复制') }
}

function print() { window.print() }

onMounted(async () => {
  try {
    sets.value = await api.sets.list()
    if (sets.value.length) { setId.value = sets.value[0].id; await onSetChange() }
  } catch (e) { ElMessage.error(e.message) }
})
</script>

<style scoped>
.share-row { display: flex; align-items: flex-end; gap: 36px; flex-wrap: wrap; }
.share-label { font-size: 12px; color: #64748B; margin-bottom: 8px; }
.share-actions, .export-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.export-row { margin-top: 4px; }
.hint { font-size: 12px; color: #64748B; margin-left: 6px; }
.print-area { margin-top: 20px; }
.print-title { margin: 0 0 18px; font-size: 18px; color: #16324F; }
.print-card { border: 1px solid #E4E9F0; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; }
.print-head { display: flex; justify-content: space-between; gap: 12px; color: #16324F; }
.print-answer { margin-top: 8px; font-size: 13px; }
.print-extra { margin-top: 4px; font-size: 12px; color: #64748B; }
</style>
