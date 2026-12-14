import { defineConfig, devices } from '@playwright/test'

// 스택 기동은 scripts/e2e.sh가 한다. 주소는 E2E_BASE_URL로만 받는다 (CLAUDE.md §6).
const baseURL = process.env['E2E_BASE_URL']
if (!baseURL) {
  throw new Error('E2E_BASE_URL이 없다. scripts/e2e.sh mock 으로 실행한다.')
}

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [['list']],
  outputDir: '../.artifacts/playwright',
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
