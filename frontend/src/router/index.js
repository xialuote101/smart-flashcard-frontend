import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/AuthView.vue'), meta: { public: true } },
  { path: '/register', name: 'register', component: () => import('../views/AuthView.vue'), meta: { public: true } },
  {
    path: '/',
    component: () => import('../components/AppLayout.vue'),
    children: [
      { path: '', name: 'sets', component: () => import('../views/KnowledgeSetsView.vue') },
      { path: 'sets/:id', name: 'set-detail', component: () => import('../views/KnowledgeSetDetailView.vue') },
      { path: 'create', name: 'create', component: () => import('../views/CreateView.vue') },
      { path: 'tasks', name: 'tasks', component: () => import('../views/TasksView.vue') },
      { path: 'review', name: 'review', component: () => import('../views/ReviewView.vue') },
      { path: 'quiz', name: 'quiz', component: () => import('../views/QuizView.vue') },
      { path: 'stats', name: 'stats', component: () => import('../views/StatsView.vue') },
      { path: 'share', name: 'share', component: () => import('../views/ShareExportView.vue') },
      { path: 'profile', name: 'profile', component: () => import('../views/ProfileView.vue') }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.meta.public) return true
  if (!auth.isLoggedIn) return { name: 'login', query: { redirect: to.fullPath } }
  if (!auth.user) {
    try { await auth.loadProfile() } catch (e) { auth.logout(); return { name: 'login' } }
  }
  return true
})

export default router
