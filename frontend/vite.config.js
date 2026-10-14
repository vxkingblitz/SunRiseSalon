import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: {
      '/api/identity/': { target: 'http://127.0.0.1:8001', rewrite: path => path.replace(/^\/api\/identity/, '') },
      '/api/salon/': { target: 'http://127.0.0.1:8002', rewrite: path => path.replace(/^\/api\/salon/, '') },
    },
  },
})
