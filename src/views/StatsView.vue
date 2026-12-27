<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">学习统计看板</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">打卡日历、复习数量、记忆评分分布、掌握度与错题占比</p>
      </div>
      <el-button @click="load">刷新数据</el-button>
    </div>

    <div class="stat-row">
      <div class="stat-card"><div class="stat-value">{{ data.streak }} 天</div><div class="stat-label">连续学习天数</div></div>
      <div class="stat-card"><div class="stat-value">{{ data.dueCount }}</div><div class="stat-label">待复习数量</div></div>
      <div class="stat-card"><div class="stat-value">{{ data.todayReviewed }}</div><div class="stat-label">今日复习数量</div></div>
      <div class="stat-card"><div class="stat-value">{{ data.todayAccuracy }}%</div><div class="stat-label">今日正确率</div></div>
      <div class="stat-card"><div class="stat-value">{{ data.wrongRatio }}%</div><div class="stat-label">错题占比</div></div>
    </div>

    <div class="panel" style="margin-bottom: 20px">
      <h3 class="block-title">打卡日历（近 28 天）</h3>
      <div class="calendar-grid">
        <div v-for="day in calendarDays" :key="day.date" class="calendar-cell"
          :style="{ backgroundColor: dayColor(day.count) }" :title="`${day.date}：复习 ${day.count} 张`">
          <span>{{ day.date.slice(8) }}</span>
        </div>
      </div>
      <div class="calendar-legend">
        <span>少</span>
        <i v-for="n in 4" :key="n" :style="{ backgroundColor: dayColor((n - 1) * 8) }"></i>
        <span>多</span>
      </div>
    </div>

    <div class="chart-grid">
      <div class="panel">
        <h3 class="block-title">每日复习数量与正确率</h3>
        <ChartBox :option="dailyOption" :height="260" />
      </div>
      <div class="panel">
        <h3 class="block-title">记忆评分分布</h3>
        <ChartBox :option="ratingOption" :height="260" />
      </div>
      <div class="panel">
        <h3 class="block-title">知识集掌握度（雷达图）</h3>
        <ChartBox :option="radarOption" :height="280" />
      </div>
      <div class="panel">
        <h3 class="block-title">章节掌握度热力图</h3>
        <ChartBox :option="heatmapOption" :height="280" />
      </div>
      <div class="panel">
        <h3 class="block-title">错题占比</h3>
        <ChartBox :option="wrongPieOption" :height="260" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client.js'
import ChartBox from '../components/ChartBox.vue'

const loading = ref(false)
const data = reactive({
  streak: 0, dueCount: 0, todayReviewed: 0, todayAccuracy: 0, wrongRatio: 0,
  daily: [], perSet: [], chapters: []
})

const COLORS = ['#16324F', '#B89A6A', '#5B83A8', '#D8BE8F', '#94A3B8']

function dayColor(count) {
  if (!count) return '#F1F4F8'
  if (count < 10) return '#F5E9D4'
  if (count < 16) return '#E1C89B'
  if (count < 22) return '#C7A571'
  return '#B89A6A'
}

const calendarDays = computed(() => {
  const map = Object.fromEntries((data.daily || []).map((d) => [d.date, d.reviewedCount]))
  const days = []
  for (let i = 27; i >= 0; i--) {
    const d = new Date()
    d.setDate(d.getDate() - i)
    const key = d.toISOString().slice(0, 10)
    days.push({ date: key, count: map[key] || 0 })
  }
  return days
})

const dailyOption = computed(() => {
  const daily = data.daily || []
  return {
    color: COLORS,
    tooltip: { trigger: 'axis' },
    legend: { data: ['复习数量', '正确率'] },
    grid: { left: 42, right: 42, top: 44, bottom: 30 },
    xAxis: { type: 'category', data: daily.map((d) => d.date.slice(5)) },
    yAxis: [
      { type: 'value', name: '张' },
      { type: 'value', name: '%', max: 100 }
    ],
    series: [
      { name: '复习数量', type: 'bar', data: daily.map((d) => d.reviewedCount), itemStyle: { borderRadius: [6, 6, 0, 0] } },
      { name: '正确率', type: 'line', yAxisIndex: 1, smooth: true, data: daily.map((d) => Math.round((d.accuracy || 0) * 100)) }
    ]
  }
})

const ratingOption = computed(() => {
  const daily = data.daily || []
  return {
    color: ['#D9534F', '#B89A6A', '#5B83A8', '#16324F'],
    tooltip: { trigger: 'axis' },
    legend: { data: ['忘记', '模糊', '记得', '简单'] },
    grid: { left: 42, right: 18, top: 44, bottom: 30 },
    xAxis: { type: 'category', data: daily.map((d) => d.date.slice(5)) },
    yAxis: { type: 'value' },
    series: ['forgot', 'vague', 'remember', 'easy'].map((key, i) => ({
      name: ['忘记', '模糊', '记得', '简单'][i],
      type: 'bar', stack: 'rating',
      data: daily.map((d) => d.ratings?.[key] || 0)
    }))
  }
})

const radarOption = computed(() => {
  const sets = data.perSet || []
  return {
    color: COLORS,
    tooltip: {},
    radar: {
      indicator: sets.map((s) => ({ name: s.name, max: 100 })),
      radius: '65%'
    },
    series: [{ type: 'radar', data: [{ value: sets.map((s) => s.mastery), name: '掌握度' }] }]
  }
})

const heatmapOption = computed(() => {
  const chapters = data.chapters || []
  return {
    tooltip: { position: 'top' },
    grid: { left: 160, right: 30, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: ['掌握度'], splitArea: { show: true } },
    yAxis: { type: 'category', data: chapters.map((c) => c.chapter), inverse: true },
    visualMap: {
      min: 0, max: 100, calculable: true, orient: 'horizontal', left: 'center', bottom: 0,
      inRange: { color: ['#F5E9D4', '#D8BE8F', '#B89A6A', '#16324F'] }
    },
    series: [{
      type: 'heatmap',
      data: chapters.map((c, i) => [0, i, c.mastery]),
      label: { show: true, formatter: (p) => `${p.value[2]}%` }
    }]
  }
})

const wrongPieOption = computed(() => ({
  color: ['#B89A6A', '#E8EDF3'],
  tooltip: { trigger: 'item', formatter: '{b}: {d}%' },
  series: [{
    type: 'pie', radius: ['48%', '70%'],
    data: [
      { name: '错题 / 薄弱卡', value: data.wrongRatio },
      { name: '其余卡片', value: Math.max(0, 100 - data.wrongRatio) }
    ],
    label: { formatter: '{b} {d}%' }
  }]
}))

async function load() {
  loading.value = true
  try {
    const dash = await api.stats.dashboard()
    Object.assign(data, dash)
  } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

onMounted(load)
</script>

<style scoped>
.stat-row { display: grid; grid-template-columns: repeat(5, 1fr); gap: 14px; margin-bottom: 20px; }
.block-title { margin: 0 0 16px; font-size: 15px; color: #16324F; font-weight: 700; }
.calendar-grid { display: grid; grid-template-columns: repeat(14, 1fr); gap: 6px; }
.calendar-cell {
  aspect-ratio: 1.6; border-radius: 8px; display: flex; align-items: center; justify-content: center;
  font-size: 11px; color: #475569;
}
.calendar-legend { display: flex; align-items: center; justify-content: flex-end; gap: 6px; margin-top: 12px; font-size: 11px; color: #64748B; }
.calendar-legend i { width: 14px; height: 14px; border-radius: 4px; display: inline-block; }
.chart-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; }
</style>
