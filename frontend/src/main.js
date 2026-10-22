import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createWebHistory } from 'vue-router'
import App from './App.vue'
import { makeRouter } from './router.js'
import './style.css'

const pinia = createPinia()
createApp(App).use(pinia).use(makeRouter(createWebHistory(), pinia)).mount('#app')
