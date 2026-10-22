<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore, roleLabels } from './auth.js'
const auth = useAuthStore(), router = useRouter(), error = ref(''), busy = ref(false)
async function logout() {
  if (busy.value) return
  busy.value = true; error.value = ''
  try { await auth.logout(); await router.replace('/login') }
  catch (failure) { error.value = failure.message }
  finally { busy.value = false }
}
</script>
<template>
  <header class="site-header">
    <RouterLink
      to="/"
      class="wordmark"
    >
      SunRise<span>Salon</span>
    </RouterLink>
    <nav aria-label="Основная навигация">
      <template v-if="auth.user">
        <RouterLink to="/appointments">
          Записи
        </RouterLink>
        <RouterLink
          v-if="auth.user.role !== 'master'"
          to="/users"
        >
          Сотрудники
        </RouterLink>
        <RouterLink to="/password">
          Пароль
        </RouterLink>
        <button
          data-action="logout"
          class="quiet-button"
          :disabled="busy"
          @click="logout"
        >
          Выйти
        </button>
      </template>
      <RouterLink
        v-else
        to="/login"
      >
        Вход для сотрудников
      </RouterLink>
    </nav>
  </header>
  <main>
    <div
      v-if="auth.user"
      class="session-caption"
    >
      {{ auth.user.display_name }} · {{ roleLabels[auth.user.role] }}
    </div>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
    <RouterView :key="$route.path" />
  </main>
  <footer class="site-footer">
    SunRiseSalon · Пространство для заботы
  </footer>
</template>
