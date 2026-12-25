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
  build: {
    rolldownOptions: {
      output: {
        // Preserve vendor initialization order when a package spans multiple chunks.
        strictExecutionOrder: true,
        codeSplitting: {
          groups: [
            { name: 'confirmed-fund-names', test: /[\\/]confirmed-fund-names\.json$/ },
            { name: 'code-labels', test: /[\\/]code-labels\.json$/ },
            { name: 'zrender', test: /[\\/]node_modules[\\/]zrender[\\/]/ },
            { name: 'echarts-graph', test: /[\\/]echarts[\\/]lib[\\/]chart[\\/]graph[\\/]/, priority: 10,
              includeDependenciesRecursively: false },
            { name: 'echarts', test: /[\\/]node_modules[\\/]echarts[\\/]/, maxSize: 1_200_000 },
            { name: 'element-plus', test: /[\\/]node_modules[\\/]element-plus[\\/]/, includeDependenciesRecursively: false },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.spec.ts'],
    restoreMocks: true,
  },
})
