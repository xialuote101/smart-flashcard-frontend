import { defineStore } from 'pinia'
import { api } from '../api/client.js'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    token: localStorage.getItem('flashcard_token') || ''
  }),
  getters: {
    isLoggedIn: (state) => Boolean(state.token),
    isAdmin: (state) => state.user?.role === 'admin'
  },
  actions: {
    async login(payload) {
      const res = await api.auth.login(payload)
      this.user = res.user
      this.token = res.token
      localStorage.setItem('flashcard_token', res.token)
      return res.user
    },
    async register(payload) {
      const res = await api.auth.register(payload)
      this.user = res.user
      this.token = res.token
      localStorage.setItem('flashcard_token', res.token)
      return res.user
    },
    async loadProfile() {
      if (!this.token) return null
      this.user = await api.auth.getProfile()
      return this.user
    },
    async updateProfile(payload) {
      this.user = await api.auth.updateProfile(payload)
      return this.user
    },
    logout() {
      this.user = null
      this.token = ''
      localStorage.removeItem('flashcard_token')
    }
  }
})
