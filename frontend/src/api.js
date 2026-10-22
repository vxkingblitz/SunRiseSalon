export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status }
}

export async function request(path, { method = 'GET', body, csrf } = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 10000)
  try {
    const headers = {}
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (csrf) headers['X-CSRF-Token'] = csrf
    const response = await fetch(path, { method, headers, credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body), signal: controller.signal })
    if (!response.ok) {
      const messages = {
        401: path.endsWith('/auth/login') ? 'Неверный логин или пароль' : 'Войдите в систему или проверьте текущий пароль',
        403: 'Недостаточно прав или срок действия формы истёк. Обновите страницу.',
        404: path.includes('/appointments/') ? 'Запись не найдена' : 'Сотрудник не найден',
        409: 'Этот логин уже занят',
        422: 'Проверьте поля формы',
      }
      throw new ApiError(response.status, messages[response.status] || 'Сервис временно недоступен. Попробуйте ещё раз.')
    }
    return response.status === 204 ? null : await response.json()
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw new ApiError(503, 'Сервис временно недоступен. Попробуйте ещё раз.')
  } finally { clearTimeout(timer) }
}
