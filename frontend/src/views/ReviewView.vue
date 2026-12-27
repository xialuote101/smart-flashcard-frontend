<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">每日复习</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">查看正面 → 回忆 → 翻面看答案 → 四档自评；EF 与间隔由后端 SM-2 算法更新</p>
      </div>
      <el-radio-group v-model="mode" @change="switchMode">
        <el-radio-button value="daily">每日复习队列</el-radio-button>
        <el-radio-button value="wrong">错题 / 薄弱队列</el-radio-button>
      </el-radio-group>
    </div>

    <div class="stat-row">
      <div class="stat-card"><div class="stat-value">{{ summary.dueCount }}</div><div class="stat-label">待复习数量</div></div>
      <div class="stat-card"><div class="stat-value">{{ summary.streak }} 天</div><div class="stat-label">连续学习天数</div></div>
      <div class="stat-card"><div class="stat-value">{{ summary.wrongRatio }}%</div><div class="stat-label">错题占比</div></div>
      <div class="stat-card"><div class="stat-value">{{ completedCount }}</div><div class="stat-label">本次已评分数</div></div>
    </div>

    <div v-if="current" class="panel review-panel">
      <div class="review-meta">
        <el-tag effect="plain" size="small">{{ CARD_TYPE_META[current.type]?.label }}</el-tag>
        <span v-if="current.source" class="muted">出处：{{ current.source.docName }} · {{ current.source.chapter }}</span>
        <span class="muted">进度 {{ index + 1 }} / {{ queue.length }}</span>
      </div>

      <div class="flashcard-stage" @click="flipped = !flipped">
        <div class="flashcard-inner" :class="{ 'is-flipped': flipped }">
          <div class="flashcard-face front">
            <div class="face-tag">QUESTION · 正面</div>
            <div class="face-text">{{ current.question }}</div>
            <div class="flip-hint">点击卡片翻面查看答案</div>
          </div>
          <div class="flashcard-face back">
            <div class="face-tag" style="color: #B89A6A; opacity: 1">ANSWER · 背面</div>
            <div class="face-text">{{ current.answer }}</div>
            <div v-if="current.explanation" class="explanation">解析：{{ current.explanation }}</div>
            <div v-if="current.source?.excerpt" class="excerpt">原文片段：{{ current.source.excerpt }}</div>
            <div class="algo-meta">
              EF {{ current.ef ?? '—' }} · 间隔 {{ current.interval ?? 0 }} 天 · 重复 {{ current.repetitions ?? 0 }} 次
            </div>
          </div>
        </div>
      </div>

      <div class="rating-area">
        <el-button v-if="!flipped" type="primary" size="large" @click="flipped = true">翻面看答案</el-button>
        <template v-else>
          <div class="rating-title">这次回忆得怎么样？</div>
          <div class="rating-buttons">
            <el-button v-for="(meta, key) in RATING_META" :key="key" :type="meta.type" size="large"
              :loading="submitting" @click="rate(key)">
              {{ meta.label }}
            </el-button>
          </div>
          <div class="rating-hints">
            <span v-for="(meta, key) in RATING_META" :key="key">{{ meta.label }}：{{ meta.hint }}</span>
          </div>
        </template>
      </div>
      <el-alert v-if="lastFeedback" :title="lastFeedback" type="success" show-icon :closable="false" style="margin-top: 14px" />
    </div>

    <div v-else class="panel">
      <el-result icon="success" :title="mode === 'daily' ? '今日复习已完成' : '错题队列已清空'"
        sub-title="可以前往统计看板查看掌握度，或继续生成新的闪卡">
        <template #extra>
          <el-button type="primary" @click="$router.push('/stats')">查看统计看板</el-button>
          <el-button @click="load">重新加载队列</el-button>
        </template>
      </el-result>
    </div>

    <!-- 错题薄弱章节再次 AI 出题 -->
    <div class="panel reinforce-panel">
      <div class="page-header" style="margin-bottom: 12px">
        <div>
          <h2 class="page-title" style="font-size: 17px">薄弱章节强化出题</h2>
          <p class="page-subtitle">针对低分卡所属章节，让大模型重新生成题目并进入预览入库</p>
        </div>
      </div>
      <el-form :model="reinforceForm" label-position="top" inline @submit.prevent="regenerateChapter">
        <el-form-item label="知识集">
          <el-select v-model="reinforceForm.setId" placeholder="选择知识集" style="width: 220px">
            <el-option v-for="s in sets" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="薄弱章节">
          <el-input v-model="reinforceForm.chapter" placeholder="如：第2章 软件过程模型" style="width: 280px" />
        </el-form-item>
        <el-form-item label="数量">
          <el-input-number v-model="reinforceForm.count" :min="1" :max="30" />
        </el-form-item>
        <el-form-item label=" ">
          <el-button type="warning" :loading="submitting" @click="regenerateChapter">重新出题</el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import { CARD_TYPE_META, formatDate, RATING_META } from '../utils/domain.js'
