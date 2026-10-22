<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../auth.js'
const auth = useAuthStore(), router = useRouter(), route = useRoute()
const login = ref(''), password = ref(''), busy = ref(false), error = ref('')
async function submit() {
  if (busy.value) return
  busy.value = true; error.value = ''
  try {
    await auth.login({ login: login.value, password: password.value })
    await router.push(auth.user.role === 'master' ? '/appointments' : '/users')
  } catch (failure) { error.value = failure.message }
  finally { password.value = ''; busy.value = false }
}
</script>
<template>
  <section class="auth-card">
    <p class="eyebrow">
      Рабочее пространство салона
    </p>
    <h1>С возвращением</h1>
    <p class="muted">
      Войдите с учётной записью сотрудника.
    </p>
    <p
      v-if="route.query.unavailable"
      role="alert"
    >
      Сервис авторизации временно недоступен. Попробуйте войти ещё раз.
    </p>
    <form @submit.prevent="submit">
      <label for="login">Логин</label>
      <input
        id="login"
        v-model="login"
        name="login"
        autocomplete="username"
        maxlength="64"
        required
      >
      <label for="password">Пароль</label>
      <input
        id="password"
        v-model="password"
        name="password"
        type="password"
        autocomplete="current-password"
        maxlength="128"
        required
      >
      <p
        v-if="error"
        role="alert"
      >
        {{ error }}
      </p>
      <button
        type="submit"
        :disabled="busy"
      >
        {{ busy ? 'Входим…' : 'Войти' }}
      </button>
    </form>
    <p class="hint">
      Учётную запись создаёт владелец салона. Если забыли пароль, обратитесь к нему.
    </p>
  </section>
</template>
