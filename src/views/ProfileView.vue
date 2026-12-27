<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title">个人信息</h1>
        <div class="gold-divider"></div>
        <p class="page-subtitle">修改昵称与联系邮箱；角色由管理员在后台维护</p>
      </div>
    </div>
    <div class="panel" style="max-width: 560px">
      <el-form label-position="top" :model="form" @submit.prevent="save">
        <el-form-item label="用户名">
          <el-input :model-value="auth.user?.username" disabled />
        </el-form-item>
        <el-form-item label="角色">
          <el-tag type="primary">{{ auth.isAdmin ? '管理员' : '普通学生' }}</el-tag>
        </el-form-item>
        <el-form-item label="昵称" :error="errors.nickname">
          <el-input v-model="form.nickname" placeholder="请输入昵称" />
        </el-form-item>
        <el-form-item label="邮箱" :error="errors.email">
          <el-input v-model="form.email" placeholder="请输入邮箱" />
        </el-form-item>
        <el-button type="primary" :loading="saving" @click="save">保存修改</el-button>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth.js'
import { validateProfile } from '../utils/validators.js'

const auth = useAuthStore()
const saving = ref(false)
const form = reactive({ nickname: '', email: '' })
const errors = reactive({})

onMounted(async () => {
  if (!auth.user) await auth.loadProfile()
  form.nickname = auth.user?.nickname || ''
  form.email = auth.user?.email || ''
})

async function save() {
  Object.keys(errors).forEach((k) => delete errors[k])
  Object.assign(errors, validateProfile(form))
  if (Object.keys(errors).length > 0) return
  saving.value = true
  try {
    await auth.updateProfile({ nickname: form.nickname.trim(), email: form.email.trim() })
    ElMessage.success('个人信息已更新')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}
</script>
