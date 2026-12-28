<template>
  <div class="study-card">
    <div class="study-card-top">
      <span class="type-pill">{{ CARD_TYPE_META[card.type]?.label || '闪卡' }}</span>
      <span v-if="card.source" class="source-text">{{ card.source.docName }} · {{ card.source.chapter }}</span>
    </div>

    <h2 class="study-question">{{ card.question }}</h2>

    <!-- 选择题：A/B/C/D 大按钮，点选即判分 -->
    <div v-if="options.length" class="option-list">
      <button
        v-for="(opt, i) in options"
        :key="opt"
        type="button"
        class="option-btn"
        :class="optionClass(opt)"
        :disabled="revealed || busy"
        @click="$emit('answer', opt)"
      >
        <span class="option-letter">{{ String.fromCharCode(65 + i) }}</span>
        <span class="option-text">{{ opt }}</span>
        <span v-if="revealed && opt === expected" class="option-mark ok">✓</span>
        <span v-else-if="revealed && opt === selected" class="option-mark bad">✕</span>
      </button>
    </div>

    <!-- 问答题：先自行回忆，再展开答案 -->
    <div v-else class="qa-area">
      <button v-if="!revealed" type="button" class="reveal-btn" :disabled="busy" @click="$emit('reveal')">
        查看答案
      </button>
      <div v-else class="answer-panel">
        <div class="answer-label">参考答案</div>
        <div class="answer-text">{{ card.answer }}</div>
      </div>
    </div>

    <!-- 即时反馈与解析 -->
    <div v-if="revealed" class="study-feedback">
      <div v-if="showVerdict && options.length" class="verdict" :class="isCorrect ? 'ok' : 'bad'">
        <span class="verdict-icon">{{ isCorrect ? '✓' : '✕' }}</span>
        <span>{{ isCorrect ? '回答正确' : '回答错误' }}</span>
        <span v-if="!isCorrect" class="verdict-detail">正确答案：{{ expected }}</span>
      </div>
      <div v-if="card.explanation" class="study-explanation"><strong>解析</strong>　{{ card.explanation }}</div>
      <div v-if="card.source?.excerpt" class="study-excerpt"><strong>原文</strong>　{{ card.source.excerpt }}</div>
      <div v-if="!options.length && !showVerdict" class="study-explanation">对照答案后，在下方选择掌握程度</div>
    </div>

    <div class="study-actions"><slot name="actions" /></div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { CARD_TYPE_META } from '../utils/domain.js'
import { expectedChoice, judgeOptions } from '../utils/quiz.js'

const props = defineProps({
  card: { type: Object, required: true },
  revealed: { type: Boolean, default: false },
  selected: { type: String, default: '' },
  isCorrect: { type: Boolean, default: false },
  showVerdict: { type: Boolean, default: true },
  busy: { type: Boolean, default: false }
})

defineEmits(['answer', 'reveal'])

const options = computed(() => judgeOptions(props.card))
const expected = computed(() => expectedChoice(props.card))

function optionClass(opt) {
  if (!props.revealed) return ''
  if (opt === expected.value) return 'is-correct'
  if (opt === props.selected) return 'is-wrong'
  return 'is-dim'
}
</script>

<style scoped>
.study-card {
  background: #FFFFFF;
  border-radius: 24px;
  padding: 36px 40px 32px;
  box-shadow: 0 14px 44px rgba(22, 50, 79, 0.09);
  border: 1px solid #E8EDF4;
}
.study-card-top { display: flex; align-items: center; gap: 12px; margin-bottom: 22px; flex-wrap: wrap; }
.type-pill {
  padding: 5px 14px; border-radius: 999px; font-size: 12px; font-weight: 700;
  background: #EAF0F6; color: #16324F; letter-spacing: 0.04em;
}
.source-text { font-size: 12px; color: #94A3B8; }
.study-question { margin: 0 0 28px; font-size: 24px; font-weight: 700; color: #16324F; line-height: 1.6; }

.option-list { display: flex; flex-direction: column; gap: 12px; }
.option-btn {
  width: 100%; min-height: 58px; display: flex; align-items: center; gap: 14px;
  padding: 10px 18px; text-align: left; cursor: pointer;
  background: #FFFFFF; border: 1.5px solid #DCE4EE; border-radius: 16px;
  font-family: inherit; font-size: 15px; font-weight: 600; color: #232B34;
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
}
.option-btn:hover:not(:disabled) { border-color: #16324F; background: #F7FAFD; transform: translateX(3px); }
.option-btn:disabled { cursor: default; }
.option-btn.is-correct { border-color: #16A34A; background: #ECFDF5; color: #14532D; }
.option-btn.is-wrong { border-color: #DC2626; background: #FEF2F2; color: #7F1D1D; }
.option-btn.is-dim { opacity: 0.5; }
.option-letter {
  width: 34px; height: 34px; flex: none; border-radius: 50%;
  background: #16324F; color: #FFFFFF; font-size: 14px; font-weight: 700;
  display: inline-flex; align-items: center; justify-content: center;
}
.option-btn.is-correct .option-letter { background: #16A34A; }
.option-btn.is-wrong .option-letter { background: #DC2626; }
.option-text { flex: 1; line-height: 1.5; }
.option-mark { font-size: 20px; font-weight: 800; }
.option-mark.ok { color: #16A34A; }
.option-mark.bad { color: #DC2626; }

.qa-area { text-align: center; padding: 10px 0 6px; }
.reveal-btn {
  padding: 14px 44px; border: 0; border-radius: 999px; cursor: pointer;
  background: linear-gradient(135deg, #16324F, #23476B); color: #FFFFFF;
  font-family: inherit; font-size: 16px; font-weight: 700; letter-spacing: 0.06em;
  box-shadow: 0 8px 20px rgba(22, 50, 79, 0.18);
}
.reveal-btn:hover { box-shadow: 0 10px 26px rgba(22, 50, 79, 0.26); }
.answer-panel {
  text-align: left; padding: 20px 24px; border-radius: 16px;
  background: #FBF7F0; border-left: 4px solid #B89A6A;
}
.answer-label { font-size: 12px; font-weight: 700; color: #B89A6A; letter-spacing: 0.1em; margin-bottom: 8px; }
.answer-text { font-size: 18px; font-weight: 600; color: #16324F; line-height: 1.7; }

.study-feedback { margin-top: 22px; }
.verdict {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px;
  border-radius: 14px; font-size: 15px; font-weight: 700;
}
.verdict.ok { background: #ECFDF5; color: #15803D; }
.verdict.bad { background: #FEF2F2; color: #B91C1C; }
.verdict-icon { font-size: 18px; }
.verdict-detail { font-weight: 500; font-size: 13px; margin-left: auto; }
.study-explanation, .study-excerpt {
  margin-top: 12px; font-size: 13px; line-height: 1.75; color: #64748B;
}
.study-explanation strong, .study-excerpt strong { color: #16324F; }
.study-actions { margin-top: 26px; }
</style>
