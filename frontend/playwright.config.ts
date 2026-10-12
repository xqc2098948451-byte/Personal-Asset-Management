import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

process.env.PLAYWRIGHT_BROWSERS_PATH ??= fileURLToPath(
  new URL('../ops/local/.artifacts/playwright-browsers', import.meta.url),
)

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  use: { baseURL: 'http://127.0.0.1:4173', browserName: 'chromium' },
  projects: [
    { name: 'app', testIgnore: '**/manual-confirmation.spec.ts' },
    { name: 'manual', testMatch: '**/manual-confirmation.spec.ts', use: { baseURL: 'http://127.0.0.1:4174' } },
  ],
  webServer: [{
    command: 'npm run preview -- --port 4173',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: false,
    timeout: 30_000,
  }, {
    // Source-only harness stays outside production HTML and the application router.
    command: 'npm run dev -- --port 4174',
    url: 'http://127.0.0.1:4174',
    reuseExistingServer: false,
    timeout: 30_000,
  }],
})
