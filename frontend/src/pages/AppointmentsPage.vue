<script setup>
import { computed, ref, watch } from 'vue'
import { usePagedList } from '../lists.js'
import { salonDate, salonTime } from '../time.js'
const day = ref(salonDate())
const parameters = computed(() => ({ date: day.value }))
const { items, total, offset, limit, loading, error, load } = usePagedList('/api/salon/appointments', parameters)
watch(day, () => { offset.value = 0 })
</script>
<template>
  <p class="eyebrow">
    Расписание
  </p><h1>Записи</h1><p class="muted">
    Ваш день в салоне. Время указано по часовому поясу UTC+3.
  </p>
  <div class="date-filter">
    <label for="appointment-date">Дата</label><input
      id="appointment-date"
      v-model="day"
      name="date"
      type="date"
      required
    >
  </div>
  <p
    v-if="loading"
    role="status"
  >
    Загружаем записи…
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
  <template v-else>
    <p
      v-if="!items.length"
      class="empty-state"
    >
      На эту дату записей нет
    </p>
    <div
      v-else
      class="appointments"
    >
      <RouterLink
        v-for="item in items"
        :key="item.id"
        :to="`/appointments/${item.id}`"
        class="appointment-card"
      >
        <span class="appointment-time">{{ salonTime(item.starts_at) }} – {{ salonTime(item.ends_at) }}</span>
        <span><strong>{{ item.client_name }}</strong><span class="service-name">{{ item.service_name }}</span></span>
        <span aria-hidden="true">↗</span>
      </RouterLink>
    </div>
    <div class="pagination">
      <span>Всего: {{ total }}</span><button
        :disabled="offset === 0"
        @click="offset -= limit"
      >
        Назад
      </button><button
        :disabled="offset + limit >= total"
        @click="offset += limit"
      >
        Далее
      </button>
    </div>
  </template>
</template>
