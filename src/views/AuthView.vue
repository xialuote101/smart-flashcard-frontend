<template>
  <div class="auth-page">
    <div class="auth-hero">
      <div class="hero-mark">智</div>
      <h1>基于大模型与间隔重复的<br>智能闪卡学习系统</h1>
      <p>文本粘贴 · 文档整书导入 · 关键词检索<br>统一生成结构化闪卡，按 SM-2 记忆曲线安排每日复习</p>
      <div class="hero-tags">
        <span>AI 出题</span><span>间隔重复</span><span>错题强化</span><span>统计看板</span>
      </div>
    </div>

    <div class="auth-panel">
      <div class="auth-tabs">
        <button :class="['tab-btn', { active: isLogin }]" @click="switchMode('login')">登录</button>
        <button :class="['tab-btn', { active: !isLogin }]" @click="switchMode('register')">注册</button>
      </div>
      <h2 class="auth-title">{{ isLogin ? '欢迎回来' : '创建账号' }}</h2>
      <p class="auth-sub">{{ isLogin ? '登录后继续你的每日复习计划' : '开始把课程资料整理成会复习的闪卡' }}</p>

      <el-form :model="form" label-position="top" @submit.prevent="submit">
        <el-form-item label="用户名" :error="errors.username">
          <el-input v-model="form.username" placeholder="3–20 位字母、数字或下划线" size="large" />
        </el-form-item>
        <el-form-item v-if="!isLogin" label="昵称" :error="errors.nickname">
          <el-input v-model="form.nickname" placeholder="选填" size="large" />
        </el-form-item>
        <el-form-item label="密码" :error="errors.password">
          <el-input v-model="form.password" type="password" show-password placeholder="6–32 位" size="large" />
        </el-form-item>
        <el-form-item v-if="!isLogin" label="确认密码" :error="errors.confirmPassword">
          <el-input v-model="form.confirmPassword" type="password" show-password placeholder="再次输入密码" size="large" />
        </el-form-item>
        <el-button type="primary" size="large" class="submit-btn" :loading="loading" @click="submit">
          {{ isLogin ? '登录' : '注册并登录' }}
        </el-button>
      </el-form>

      <div v-if="isLogin" class="demo-box">
        <span>演示账号：demo / 123456</span>
        <el-button type="warning" size="small" plain @click="quickDemo">一键填入并登录</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth.js'
import { isMockMode } from '../api/client.js'
import { validateLogin, validateRegister } from '../utils/validators.js'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const isLogin = computed(() => route.name !== 'register')
const loading = ref(false)
const form = reactive({ username: '', nickname: '', password: '', confirmPassword: '' })
const errors = reactive({})

function switchMode(mode) {
  router.push({ name: mode })
  Object.keys(errors).forEach((k) => delete errors[k])
}

async function submit() {
  Object.keys(errors).forEach((k) => delete errors[k])
  const check = isLogin.value ? validateLogin(form) : validateRegister(form)
  Object.assign(errors, check)
  if (Object.keys(check).length > 0) return
  loading.value = true
  try {
    if (isLogin.value) await auth.login({ username: form.username, password: form.password })
    else await auth.register({ username: form.username, password: form.password, nickname: form.nickname })
    ElMessage.success(isLogin.value ? '登录成功' : '注册成功')
    router.push(String(route.query.redirect || '/'))
  } catch (e) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    loading.value = false
  }
}

async function quickDemo() {
  if (!isMockMode) { ElMessage.warning('仅本地演示模式可用'); return }
  form.username = 'demo'
  form.password = '123456'
  await submit()
}
</script>

<style scoped>
.auth-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 64px;
  padding: 40px;
  background: linear-gradient(135deg, #16324F 0%, #F5F7FA 55%, #FBF7F0 100%);
}
.auth-hero { max-width: 460px; color: #FFFFFF; }
.hero-mark {
  width: 54px; height: 54px; border-radius: 16px;
  background: linear-gradient(135deg, #B89A6A, #D8BE8F);
  color: #16324F; font-size: 26px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  margin-bottom: 24px;
}
.auth-hero h1 { font-size: 32px; line-height: 1.45; margin: 0 0 18px; letter-spacing: 0.02em; }
.auth-hero p { font-size: 14px; line-height: 1.9; color: #D8E3EE; margin: 0 0 26px; }
.hero-tags { display: flex; flex-wrap: wrap; gap: 10px; }
.hero-tags span {
  padding: 6px 14px; border-radius: 999px;
  border: 1px solid rgba(216, 190, 143, 0.6);
  color: #D8BE8F; font-size: 12px;
}
.auth-panel {
  width: 420px; background: #FFFFFF; border-radius: 20px;
  padding: 34px 36px; box-shadow: 0 18px 50px rgba(15, 36, 56, 0.14);
}
.auth-tabs { display: flex; gap: 8px; margin-bottom: 24px; }
.tab-btn {
  flex: 1; border: 0; background: #F1F4F8; color: #64748B;
  padding: 10px; border-radius: 999px; cursor: pointer; font-weight: 600; font-size: 14px;
}
.tab-btn.active { background: #16324F; color: #FFFFFF; }
.auth-title { margin: 0; font-size: 22px; color: #16324F; }
.auth-sub { margin: 6px 0 22px; font-size: 13px; color: #64748B; }
.submit-btn { width: 100%; margin-top: 4px; }
.demo-box {
  margin-top: 20px; padding: 12px 14px; border-radius: 12px;
  background: #FBF7F0; border: 1px solid #E9D9BC;
  display: flex; align-items: center; justify-content: space-between;
  font-size: 12px; color: #8C6E3D;
}
</style>
