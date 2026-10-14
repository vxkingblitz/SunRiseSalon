import { createRouter } from 'vue-router'
import StatusPage from './pages/StatusPage.vue'
import NotFoundPage from './pages/NotFoundPage.vue'

export function makeRouter(history) {
  return createRouter({
    history,
    routes: [
      { path: '/', component: StatusPage },
      { path: '/:pathMatch(.*)*', component: NotFoundPage },
    ],
  })
}
