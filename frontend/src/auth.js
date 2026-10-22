import { defineStore } from 'pinia'
import { request } from './api.js'

export const roleLabels = { owner: 'Владелец', admin: 'Администратор', master: 'Мастер' }
export const useAuthStore = defineStore('auth', {
  state: () => ({ user: null, csrf: '', loaded: false }),
  actions: {
    clear() { this.user = null; this.csrf = ''; this.loaded = true },
    accept(data) { this.user = data.user; this.csrf = data.csrf_token; this.loaded = true },
    async restore() {
      if (this.loaded) return
      try { this.accept(await request('/api/identity/auth/me')) }
      catch (error) { if (error.status === 401) this.clear(); else throw error }
    },
    async login(body) { this.accept(await request('/api/identity/auth/login', { method: 'POST', body })) },
    async call(path, options = {}) {
      try { return await request(path, { ...options, csrf: this.csrf }) }
      catch (error) {
        if (error.status === 401 && !path.endsWith('/auth/password')) this.clear()
        throw error
      }
    },
    async logout() {
      try { await this.call('/api/identity/auth/logout', { method: 'POST' }) }
      catch (error) { if (error.status !== 401) throw error }
      this.clear()
    },
  },
})
