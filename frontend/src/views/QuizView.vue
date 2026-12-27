<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">测验模式</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">按知识集抽题自测：单选与判断自动判分，问答对照答案自评；测验结果不影响 SM-2 复习进度</p>
      </div>
      <el-button @click="$router.push('/review')">前往每日复习</el-button>
    </div>

    <div class="panel">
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

    <template v-if="queue.length > 0">
      <div v-if="current" class="panel quiz-panel">
        <div class="quiz-meta">
          <el-tag effect="plain" size="small">{{ CARD_TYPE_META[current.type]?.label }}</el-tag>
          <span class="muted">第 {{ index + 1 }} / {{ queue.length }} 题</span>
          <span v-if="current.source" class="muted">出处：{{ current.source.docName }} · {{ current.source.chapter }}</span>
        </div>
        <h2 class="quiz-question">{{ current.question }}</h2>

        <el-radio-group v-if="options.length > 0" v-model="selected" :disabled="revealed" class="quiz-options">
          <el-radio v-for="opt in options" :key="opt" :value="opt" border>{{ opt }}</el-radio>
        </el-radio-group>

        <div v-else class="qa-input">
          <el-input v-model="typedAnswer" type="textarea" :rows="3" placeholder="先自行作答，再点击「显示答案」对照自评" :disabled="revealed" />
        </div>

        <div class="quiz-actions">
          <template v-if="!revealed">
            <el-button v-if="options.length > 0" type="primary" :disabled="!selected" @click="submitChoice">提交答案</el-button>
            <el-button v-else type="primary" @click="revealed = true">显示答案</el-button>
          </template>
          <template v-else>
            <el-tag :type="isCorrect ? 'success' : 'danger'" effect="dark" size="large">
              {{ isCorrect ? '答对了' : '未答对' }}
            </el-tag>
            <el-button type="primary" @click="next">下一题</el-button>
          </template>
        </div>

        <div v-if="revealed" class="answer-box">
          <div><strong>参考答案：</strong>{{ current.answer }}</div>
          <div v-if="current.explanation"><strong>解析：</strong>{{ current.explanation }}</div>
          <div v-if="current.source?.excerpt" class="muted">原文片段：{{ current.source.excerpt }}</div>
          <div v-if="options.length === 0" class="self-rate">
            <span>对照答案后自评：</span>
            <el-button size="small" type="success" plain @click="selfRate(true)">掌握</el-button>
            <el-button size="small" type="danger" plain @click="selfRate(false)">未掌握</el-button>
          </div>
        </div>
      </div>

      <div v-else class="panel">
        <el-result icon="success" title="测验完成" :sub-title="`共 ${summary.total} 题，答对 ${summary.correct} 题，正确率 ${summary.accuracy}%`">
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
    </template>

    <div v-else-if="started" class="panel">
      <el-empty description="当前筛选条件下暂无题目，请调整知识集或题型" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import { CARD_TYPE_META } from '../utils/domain.js'
import { buildQuizQueue, gradeChoice, judgeOptions, summarizeQuiz } from '../utils/quiz.js'

const sets = ref([])
const allCards = ref([])
const loading = ref(false)
const started = ref(false)
const queue = ref([])
const index = ref(0)
const selected = ref('')
const typedAnswer = ref('')
const revealed = ref(false)
const isCorrect = ref(false)
const results = ref([])
const form = reactive({ setId: null, type: 'all', count: 10 })

const current = computed(() => queue.value[index.value] || null)
const options = computed(() => judgeOptions(current.value))
const summary = computed(() => summarizeQuiz(results.value))
const poolCount = computed(() => buildQuizQueue(allCards.value, form).length)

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
  typedAnswer.value = ''
  revealed.value = false
  isCorrect.value = false
}

function submitChoice() {
  if (!current.value || !selected.value) return
  isCorrect.value = gradeChoice(current.value, selected.value)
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
.hint { font-size: 12px; color: #64748B; margin-top: 8px; }
.quiz-panel { max-width: 900px; margin: 20px auto 0; }
.quiz-meta { display: flex; align-items: center; gap: 14px; font-size: 12px; margin-bottom: 14px; }
.muted { color: #64748B; }
.quiz-question { margin: 0 0 22px; font-size: 19px; color: #16324F; line-height: 1.6; }
.quiz-options { display: flex; flex-direction: column; gap: 10px; align-items: stretch; }
.quiz-actions { display: flex; align-items: center; gap: 16px; margin-top: 22px; }
.answer-box { margin-top: 20px; padding: 14px 16px; border-radius: 12px; background: #FBF8F2; border: 1px solid #E9D9BC; font-size: 13px; line-height: 1.8; color: #232B34; }
.self-rate { display: flex; align-items: center; gap: 10px; margin-top: 10px; }
.block-title { margin: 0 0 12px; font-size: 15px; color: #16324F; }
.wrong-list { margin-top: 20px; }
.wrong-item { border-bottom: 1px solid #E4E9F0; padding: 10px 0; font-size: 13px; line-height: 1.7; }
</style>
