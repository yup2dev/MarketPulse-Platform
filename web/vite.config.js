import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    extensions: ['.jsx', '.js', '.mjs', '.ts', '.tsx', '.json'],
  },
  // 개발 서버는 /api · /health 를 MarketPulsePlatform(uvicorn MarketPulsePlatform.app.main:app, :8000)으로 넘긴다
  server: {
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/health': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
})
