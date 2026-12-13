import { defineStore } from 'pinia'
import api from '../api/client'

function clearLegacyPvzStorage() {
  localStorage.removeItem('pulseprice_pvz_wb')
  localStorage.removeItem('pulseprice_region_code')
  localStorage.removeItem('pulseprice_pvz_dest')
  localStorage.removeItem('pulseprice_pvz_address')
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: JSON.parse(localStorage.getItem('pulseprice_user') || 'null'),
    accessToken: localStorage.getItem('pulseprice_access_token') || null,
    refreshToken: localStorage.getItem('pulseprice_refresh_token') || null,
    theme: localStorage.getItem('pulseprice_theme') || 'light',
    loading: false,
  }),
  getters: {
    isAuthenticated: (state) => !!state.accessToken && !!state.user,
    isAdmin: (state) => state.user?.role?.code === 'admin',
    isPremium: (state) => ['premium', 'admin'].includes(state.user?.role?.code),
  },
  actions: {
    initTheme() {
      const saved = localStorage.getItem('pulseprice_theme')
      if (saved) {
        this.theme = saved
      } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
        this.theme = 'dark'
      }
      this.applyThemeClass()
    },
    toggleTheme() {
      this.theme = this.theme === 'dark' ? 'light' : 'dark'
      localStorage.setItem('pulseprice_theme', this.theme)
      this.applyThemeClass()
    },
    applyThemeClass() {
      const root = document.documentElement
      if (this.theme === 'dark') {
        root.classList.add('dark')
      } else {
        root.classList.remove('dark')
      }
    },
    setAuthData(data) {
      clearLegacyPvzStorage()
      this.accessToken = data.access_token
      this.refreshToken = data.refresh_token
      this.user = data.user
      localStorage.setItem('pulseprice_access_token', data.access_token)
      localStorage.setItem('pulseprice_refresh_token', data.refresh_token)
      localStorage.setItem('pulseprice_user', JSON.stringify(data.user))
    },
    async login(email, password) {
      const res = await api.post('/auth/login', { email, password })
      this.setAuthData(res.data)
      return res.data
    },
    async register(email, fullName, password) {
      const res = await api.post('/auth/register', {
        email,
        full_name: fullName,
        password,
      })
      return res.data
    },
    async verifyEmail(email, code) {
      const res = await api.post('/auth/verify-email', { email, code })
      this.setAuthData(res.data)
      return res.data
    },
    async resendVerification(email) {
      const res = await api.post('/auth/resend-verification', { email })
      return res.data
    },
    async fetchMe() {
      if (!this.accessToken) return null
      try {
        const res = await api.get('/auth/me')
        this.user = res.data
        localStorage.setItem('pulseprice_user', JSON.stringify(res.data))
        return res.data
      } catch (err) {
        if (err.response?.status === 401 || err.response?.status === 403) {
          this.logout()
        }
        throw err
      }
    },
    logout() {
      this.user = null
      this.accessToken = null
      this.refreshToken = null
      localStorage.removeItem('pulseprice_access_token')
      localStorage.removeItem('pulseprice_refresh_token')
      localStorage.removeItem('pulseprice_user')
      clearLegacyPvzStorage()
    },
  },
})
