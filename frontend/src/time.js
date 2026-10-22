export function salonDate(now = new Date()) {
  return new Date(now.getTime() + 3 * 3600000).toISOString().slice(0, 10)
}
export function salonTime(value) {
  return new Intl.DateTimeFormat('ru-RU', { timeZone: 'Etc/GMT-3', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}
export function salonDay(value) {
  return new Intl.DateTimeFormat('ru-RU', { timeZone: 'Etc/GMT-3', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(value))
}
