<template>
  <div class="study-shell">
    <div class="study-topbar">
      <div class="study-brand"><span class="brand-dot"></span><strong>智能闪卡 · 沉浸复习</strong></div>
      <div class="mode-switch">
        <button type="button" :class="['mode-btn', { active: mode === 'daily' }]" @click="switchMode('daily')">每日复习</button>
        <button type="button" :class="['mode-btn', { active: mode === 'wrong' }]" @click="switchMode('wrong')">错题薄弱</button>
      </div>
      <div class="study-progress-text">
        <span v-if="current">{{ index + 1 }} / {{ queue.length }}</span>
        <span class="streak">连续 {{ summary.streak }} 天</span>
      </div>
    </div>

    <div class="progress-track">
      <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
    </div>

    <div v-if="current" class="study-body">
      <StudyCard
        :card="current"
        :revealed="revealed"
        :selected="selected"
        :is-correct="isCorrect"
        :busy="submitting"
        @answer="onAnswer"
        @reveal="onReveal"
      >
        <template #actions>
          <div v-if="!revealed" class="tip-line">选择题点选即判分；问答题先回忆，再查看答案</div>
          <template v-else>
            <div class="rate-title">这次掌握得怎么样？</div>
            <div class="rate-row">
              <button
                v-for="(meta, key) in RATING_META"
                :key="key"
                type="button"
                class="rate-btn"
                :class="'rate-' + key"
                :disabled="submitting"
                @click="rate(key)"
              >{{ meta.label }}</button>
            </div>
            <div v-if="lastFeedback" class="next-hint">{{ lastFeedback }}</div>
          </template>
        </template>
      </StudyCard>
    </div>

    <div v-else class="panel finish-panel">
      <el-result icon="success" :title="mode === 'daily' ? '今日复习已完成' : '错题队列已清空'"
        sub-title="可以前往统计看板查看掌握度，或继续生成新的闪卡">
        <template #extra>
          <el-button type="primary" @click="$router.push('/stats')">查看统计看板</el-button>
          <el-button @click="load">重新加载队列</el-button>
        </template>
      </el-result>
    </div>

    <el-collapse class="reinforce-collapse">
      <el-collapse-item title="薄弱章节强化出题（针对低分卡所属章节重新生成）" name="1">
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
      </el-collapse-item>
    </el-collapse>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import StudyCard from '../components/StudyCard.vue'
import { formatDate, RATING_META } from '../utils/domain.js'
import { gradeChoice } from '../utils/quiz.js'
import { validateCount, isBlank } from '../utils/validators.js'

const mode = ref('daily')
const queue = ref([])
const index = ref(0)
const revealed = ref(false)
const selected = ref('')
const isCorrect = ref(false)
const submitting = ref(false)
const completedCount = ref(0)
const lastFeedback = ref('')
const summary = reactive({ dueCount: 0, streak: 0, wrongRatio: 0 })
const sets = ref([])
const reinforceForm = reactive({ setId: null, chapter: '', count: 5 })

const current = computed(() => queue.value[index.value] || null)
const progressPercent = computed(() => {
  if (!queue.value.length) return 0
  return Math.round(((index.value + (revealed.value ? 0.6 : 0)) / queue.value.length) * 100)
})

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
    resetQuestion()
    completedCount.value = 0
    if (reinforceForm.setId == null && setList.length) reinforceForm.setId = setList[0].id
  } catch (e) { ElMessage.error(e.message) }
}

function resetQuestion() {
  revealed.value = false
  selected.value = ''
  isCorrect.value = false
  lastFeedback.value = ''
}

function switchMode(nextMode) {
  mode.value = nextMode
  load()
}

function onAnswer(option) {
  if (!current.value || revealed.value) return
  selected.value = option
  isCorrect.value = gradeChoice(current.value, option)
  revealed.value = true
}

function onReveal() {
  revealed.value = true
  isCorrect.value = false
}

async function rate(rating) {
  if (!current.value || submitting.value) return
  submitting.value = true
  try {
    const res = await api.review.submitRating(current.value.id, rating)
    completedCount.value += 1
    lastFeedback.value = `${RATING_META[rating].label}：下次复习 ${formatDate(res.nextReviewTime)}${res.low ? '，已加入错题/薄弱队列' : ''}`
    index.value += 1
    resetQuestion()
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
.study-shell { max-width: 780px; margin: 0 auto; padding-bottom: 20px; }
.study-topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  background: #FFFFFF; border: 1px solid #E8EDF4; border-radius: 999px;
  padding: 8px 18px; box-shadow: 0 4px 16px rgba(22, 50, 79, 0.05);
}
.study-brand { display: flex; align-items: center; gap: 8px; font-size: 14px; color: #16324F; }
.brand-dot { width: 9px; height: 9px; border-radius: 50%; background: #B89A6A; }
.mode-switch { display: flex; gap: 4px; background: #F1F5F9; padding: 4px; border-radius: 999px; }
.mode-btn {
  border: 0; background: transparent; padding: 7px 18px; border-radius: 999px;
  font-family: inherit; font-size: 13px; font-weight: 600; color: #64748B; cursor: pointer;
}
.mode-btn.active { background: #16324F; color: #FFFFFF; }
.study-progress-text { display: flex; align-items: center; gap: 14px; font-size: 13px; font-weight: 700; color: #16324F; }
.streak { color: #B89A6A; font-weight: 600; }
.progress-track { height: 6px; border-radius: 999px; background: #E6ECF3; margin: 14px 4px 20px; overflow: hidden; }
.progress-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #B89A6A, #D8BE8F); transition: width 0.35s ease; }
.study-body { min-height: 420px; }
.tip-line { text-align: center; font-size: 12px; color: #94A3B8; letter-spacing: 0.04em; }
.rate-title { text-align: center; font-size: 13px; font-weight: 700; color: #64748B; margin-bottom: 14px; }
.rate-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.rate-btn {
  height: 52px; border-radius: 14px; border: 1.5px solid transparent; cursor: pointer;
  font-family: inherit; font-size: 15px; font-weight: 700; transition: transform 0.16s ease;
}
.rate-btn:hover:not(:disabled) { transform: translateY(-2px); }
.rate-btn:disabled { opacity: 0.6; cursor: default; }
.rate-forgot { background: #FEF2F2; color: #B91C1C; border-color: #FECACA; }
.rate-vague { background: #FFFBEB; color: #B45309; border-color: #FDE68A; }
.rate-remember { background: #EAF0F6; color: #16324F; border-color: #C6D1DC; }
.rate-easy { background: #ECFDF5; color: #15803D; border-color: #BBF7D0; }
.next-hint { text-align: center; font-size: 12px; color: #94A3B8; margin-top: 12px; }
.finish-panel { margin-top: 20px; }
.reinforce-collapse { margin-top: 24px; }
</style>
