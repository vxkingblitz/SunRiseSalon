import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import App from '../src/App.vue'
import { makeRouter } from '../src/router.js'

let wrapper
const users = [
  { id: 'owner-id', login: 'test.owner', display_name: 'Тестовый владелец', role: 'owner', active: true },
  { id: 'master-id', login: 'test.master', display_name: 'Тестовый мастер', role: 'master', active: true },
]
const reservation = { id: 'appointment-id', master_id: 'master-id', client_name: 'Тестовый клиент',
  service_name: 'Стрижка', starts_at: '2026-10-21T21:30:00+00:00', ends_at: '2026-10-21T22:30:00+00:00' }
const response = (body, status = 200) => ({ ok: status < 400, status, json: async () => body })

function backend(role = 'master', custom) {
  const user = { ...users[1], role }
  const fetch = vi.fn(async (url, options) => {
    const override = custom?.(url, options)
    if (override) return override
    if (url.endsWith('/auth/me') || url.endsWith('/auth/login')) return response({ user, csrf_token: 'test-csrf' })
    if (url.includes('/users?')) return response({ items: users, total: 2 })
    if (url.includes('/appointments?')) return response({ items: [reservation], total: 1 })
    if (url.endsWith('/appointments/appointment-id')) return response(reservation)
    return response(null, 204)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

async function open(path) {
  const pinia = createPinia()
  const router = makeRouter(createMemoryHistory(), pinia)
  await router.push(path)
  await router.isReady()
  wrapper = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return { page: wrapper, router }
}

afterEach(() => { wrapper?.unmount(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('вход сотрудников и роли', () => {
  it('входит по форме и показывает записи мастера без сохранения пароля', async () => {
    const fetch = backend()
    const storage = vi.spyOn(Storage.prototype, 'setItem')
    const { page, router } = await open('/login')
    await page.get('[name="login"]').setValue('test.master')
    await page.get('[name="password"]').setValue('Synthetic-password-123')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/appointments')
    expect(page.text()).toContain('Тестовый клиент')
    const [, request] = fetch.mock.calls.find(([url]) => url.endsWith('/auth/login'))
    expect(JSON.parse(request.body).login).toBe('test.master')
    expect(storage).not.toHaveBeenCalled()
  })
  it('показывает ошибку входа и разрешает повтор', async () => {
    backend('master', url => url.endsWith('/auth/login') ? response({}, 401) : null)
    const { page } = await open('/login')
    await page.get('[name="login"]').setValue('test.master')
    await page.get('[name="password"]').setValue('Synthetic-password-123')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.get('[role="alert"]').text()).toContain('Неверный логин или пароль')
    expect(page.get('button[type="submit"]').attributes('disabled')).toBeUndefined()
  })
  it.each([['master', '/users'], ['admin', '/users/new']])('запрещает %s открыть %s', async (role, path) => {
    backend(role)
    const { page } = await open(path)
    expect(page.text()).toContain('Недостаточно прав')
    expect(page.find('form').exists()).toBe(false)
  })
  it('восстанавливает профиль и выходит с CSRF', async () => {
    const fetch = backend()
    const { page, router } = await open('/appointments')
    expect(page.text()).toContain('Тестовый мастер')
    await page.get('[data-action="logout"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(fetch.mock.calls.find(([url]) => url.endsWith('/auth/logout'))[1].headers['X-CSRF-Token']).toBe('test-csrf')
  })
  it('отправляет неавторизованного сотрудника на вход', async () => {
    backend('master', url => url.endsWith('/auth/me') ? response({}, 401) : null)
    const { router } = await open('/appointments')
    expect(router.currentRoute.value.path).toBe('/login')
  })
})

describe('закрытая регистрация и список', () => {
  it('пагинация позволяет получить всех сотрудников', async () => {
    const team = Array.from({ length: 26 }, (_, i) => ({ ...users[1], id: `synthetic-${i}`, login: `synthetic.${i}` }))
    const fetch = backend('admin', url => {
      if (!url.includes('/users?')) return null
      const offset = Number(new URL(url, 'http://localhost').searchParams.get('offset'))
      return response({ items: team.slice(offset, offset + 25), total: 26 })
    })
    const { page } = await open('/users')
    const next = page.findAll('button').find(button => button.text() === 'Далее')
    await next.trigger('click')
    await flushPromises()
    expect(fetch.mock.calls.some(([url]) => url.includes('offset=25'))).toBe(true)
    expect(page.text()).toContain('synthetic.25')
    // Loading replaces the pagination nodes; inspect the newly rendered button.
    expect(page.findAll('button').find(button => button.text() === 'Далее').attributes('disabled')).toBeDefined()
  })
  it('владелец создаёт сотрудника, форма не предлагает роль владельца', async () => {
    const fetch = backend('owner')
    const { page, router } = await open('/users/new')
    expect(page.findAll('option').map(o => o.attributes('value'))).toEqual(['master', 'admin'])
    await page.get('[name="login"]').setValue('new.master')
    await page.get('[name="display_name"]').setValue('Новый мастер')
    await page.get('[name="password"]').setValue('Synthetic-password-123')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/users')
    expect(fetch.mock.calls.some(([url, options]) => url.endsWith('/users') && options.method === 'POST')).toBe(true)
  })
  it('админ читает список без действий создания и сброса', async () => {
    backend('admin')
    const { page } = await open('/users')
    expect(page.text()).toContain('test.owner')
    expect(page.text()).toContain('test.master')
    expect(page.find('a[href="/users/new"]').exists()).toBe(false)
    expect(page.text()).not.toContain('Сбросить пароль')
  })
  it('показывает конфликт логина без потери полей имени', async () => {
    backend('owner', (url, options) => url.endsWith('/users') && options.method === 'POST' ? response({}, 409) : null)
    const { page } = await open('/users/new')
    await page.get('[name="login"]').setValue('test.master')
    await page.get('[name="display_name"]').setValue('Новый мастер')
    await page.get('[name="password"]').setValue('Synthetic-password-123')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.get('[role="alert"]').text()).toContain('Этот логин уже занят')
    expect(page.get('[name="display_name"]').element.value).toBe('Новый мастер')
  })
})

describe('пароли сотрудников', () => {
  it('смена собственного пароля завершает вход', async () => {
    const fetch = backend('master')
    const { page, router } = await open('/password')
    await page.get('[name="current_password"]').setValue('Synthetic-old-password-123')
    await page.get('[name="password"]').setValue('Synthetic-new-password-456')
    await page.get('[name="confirmation"]').setValue('Synthetic-new-password-456')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/login')
    expect(JSON.parse(fetch.mock.calls.find(([url]) => url.endsWith('/auth/password'))[1].body).current_password).toBe('Synthetic-old-password-123')
  })
  it('владелец сбрасывает пароль сотрудника', async () => {
    const fetch = backend('owner')
    const { page } = await open('/users/master-id/password')
    expect(page.find('[name="current_password"]').exists()).toBe(false)
    await page.get('[name="password"]').setValue('Synthetic-new-password-456')
    await page.get('[name="confirmation"]').setValue('Synthetic-new-password-456')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.get('[role="status"]').text()).toContain('Пароль обновлён')
    expect(fetch.mock.calls.some(([url]) => url.endsWith('/users/master-id/password'))).toBe(true)
  })
})

describe('экраны записей', () => {
  it('показывает UTC+3 и карточку записи', async () => {
    backend()
    const { page, router } = await open('/appointments')
    expect(page.text()).toContain('00:30')
    expect(page.text()).toContain('Стрижка')
    await router.push('/appointments/appointment-id')
    await flushPromises()
    expect(page.text()).toContain('Тестовый клиент')
    expect(page.text()).not.toContain('Отменить запись')
  })
  it('пустой список и повтор после отказа сервиса', async () => {
    let failed = true
    backend('master', url => url.includes('/appointments?') ? response({ items: [], total: 0 }, failed ? 503 : 200) : null)
    const { page } = await open('/appointments')
    expect(page.get('[role="alert"]').text()).toContain('временно недоступен')
    failed = false
    await page.get('[data-action="retry"]').trigger('click')
    await flushPromises()
    expect(page.text()).toContain('На эту дату записей нет')
  })
  it('чужая карточка не раскрывает данные', async () => {
    backend('master', url => url.endsWith('/appointments/foreign') ? response({}, 404) : null)
    const { page } = await open('/appointments/foreign')
    expect(page.text()).toContain('Запись не найдена')
    expect(page.text()).not.toContain('Тестовый клиент')
  })
})
