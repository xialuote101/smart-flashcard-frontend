<template>
  <div class="study-shell">
    <div class="study-topbar">
      <div class="study-brand"><span class="brand-dot"></span><strong>智能闪卡 · 测验模式</strong></div>
      <div v-if="current" class="study-progress-text">
        <span>第 {{ index + 1 }} / {{ queue.length }} 题</span>
        <span class="streak">已答对 {{ liveCorrect }}</span>
      </div>
      <el-button v-else link type="primary" @click="$router.push('/review')">前往每日复习</el-button>
    </div>

    <div v-if="current" class="progress-track">
      <div class="progress-fill" :style="{ width: progressPercent + '%' }"></div>
    </div>

    <div v-if="!current" class="panel quiz-setup">
      <div class="setup-title">按知识集抽题自测</div>
      <p class="setup-desc">单选题与判断题即点即判分，问答题对照答案自评；测验结果不影响 SM-2 复习进度</p>
      <el-form label-position="top" inline @submit.prevent="startQuiz">
        <el-form-item label="知识集">
          <el-select v-model="form.setId" placeholder="选择知识集" style="width: 240px">
            <el-option v-for="s in sets" :key="s.id" :label="s.name" :value="s.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="题型">
          <el-select v-model="form.type" style="width: 150px">
            <el-option label="全部题型" value="all" />
            <el-option v-for="(meta, key) in CARD_TYPE_META" :key="key" :label="meta.label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="题量">
          <el-input-number v-model="form.count" :min="1" :max="50" />
        </el-form-item>
        <el-form-item label=" ">
          <el-button type="primary" :loading="loading" :disabled="loading" @click="startQuiz">开始测验</el-button>
        </el-form-item>
      </el-form>
      <div v-if="poolCount" class="hint">当前筛选条件下可用题目：{{ poolCount }} 张</div>
    </div>

    <div v-if="current" class="study-body">
      <StudyCard
        :card="current"
        :revealed="revealed"
        :selected="selected"
        :is-correct="isCorrect"
        @answer="submitChoice"
        @reveal="revealed = true"
      >
        <template #actions>
          <div v-if="!revealed" class="tip-line">选择题点选即判分；问答题先作答，再点「查看答案」</div>
          <div v-else-if="options.length" class="quiz-actions">
            <button type="button" class="next-btn" @click="next">下一题 →</button>
          </div>
          <div v-else class="self-rate-row">
            <span class="self-rate-label">对照答案后自评：</span>
            <button type="button" class="rate-btn rate-remember" @click="selfRate(true)">掌握</button>
            <button type="button" class="rate-btn rate-forgot" @click="selfRate(false)">未掌握</button>
          </div>
        </template>
      </StudyCard>
    </div>

    <div v-else-if="started" class="panel finish-panel">
      <el-result icon="success" title="测验完成"
        :sub-title="`共 ${summary.total} 题，答对 ${summary.correct} 题，正确率 ${summary.accuracy}%`">
        <template #extra>
          <el-button v-if="summary.wrong > 0" type="warning" @click="retryWrong">重做错题（{{ summary.wrong }}）</el-button>
          <el-button type="primary" @click="startQuiz">重新组卷</el-button>
          <el-button @click="$router.push('/review')">返回复习</el-button>
        </template>
      </el-result>
      <div v-if="summary.wrongCards.length" class="wrong-list">
        <h3 class="block-title">本次错题</h3>
        <div v-for="card in summary.wrongCards" :key="card.id" class="wrong-item">
          <div><strong>{{ card.question }}</strong></div>
          <div class="muted">参考答案：{{ card.answer }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import StudyCard from '../components/StudyCard.vue'
import { CARD_TYPE_META } from '../utils/domain.js'
import { buildQuizQueue, gradeChoice, judgeOptions, summarizeQuiz } from '../utils/quiz.js'

const sets = ref([])
const allCards = ref([])
const loading = ref(false)
const started = ref(false)
const queue = ref([])
const index = ref(0)
const selected = ref('')
const revealed = ref(false)
const isCorrect = ref(false)
const results = ref([])
const form = reactive({ setId: null, type: 'all', count: 10 })

const current = computed(() => queue.value[index.value] || null)
const options = computed(() => judgeOptions(current.value))
const summary = computed(() => summarizeQuiz(results.value))
const liveCorrect = computed(() => results.value.filter((r) => r.correct).length)
const poolCount = computed(() => buildQuizQueue(allCards.value, form).length)
const progressPercent = computed(() => {
  if (!queue.value.length) return 0
  return Math.round(((index.value + (revealed.value ? 0.6 : 0)) / queue.value.length) * 100)
})

async function loadPool() {
  loading.value = true
  try {
    sets.value = await api.sets.list()
    if (form.setId == null && sets.value.length) form.setId = sets.value[0].id
    allCards.value = form.setId ? await api.cards.list(form.setId) : []
  } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

async function startQuiz() {
  if (!form.setId) { ElMessage.warning('请选择知识集'); return }
  loading.value = true
  try {
    allCards.value = await api.cards.list(form.setId)
    queue.value = buildQuizQueue(allCards.value, form)
    started.value = true
    index.value = 0
    results.value = []
    resetQuestion()
    if (queue.value.length === 0) ElMessage.warning('当前条件下暂无可用题目')
  } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

function resetQuestion() {
  selected.value = ''
  revealed.value = false
  isCorrect.value = false
}

function submitChoice(option) {
  if (!current.value || revealed.value) return
  selected.value = option
  isCorrect.value = gradeChoice(current.value, option)
  revealed.value = true
  results.value.push({ card: current.value, correct: isCorrect.value })
}

function selfRate(correct) {
  if (!current.value || revealed.value) return
  isCorrect.value = correct
  revealed.value = true
  results.value.push({ card: current.value, correct })
}

function next() {
  index.value += 1
  resetQuestion()
}

function retryWrong() {
  queue.value = [...summary.value.wrongCards]
  index.value = 0
  results.value = []
  resetQuestion()
}

onMounted(loadPool)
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
.study-progress-text { display: flex; align-items: center; gap: 14px; font-size: 13px; font-weight: 700; color: #16324F; }
.streak { color: #B89A6A; font-weight: 600; }
.progress-track { height: 6px; border-radius: 999px; background: #E6ECF3; margin: 14px 4px 20px; overflow: hidden; }
.progress-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #B89A6A, #D8BE8F); transition: width 0.35s ease; }
.quiz-setup { margin-top: 20px; }
.setup-title { font-size: 18px; font-weight: 700; color: #16324F; }
.setup-desc { font-size: 13px; color: #64748B; margin: 6px 0 18px; }
.hint { font-size: 12px; color: #64748B; margin-top: 8px; }
.study-body { min-height: 420px; }
.tip-line { text-align: center; font-size: 12px; color: #94A3B8; letter-spacing: 0.04em; }
.quiz-actions { text-align: center; }
.next-btn {
  padding: 14px 48px; border: 0; border-radius: 999px; cursor: pointer;
  background: linear-gradient(135deg, #16324F, #23476B); color: #FFFFFF;
  font-family: inherit; font-size: 16px; font-weight: 700;
  box-shadow: 0 8px 20px rgba(22, 50, 79, 0.18);
}
.self-rate-row { display: flex; align-items: center; justify-content: center; gap: 12px; }
.self-rate-label { font-size: 13px; color: #64748B; }
.rate-btn {
  height: 46px; padding: 0 28px; border-radius: 14px; border: 1.5px solid transparent; cursor: pointer;
  font-family: inherit; font-size: 15px; font-weight: 700;
}
.rate-remember { background: #EAF0F6; color: #16324F; border-color: #C6D1DC; }
.rate-forgot { background: #FEF2F2; color: #B91C1C; border-color: #FECACA; }
.finish-panel { margin-top: 20px; }
.block-title { margin: 0 0 12px; font-size: 15px; color: #16324F; }
.wrong-list { margin-top: 20px; }
.wrong-item { border-bottom: 1px solid #E4E9F0; padding: 10px 0; font-size: 13px; line-height: 1.7; }
.muted { color: #64748B; }
</style>
