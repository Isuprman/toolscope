import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// dev server 把 /api 代理到本地 API 服务；生产构建产物由 api 层同源托管。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8421',
        changeOrigin: true,
      },
    },
  },
})
