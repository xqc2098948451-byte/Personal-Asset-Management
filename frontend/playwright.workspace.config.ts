import {defineConfig} from '@playwright/test'
export default defineConfig({testDir:'./tests',testMatch:'workspace-redesign.spec.ts',workers:1,
 use:{baseURL:'http://127.0.0.1:4177',browserName:'chromium',viewport:{width:1440,height:1000}},
 webServer:{command:'node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 4177',url:'http://127.0.0.1:4177',reuseExistingServer:false}})
