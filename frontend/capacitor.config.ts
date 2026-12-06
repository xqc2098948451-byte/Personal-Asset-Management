import type { CapacitorConfig } from '@capacitor/cli'

export default {
  appId: 'com.personalassetmanagement.app',
  appName: '个人资产管理',
  webDir: process.env.CAPACITOR_WEB_DIR ?? 'dist',
  plugins: {
    CapacitorHttp: { enabled: true },
    SystemBars: { initialViewportFitValueHint: 'cover' },
  },
} satisfies CapacitorConfig
