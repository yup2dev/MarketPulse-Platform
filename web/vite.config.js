import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    extensions: ['.jsx', '.js', '.mjs', '.ts', '.tsx', '.json'],
  },
  // 개발 서버는 /api · /health · /ws 를 MarketPulsePlatform(uvicorn MarketPulsePlatform.app.main:app, :8000)으로 넘긴다
  // (/ws/fetcher — 로컬 Fetcher 는 화면 주소(이 개발 서버)를 서버 주소로 받아 여기로 붙는다)
  server: {
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/health': { target: 'http://localhost:8000', changeOrigin: true },
      '/ws': { target: 'ws://localhost:8000', ws: true, changeOrigin: true },
    },
  },
})
