<script setup>
import { useAuthStore, roleLabels } from '../auth.js'
import { usePagedList } from '../lists.js'
const auth = useAuthStore()
const { items, total, offset, limit, loading, error, load } = usePagedList('/api/identity/users')
</script>
<template>
  <div class="page-heading">
    <div>
      <p class="eyebrow">
        Команда салона
      </p><h1>Сотрудники</h1>
    </div>
    <RouterLink
      v-if="auth.user?.role === 'owner'"
      class="button"
      to="/users/new"
    >
      Добавить сотрудника
    </RouterLink>
  </div>
  <p class="muted">
    Учётные записи и доступ к рабочему пространству.
  </p>
  <p
    v-if="loading"
    role="status"
  >
    Загружаем сотрудников…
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
      Сотрудников пока нет.
    </p>
    <div
      v-else
      class="table-scroll"
    >
      <table>
        <thead>
          <tr>
            <th>Имя</th><th>Логин</th><th>Роль</th><th>Доступ</th><th v-if="auth.user?.role === 'owner'">
              Действия
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="user in items"
            :key="user.id"
          >
            <td>{{ user.display_name }}</td><td>{{ user.login }}</td><td><span class="badge">{{ roleLabels[user.role] }}</span></td>
            <td>{{ user.active ? 'Открыт' : 'Закрыт' }}</td>
            <td v-if="auth.user?.role === 'owner'">
              <RouterLink
                v-if="user.role !== 'owner'"
                :to="`/users/${user.id}/password`"
              >
                Сбросить пароль
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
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
