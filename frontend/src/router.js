import { createRouter } from 'vue-router'
import StatusPage from './pages/StatusPage.vue'
import NotFoundPage from './pages/NotFoundPage.vue'
import LoginPage from './pages/LoginPage.vue'
import UsersPage from './pages/UsersPage.vue'
import NewEmployeePage from './pages/NewEmployeePage.vue'
import PasswordPage from './pages/PasswordPage.vue'
import AppointmentsPage from './pages/AppointmentsPage.vue'
import AppointmentPage from './pages/AppointmentPage.vue'
import ForbiddenPage from './pages/ForbiddenPage.vue'
import { useAuthStore } from './auth.js'

export function makeRouter(history, pinia) {
  const everyone = ['owner', 'admin', 'master']
  const router = createRouter({
    history,
    routes: [
      { path: '/', component: StatusPage },
      { path: '/login', component: LoginPage },
      { path: '/users', component: UsersPage, meta: { roles: ['owner', 'admin'] } },
      { path: '/users/new', component: NewEmployeePage, meta: { roles: ['owner'] } },
      { path: '/users/:id/password', component: PasswordPage, meta: { roles: ['owner'] } },
      { path: '/password', component: PasswordPage, meta: { roles: everyone } },
      { path: '/appointments', component: AppointmentsPage, meta: { roles: everyone } },
      { path: '/appointments/:id', component: AppointmentPage, meta: { roles: everyone } },
      { path: '/forbidden', component: ForbiddenPage },
      { path: '/:pathMatch(.*)*', component: NotFoundPage },
    ],
  })
  router.beforeEach(async to => {
    if (!to.meta.roles) return true
    const auth = useAuthStore(pinia)
    try { await auth.restore() }
    catch { return { path: '/login', query: { unavailable: '1' } } }
    if (!auth.user) return '/login'
    if (!to.meta.roles.includes(auth.user.role)) return '/forbidden'
    return true
  })
  return router
}
