import { createApp } from 'vue'
import 'element-plus/es/components/base/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/drawer/style/css'
import 'element-plus/es/components/overlay/style/css'
import App from './App.vue'
import { createAppRouter } from './router/index'
import './styles.css'
import './features/read/read.css'

const router = createAppRouter()
const app = createApp(App).use(router)
void router.isReady().then(() => app.mount('#app'))
