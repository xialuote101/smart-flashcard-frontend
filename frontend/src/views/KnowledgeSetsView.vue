<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">知识集</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">按课程或考试整理资料，统一生成与复习闪卡</p>
      </div>
      <div class="header-actions">
        <el-button type="primary" @click="openCreate">新建知识集</el-button>
        <el-button @click="$router.push('/create')">进入 AI 制卡</el-button>
      </div>
    </div>

    <div class="panel">
      <div class="toolbar">
        <el-input v-model="keyword" placeholder="搜索知识集名称、分类或标签" clearable style="width: 320px" />
        <el-select v-model="categoryFilter" placeholder="全部分类" clearable style="width: 150px">
          <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
        </el-select>
      </div>
      <el-table :data="filtered" v-loading="loading" stripe>
        <el-table-column prop="name" label="名称" min-width="180">
          <template #default="{ row }">
            <el-link type="primary" @click="$router.push(`/sets/${row.id}`)">{{ row.name }}</el-link>
          </template>
        </el-table-column>
        <el-table-column prop="category" label="分类" width="110" />
        <el-table-column label="标签" min-width="160">
          <template #default="{ row }">
            <el-tag v-for="t in row.tags || []" :key="t" size="small" effect="plain" style="margin-right: 6px">{{ t }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="220" show-overflow-tooltip />
        <el-table-column label="可见性" width="100">
          <template #default="{ row }">
            <el-tag :type="row.isPublic ? 'success' : 'info'" size="small">{{ row.isPublic ? '公开' : '私有' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="$router.push(`/sets/${row.id}`)">闪卡</el-button>
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" size="small" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!loading && filtered.length === 0" description="暂无知识集，点击右上角新建" />
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑知识集' : '新建知识集'" width="520px">
      <el-form label-position="top" :model="form" @submit.prevent="save">
        <el-form-item label="名称" :error="errors.name">
          <el-input v-model="form.name" placeholder="如：软件工程期末" />
        </el-form-item>
        <el-form-item label="分类">
          <el-select v-model="form.category" style="width: 100%">
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="标签" :error="errors.tags">
          <el-select v-model="form.tags" multiple filterable allow-create default-first-option placeholder="输入后回车可新建标签">
            <el-option v-for="t in ['期末', '考研', '考证', '教材章节']" :key="t" :label="t" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述" :error="errors.description">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="简要说明知识集用途" />
        </el-form-item>
        <el-form-item label="公开设置">
          <el-switch v-model="form.isPublic" active-text="公开（需管理员审核）" inactive-text="仅自己可见" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api/client.js'
import { validateKnowledgeSet } from '../utils/validators.js'

const categories = ['专业课', '公共课', '考证', '考研', '其他']
const loading = ref(false)
const saving = ref(false)
const sets = ref([])
const keyword = ref('')
const categoryFilter = ref('')
const dialogVisible = ref(false)
const editingId = ref(null)
const form = reactive({ name: '', category: '专业课', tags: [], description: '', isPublic: false })
const errors = reactive({})

const filtered = computed(() => sets.value.filter((s) => {
  const kw = keyword.value.trim().toLowerCase()
  const matchKw = !kw || [s.name, s.category, s.description, ...(s.tags || [])].join(' ').toLowerCase().includes(kw)
  const matchCat = !categoryFilter.value || s.category === categoryFilter.value
  return matchKw && matchCat
}))

async function load() {
  loading.value = true
  try { sets.value = await api.sets.list() } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

function resetForm() {
  Object.keys(errors).forEach((k) => delete errors[k])
  Object.assign(form, { name: '', category: '专业课', tags: [], description: '', isPublic: false })
}

function openCreate() { editingId.value = null; resetForm(); dialogVisible.value = true }
function openEdit(row) {
  editingId.value = row.id
  resetForm()
  Object.assign(form, { name: row.name, category: row.category, tags: [...(row.tags || [])], description: row.description || '', isPublic: Boolean(row.isPublic) })
  dialogVisible.value = true
}

async function save() {
  Object.keys(errors).forEach((k) => delete errors[k])
  Object.assign(errors, validateKnowledgeSet(form))
  if (Object.keys(errors).length > 0) return
  saving.value = true
  try {
    const payload = { ...form, name: form.name.trim(), description: form.description.trim() }
    if (editingId.value) await api.sets.update(editingId.value, payload)
    else await api.sets.create(payload)
    ElMessage.success(editingId.value ? '已更新' : '已创建')
    dialogVisible.value = false
    await load()
  } catch (e) { ElMessage.error(e.message) }
  finally { saving.value = false }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`删除知识集「${row.name}」及其闪卡？此操作不可撤销。`, '确认删除', { type: 'warning' })
    await api.sets.remove(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e.message || '删除失败') }
}

onMounted(load)
</script>

<style scoped>
.header-actions { display: flex; gap: 10px; }
.toolbar { display: flex; gap: 12px; margin-bottom: 16px; }
</style>
