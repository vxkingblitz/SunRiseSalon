import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import App from '../src/App.vue'
import { makeRouter } from '../src/router.js'

let wrapper
const response = (ok = true) => ({ ok, json: async () => ({ status: 'ready' }) })
async function open(path = '/') {
  const router = makeRouter(createMemoryHistory())
  await router.push(path)
  await router.isReady()
  wrapper = mount(App, { global: { plugins: [createPinia(), router] } })
  await flushPromises()
  return wrapper
}
afterEach(() => { wrapper?.unmount(); vi.unstubAllGlobals(); vi.useRealTimers() })

describe('состояние API', () => {
  it('отображает загрузку и независимо готовые сервисы', async () => {
    const pending = []
    vi.stubGlobal('fetch', vi.fn(() => new Promise(resolve => pending.push(resolve))))
    const page = await open()
    expect(page.get('[data-service="identity"]').text()).toContain('Проверяем')
    expect(page.get('[data-service="salon"]').text()).toContain('Проверяем')
    pending[1](response())
    await flushPromises()
    expect(page.get('[data-service="salon"]').text()).toContain('Готов')
    expect(page.get('[data-service="identity"]').text()).toContain('Проверяем')
    pending[0](response())
    await flushPromises()
    expect(page.get('[data-service="identity"]').text()).toContain('Готов')
  })
  it.each(['http', 'network'])('частичный отказ %s и повторная проверка', async kind => {
    let healthy = false
    vi.stubGlobal('fetch', vi.fn(async url => {
      if (url.includes('identity') && !healthy) {
        if (kind === 'network') throw Error('private-marker')
        return response(false)
      }
      return response()
    }))
    const page = await open()
    expect(page.get('[data-service="identity"]').text()).toContain('Недоступен')
    expect(page.get('[data-service="salon"]').text()).toContain('Готов')
    expect(page.text()).not.toContain('private-marker')
    healthy = true
    await page.get('button').trigger('click')
    await flushPromises()
    expect(page.get('[data-service="identity"]').text()).toContain('Готов')
  })
  it('ограничивает зависший запрос пятью секундами', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('fetch', vi.fn((_url, { signal }) => new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(Error('timeout')))
    })))
    const page = await open()
    await vi.advanceTimersByTimeAsync(5000)
    await flushPromises()
    expect(page.get('[data-service="identity"]').text()).toContain('Недоступен')
    expect(page.get('[data-service="salon"]').text()).toContain('Недоступен')
  })
  it('неизвестный путь показывает ссылку домой и не вызывает API', async () => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const page = await open('/unknown')
    expect(page.text()).toContain('Страница не найдена')
    expect(page.get('a').attributes('href')).toBe('/')
    expect(fetch).not.toHaveBeenCalled()
  })
})
