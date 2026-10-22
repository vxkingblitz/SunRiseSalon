import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from './auth.js'

export function usePagedList(path, parameters = ref({})) {
  const auth = useAuthStore()
  const router = useRouter()
  const items = ref([]), total = ref(0), offset = ref(0), loading = ref(false), error = ref('')
  const limit = 25
  let generation = 0
  const query = computed(() => new URLSearchParams({ ...parameters.value, limit, offset: offset.value }).toString())
  async function load() {
    const current = ++generation
    loading.value = true; error.value = ''; items.value = []; total.value = 0
    try {
      const result = await auth.call(`${path}?${query.value}`)
      if (current === generation) { items.value = result.items; total.value = result.total }
    } catch (failure) {
      if (current === generation) {
        error.value = failure.message
        if (failure.status === 401) await router.replace('/login')
      }
    } finally { if (current === generation) loading.value = false }
  }
  watch(query, load, { immediate: true })
  onScopeDispose(() => { generation++ })
  return { items, total, offset, limit, loading, error, load }
}
