import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createWebHistory } from 'vue-router'
import App from './App.vue'
import { makeRouter } from './router.js'
import './style.css'

createApp(App).use(createPinia()).use(makeRouter(createWebHistory())).mount('#app')
