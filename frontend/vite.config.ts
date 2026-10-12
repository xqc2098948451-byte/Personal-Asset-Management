import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

// Local development/preview only. Preserve the browser Host for same-origin CSRF.
const authProxy = {
  '/auth/': { target: 'http://127.0.0.1:8000', changeOrigin: false },
  '/api/v1/': { target: 'http://127.0.0.1:8000', changeOrigin: false },
}

export default defineConfig({
  plugins: [vue()],
  server: { host: '127.0.0.1', strictPort: true, proxy: authProxy },
  preview: { host: '127.0.0.1', strictPort: true, proxy: authProxy },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.spec.ts'],
    restoreMocks: true,
  },
})
