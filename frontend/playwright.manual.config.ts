import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

process.env.PLAYWRIGHT_BROWSERS_PATH ??= fileURLToPath(new URL('../ops/local/.artifacts/playwright-browsers', import.meta.url))

/** Isolated source harness for shared components, outside the production router. */
export default defineConfig({
  testDir: './tests', testMatch: 'manual-confirmation.spec.ts', fullyParallel: false,
  workers: 1, retries: 0, timeout: 45_000,
  use: { baseURL: 'http://127.0.0.1:4173', browserName: 'chromium' },
  webServer: { command: 'npm run dev -- --port 4173', url: 'http://127.0.0.1:4173',
    reuseExistingServer: false, timeout: 30_000 },
})
