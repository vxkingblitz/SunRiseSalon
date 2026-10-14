<script setup>
import { onMounted } from 'vue'
import { useStatusStore } from '../status.js'
const status = useStatusStore()
const labels = { loading: 'Проверяем…', ready: 'Готов', unavailable: 'Недоступен' }
onMounted(() => status.check())
</script>

<template>
  <p class="brand">
    SunRiseSalon
  </p>
  <h1>Состояние системы</h1>
  <p>Доступность сервисов салона</p>
  <ul aria-live="polite">
    <li
      v-for="(state, name) in status.services"
      :key="name"
      :data-service="name"
    >
      <span>{{ name }}</span><strong :class="state">{{ labels[state] }}</strong>
    </li>
  </ul>
  <button
    :disabled="status.checking"
    @click="status.check()"
  >
    Проверить снова
  </button>
</template>
