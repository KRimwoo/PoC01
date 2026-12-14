/// <reference types="vitest/config" />
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// Harness 주소는 설정으로만 받는다 (CLAUDE.md §6). 브라우저는 같은 origin의 /api 만 호출한다.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const harnessUrl = env['HARNESS_URL']
  return {
    plugins: [react()],
    server: harnessUrl
      ? { proxy: { '/api': harnessUrl, '/health': harnessUrl } }
      : {},
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./tests/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}', 'tests/**/*.test.{ts,tsx}'],
    },
  }
})
