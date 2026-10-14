import { defineStore } from 'pinia'

export const useStatusStore = defineStore('status', {
  state: () => ({ services: { identity: 'loading', salon: 'loading' }, checking: false }),
  actions: {
    async check() {
      if (this.checking) return
      this.checking = true
      await Promise.all(Object.keys(this.services).map(async name => {
        this.services[name] = 'loading'
        const controller = new AbortController()
        const timeout = setTimeout(() => controller.abort(), 5000)
        try {
          const response = await fetch(`/api/${name}/health/ready`, { signal: controller.signal })
          const body = response.ok ? await response.json() : null
          this.services[name] = body?.status === 'ready' ? 'ready' : 'unavailable'
        } catch {
          this.services[name] = 'unavailable'
        } finally {
          clearTimeout(timeout)
        }
      }))
      this.checking = false
    },
  },
})
