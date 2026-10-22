<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../auth.js'
const auth = useAuthStore(), route = useRoute(), router = useRouter()
const resetting = computed(() => Boolean(route.params.id))
const current = ref(''), password = ref(''), confirmation = ref(''), busy = ref(false), error = ref(''), done = ref(false)
async function submit() {
  if (busy.value) return
  error.value = ''
  if (password.value !== confirmation.value) { error.value = 'Пароли не совпадают'; return }
  busy.value = true
  try {
    const path = resetting.value ? `/api/identity/users/${route.params.id}/password` : '/api/identity/auth/password'
    await auth.call(path, { method: 'POST', body: { password: password.value, ...(resetting.value ? {} : { current_password: current.value }) } })
    if (resetting.value) done.value = true
    else { auth.clear(); await router.replace('/login') }
  } catch (failure) { error.value = failure.message }
  finally { busy.value = false; current.value = ''; password.value = ''; confirmation.value = '' }
}
</script>
<template>
  <h1>{{ resetting ? 'Сбросить пароль сотрудника' : 'Сменить пароль' }}</h1>
  <p class="muted">
    После изменения пароля все прежние сессии будут завершены.
  </p>
  <p
    v-if="done"
    role="status"
  >
    Пароль обновлён. Передайте новый пароль сотруднику.
  </p>
  <form
    v-else
    class="form-card"
    @submit.prevent="submit"
  >
    <template v-if="!resetting">
      <label for="current-password">Текущий пароль</label><input
        id="current-password"
        v-model="current"
        name="current_password"
        type="password"
        autocomplete="current-password"
        maxlength="128"
        required
      >
    </template>
    <label for="changed-password">Новый пароль</label><input
      id="changed-password"
      v-model="password"
      name="password"
      type="password"
      autocomplete="new-password"
      minlength="12"
      maxlength="128"
      required
    >
    <label for="confirmation">Повторите новый пароль</label><input
      id="confirmation"
      v-model="confirmation"
      name="confirmation"
      type="password"
      autocomplete="new-password"
      minlength="12"
      maxlength="128"
      required
    >
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p><button
      type="submit"
      :disabled="busy"
    >
      {{ busy ? 'Сохраняем…' : 'Сохранить пароль' }}
    </button>
  </form>
</template>
