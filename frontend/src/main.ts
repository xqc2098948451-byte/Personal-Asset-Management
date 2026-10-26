import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'
import { createAppRouter } from './router/index'
import './styles.css'
import './features/read/read.css'

const router = createAppRouter()
const app = createApp(App).use(ElementPlus).use(router)
void router.isReady().then(() => app.mount('#app'))
