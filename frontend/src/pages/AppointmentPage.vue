<script setup>
import { ref, watch, onScopeDispose } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../auth.js'
import { salonDay, salonTime } from '../time.js'
const auth = useAuthStore(), route = useRoute(), router = useRouter()
const item = ref(null), loading = ref(false), error = ref('')
let generation = 0
async function load() {
  const current = ++generation
  loading.value = true; error.value = ''; item.value = null
  try {
    const result = await auth.call(`/api/salon/appointments/${encodeURIComponent(route.params.id)}`)
    if (current === generation) item.value = result
  } catch (failure) {
    if (current === generation) {
      error.value = failure.message
      if (failure.status === 401) await router.replace('/login')
    }
  } finally { if (current === generation) loading.value = false }
}
watch(() => route.params.id, load, { immediate: true })
onScopeDispose(() => { generation++ })
</script>
<template>
  <RouterLink to="/appointments">
    ← Все записи
  </RouterLink><h1>Запись</h1>
  <p
    v-if="loading"
    role="status"
  >
    Загружаем запись…
  </p>
  <div v-else-if="error">
    <p role="alert">
      {{ error }}
    </p><button
      data-action="retry"
      @click="load"
    >
      Попробовать снова
    </button>
  </div>
  <article
    v-else-if="item"
    class="detail-card"
  >
    <p class="eyebrow">
      {{ salonDay(item.starts_at) }}
    </p><h2>{{ item.client_name }}</h2>
    <dl><dt>Услуга</dt><dd>{{ item.service_name }}</dd><dt>Время · UTC+3</dt><dd>{{ salonTime(item.starts_at) }} – {{ salonTime(item.ends_at) }}</dd></dl>
  </article>
</template>
