<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../auth.js'
const auth = useAuthStore(), router = useRouter()
const form = reactive({ login: '', display_name: '', role: 'master', password: '' })
const busy = ref(false), error = ref('')
async function submit() {
  if (busy.value) return
  busy.value = true; error.value = ''
  try {
    await auth.call('/api/identity/users', { method: 'POST', body: { ...form } })
    await router.push('/users')
  } catch (failure) { error.value = failure.message; if (failure.status === 401) await router.replace('/login') }
  finally { busy.value = false; form.password = '' }
}
</script>
<template>
  <RouterLink to="/users">
    ← Сотрудники
  </RouterLink>
  <h1>Новый сотрудник</h1><p class="muted">
    Создайте учётную запись и передайте сотруднику данные для входа.
  </p>
  <form
    class="form-card"
    @submit.prevent="submit"
  >
    <label for="display-name">Имя сотрудника</label><input
      id="display-name"
      v-model="form.display_name"
      name="display_name"
      maxlength="100"
      required
    >
    <label for="new-login">Логин</label><input
      id="new-login"
      v-model="form.login"
      name="login"
      autocomplete="off"
      pattern="[A-Za-z0-9._\-]{3,64}"
      minlength="3"
      maxlength="64"
      required
    >
    <p class="hint">
      3–64 символа: латинские буквы, цифры, точка, дефис или подчёркивание.
    </p>
    <label for="role">Роль</label><select
      id="role"
      v-model="form.role"
      name="role"
    >
      <option value="master">
        Мастер
      </option><option value="admin">
        Администратор
      </option>
    </select>
    <label for="new-password">Пароль</label><input
      id="new-password"
      v-model="form.password"
      name="password"
      type="password"
      autocomplete="new-password"
      minlength="12"
      maxlength="128"
      required
    >
    <p class="hint">
      От 12 до 128 символов. Сотрудник сможет сменить пароль после входа.
    </p>
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p><button
      type="submit"
      :disabled="busy"
    >
      {{ busy ? 'Создаём…' : 'Создать сотрудника' }}
    </button>
  </form>
</template>
