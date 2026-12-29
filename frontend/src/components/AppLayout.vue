<template>
  <el-container class="app-shell">
    <el-aside width="232px" class="app-sidebar">
      <div class="brand">
        <div class="brand-mark">智</div>
        <div>
          <div class="brand-name">智卡复习</div>
          <div class="brand-sub">SM-2 · AI 制卡</div>
        </div>
      </div>
      <el-menu
        :default-active="activeMenu"
        router
        class="side-menu"
        background-color="#16324F"
        text-color="#C8D6E5"
        active-text-color="#D8BE8F"
      >
        <el-menu-item index="/"><el-icon><Collection /></el-icon><span>知识集</span></el-menu-item>
        <el-menu-item index="/create"><el-icon><MagicStick /></el-icon><span>AI 制卡</span></el-menu-item>
        <el-menu-item index="/tasks"><el-icon><List /></el-icon><span>生成任务</span></el-menu-item>
        <el-menu-item index="/review"><el-icon><Reading /></el-icon><span>每日复习</span></el-menu-item>
        <el-menu-item index="/quiz"><el-icon><Tickets /></el-icon><span>测验模式</span></el-menu-item>
        <el-menu-item index="/stats"><el-icon><DataAnalysis /></el-icon><span>学习统计</span></el-menu-item>
        <el-menu-item index="/share"><el-icon><Share /></el-icon><span>分享与导出</span></el-menu-item>
        <el-menu-item index="/profile"><el-icon><User /></el-icon><span>个人信息</span></el-menu-item>
      </el-menu>
      <div class="side-footer" :title="runMode.hint">
        <el-tag size="small" :type="runMode.badgeType" effect="dark">
          {{ runMode.badge }}
        </el-tag>
        <div v-if="runMode.hybrid" class="side-hint">仅 AI 模块走真实后端</div>
      </div>
    </el-aside>

    <el-container>
      <el-header class="app-topbar">
        <div class="topbar-title">{{ pageTitle }}</div>
        <div class="topbar-actions">
          <el-tag v-if="runMode.alignHint" type="warning" effect="plain" size="small">{{ runMode.alignHint }}</el-tag>
          <span class="user-name">{{ auth.user?.nickname || auth.user?.username }}</span>
          <el-button size="small" plain @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import { isMockMode, isRealAiMode } from '../api/client.js'
import { resolveRunMode } from '../utils/runMode.js'
import { Collection, MagicStick, List, Reading, Tickets, DataAnalysis, Share, User } from '@element-plus/icons-vue'

const runMode = resolveRunMode(isMockMode, isRealAiMode)
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const activeMenu = computed(() => {
  if (route.path.startsWith('/sets/')) return '/'
  return route.path
})

const titles = {
  '/': '知识集',
  '/create': 'AI 制卡',
  '/tasks': '生成任务管理',
  '/review': '每日复习',
  '/quiz': '测验模式',
  '/stats': '学习统计看板',
  '/share': '分享与导出',
  '/profile': '个人信息'
}
const pageTitle = computed(() => titles[route.path] || (route.path.startsWith('/sets/') ? '闪卡管理' : '智卡复习'))

function logout() {
  auth.logout()
  router.push({ name: 'login' })
}
</script>

<style scoped>
.app-shell { min-height: 100vh; }
.app-sidebar {
  background: linear-gradient(180deg, #16324F, #0F2438);
  display: flex;
  flex-direction: column;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 26px 20px 22px;
}
.brand-mark {
  width: 40px; height: 40px;
  border-radius: 12px;
  background: linear-gradient(135deg, #B89A6A, #D8BE8F);
  color: #16324F;
  font-size: 20px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
}
.brand-name { color: #FFFFFF; font-size: 17px; font-weight: 700; letter-spacing: 0.05em; }
.brand-sub { color: #B89A6A; font-size: 11px; margin-top: 2px; letter-spacing: 0.12em; }
.side-menu { border-right: 0; flex: 1; }
.side-menu :deep(.el-menu-item) { border-radius: 999px; margin: 4px 12px; height: 44px; }
.side-menu :deep(.el-menu-item.is-active) { background: rgba(184, 154, 106, 0.18) !important; font-weight: 600; }
.side-footer { padding: 16px 20px 22px; }
.side-hint { color: #B89A6A; font-size: 11px; margin-top: 6px; line-height: 1.4; }
.app-topbar {
  background: #FFFFFF;
  border-bottom: 1px solid #E4E9F0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 28px;
}
.topbar-title { font-size: 16px; font-weight: 700; color: #16324F; }
.topbar-actions { display: flex; align-items: center; gap: 12px; }
.user-name { font-size: 13px; color: #64748B; }
.app-main { padding: 26px 30px 40px; }
</style>
