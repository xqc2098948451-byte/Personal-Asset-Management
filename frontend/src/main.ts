import { createApp } from 'vue'
import { VueQueryPlugin } from '@tanstack/vue-query'
import 'element-plus/es/components/base/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/drawer/style/css'
import 'element-plus/es/components/overlay/style/css'
import App from './App.vue'
import { createAppRouter } from './router/index'
import './styles.css'
import './features/read/read.css'
import { readQueryClient } from './features/read/query-client'

const router = createAppRouter()
const app = createApp(App).use(router).use(VueQueryPlugin, { queryClient: readQueryClient })
void router.isReady().then(() => app.mount('#app'))