import { validateCount, isBlank } from '../utils/validators.js'

const mode = ref('daily')
const queue = ref([])
const index = ref(0)
const flipped = ref(false)
const submitting = ref(false)
const completedCount = ref(0)
const lastFeedback = ref('')
const summary = reactive({ dueCount: 0, streak: 0, wrongRatio: 0 })
const sets = ref([])
const reinforceForm = reactive({ setId: null, chapter: '', count: 5 })

const current = computed(() => queue.value[index.value] || null)

async function load() {
  try {
    const [cards, dash, setList] = await Promise.all([
      mode.value === 'daily' ? api.review.dailyQueue() : api.review.wrongQueue(),
      api.stats.dashboard(),
      api.sets.list()
    ])
    queue.value = cards
    sets.value = setList
    Object.assign(summary, { dueCount: dash.dueCount, streak: dash.streak, wrongRatio: dash.wrongRatio })
    index.value = 0
    flipped.value = false
    completedCount.value = 0
    lastFeedback.value = ''
    if (reinforceForm.setId == null && setList.length) reinforceForm.setId = setList[0].id
  } catch (e) { ElMessage.error(e.message) }
}

function switchMode() { load() }

async function rate(rating) {
  if (!current.value || submitting.value) return
  submitting.value = true
  try {
    const res = await api.review.submitRating(current.value.id, rating)
    completedCount.value += 1
    lastFeedback.value = `${RATING_META[rating].label}：下次复习时间已更新为 ${formatDate(res.nextReviewTime)}${res.low ? '，已加入错题/薄弱队列' : ''}`
    index.value += 1
    flipped.value = false
    if (index.value >= queue.value.length) summary.dueCount = Math.max(0, summary.dueCount - completedCount.value)
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

async function regenerateChapter() {
  if (!reinforceForm.setId || isBlank(reinforceForm.chapter)) {
    ElMessage.warning('请选择知识集并填写薄弱章节'); return
  }
  const countError = validateCount(reinforceForm.count, 1, 30)
  if (countError) { ElMessage.warning(countError); return }
  submitting.value = true
  try {
    await api.review.regenerateChapter({ ...reinforceForm, chapter: reinforceForm.chapter.trim() })
    ElMessage.success('已提交强化出题任务，请到「生成任务」预览入库')
  } catch (e) { ElMessage.error(e.message) }
  finally { submitting.value = false }
}

onMounted(load)
</script>

<style scoped>
.stat-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }
.review-panel { max-width: 900px; margin: 0 auto; }
.review-meta { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; font-size: 12px; }
.muted { color: #64748B; }
.flip-hint { margin-top: 26px; font-size: 12px; color: #D8BE8F; letter-spacing: 0.1em; }
.explanation, .excerpt { margin-top: 14px; font-size: 13px; color: #64748B; max-width: 620px; line-height: 1.7; }
.algo-meta { margin-top: 18px; font-size: 12px; color: #B89A6A; }
.rating-area { text-align: center; margin-top: 24px; }
.rating-title { font-size: 14px; font-weight: 600; color: #16324F; margin-bottom: 14px; }
.rating-buttons { display: flex; justify-content: center; gap: 12px; flex-wrap: wrap; }
.rating-hints { display: flex; justify-content: center; gap: 16px; flex-wrap: wrap; margin-top: 12px; font-size: 11px; color: #94A3B8; }
.reinforce-panel { margin-top: 22px; }
</style>
