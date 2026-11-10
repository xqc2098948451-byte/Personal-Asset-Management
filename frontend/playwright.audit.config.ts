import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'
process.env.PLAYWRIGHT_BROWSERS_PATH ??= fileURLToPath(new URL('../ops/local/.artifacts/playwright-browsers', import.meta.url))
export default defineConfig({
  testDir: './tests', testMatch: ['experience-repair.spec.ts', 'cash-calibration.spec.ts', 'strategy.spec.ts', 'problem-first-monitor.spec.ts'], workers: 1, retries: 0,
  use: { baseURL: 'http://127.0.0.1:4289', browserName: 'chromium' },
  webServer: { command: 'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 4289',
    url: 'http://127.0.0.1:4289', reuseExistingServer: false, timeout: 30000 },
})
