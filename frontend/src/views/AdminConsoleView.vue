<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
    <!-- Заголовок -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 dark:text-white tracking-tight">
          Панель администратора
        </h1>
        <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Управление пользователями, финансовая аналитика, состояние фоновых задач и обслуживание базы данных
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button @click="loadAll" class="btn-secondary text-xs py-2 px-3.5">
          Обновить данные
        </button>
        <button @click="runMaintenance" :disabled="runningMaint" class="btn-primary text-xs py-2 px-4">
          {{ runningMaint ? 'Выполнение...' : 'Оптимизация каталога' }}
        </button>
      </div>
    </div>

    <!-- Уведомления -->
    <div v-if="msg" class="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm flex items-center justify-between">
      <span>{{ msg }}</span>
      <button @click="msg = ''" class="text-xs underline ml-4">Закрыть</button>
    </div>
    <div v-if="err" class="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm flex items-center justify-between">
      <span>{{ err }}</span>
      <button @click="err = ''" class="text-xs underline ml-4">Закрыть</button>
    </div>

    <!-- Сводные метрики -->
    <div v-if="finance" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Общая выручка</div>
        <div class="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
          {{ formatRub(finance.summary.total_revenue_rub || 0) }}
        </div>
        <div class="mt-1 text-xs text-emerald-600 dark:text-emerald-400">
          За 30 дней: +{{ formatRub(finance.summary.revenue_30d_rub || 0) }}
        </div>
      </div>

      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Платящие подписчики (PRO)</div>
        <div class="mt-2 text-2xl font-bold text-indigo-600 dark:text-indigo-400">
          {{ finance.summary.active_premium_users }}
        </div>
        <div class="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Конверсия в оплату: {{ finance.summary.premium_conversion_pct }}%
        </div>
      </div>

      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Всего пользователей</div>
        <div class="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
          {{ finance.summary.total_users_count }}
        </div>
        <div class="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Бесплатных аккаунтов: {{ finance.summary.free_users_count }}
        </div>
      </div>

      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Успешных транзакций</div>
        <div class="mt-2 text-2xl font-bold text-emerald-600 dark:text-emerald-400">
          {{ finance.summary.succeeded_payments_count }}
        </div>
        <div class="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Отклоненных: {{ finance.summary.failed_payments_count }}
        </div>
      </div>
    </div>

    <!-- Вкладки администрирования -->
    <div class="border-b border-slate-200 dark:border-slate-800 flex flex-wrap gap-2">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        @click="activeTab = tab.id"
        class="px-4 py-2.5 text-sm font-medium rounded-t-xl border-b-2 transition-colors"
        :class="activeTab === tab.id
          ? 'border-indigo-600 text-indigo-600 dark:text-indigo-400 dark:border-indigo-400 bg-indigo-50/50 dark:bg-indigo-950/30'
          : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'"
      >
        {{ tab.label }}
      </button>
    </div>

    <!-- Вкладка 1: Пользователи -->
    <div v-if="activeTab === 'users'" class="saas-card overflow-hidden">
      <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <h2 class="text-base font-semibold text-slate-900 dark:text-white">Управление пользователями</h2>
        <input
          v-model="userSearch"
          type="text"
          placeholder="Поиск по email или имени..."
          class="input-field max-w-xs text-xs py-1.5"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="border-b border-slate-200/80 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900/50">
              <th class="py-3 px-6">ID</th>
              <th class="py-3 px-6">Пользователь</th>
              <th class="py-3 px-6">Тариф</th>
              <th class="py-3 px-6">Товаров</th>
              <th class="py-3 px-6">Статус</th>
              <th class="py-3 px-6 text-right">Действия</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/60 dark:divide-slate-800/80 text-sm">
            <tr v-for="u in filteredUsers" :key="u.id" class="hover:bg-slate-50/80 dark:hover:bg-slate-800/40">
              <td class="py-3.5 px-6 font-mono text-xs text-slate-400">#{{ u.id }}</td>
              <td class="py-3.5 px-6">
                <div class="font-medium text-slate-900 dark:text-white">{{ u.email }}</div>
                <div class="text-xs text-slate-500 dark:text-slate-400">{{ u.full_name || '—' }}</div>
              </td>
              <td class="py-3.5 px-6">
                <span v-if="u.role_code === 'admin'" class="badge-primary">Администратор</span>
                <select
                  v-else
                  :value="u.role_code"
                  @change="changeUserRole(u, $event.target.value)"
                  class="input-field text-xs py-1 px-2.5 w-36"
                >
                  <option value="free">Базовый (Free)</option>
                  <option value="premium">PRO Подписка</option>
                </select>
              </td>
              <td class="py-3.5 px-6 text-slate-600 dark:text-slate-300">
                {{ u.active_tracked_count }} / {{ u.max_tracked_products }}
              </td>
              <td class="py-3.5 px-6">
                <span :class="!u.is_blocked ? 'badge-success' : 'badge-danger'">
                  {{ !u.is_blocked ? 'Активен' : 'Заблокирован' }}
                </span>
              </td>
              <td class="py-3.5 px-6 text-right">
                <button
                  v-if="u.role_code !== 'admin'"
                  @click="toggleUserBlock(u)"
                  class="text-xs font-medium px-3 py-1.5 rounded-lg border transition-colors"
                  :class="!u.is_blocked
                    ? 'border-rose-200 dark:border-rose-800 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/50'
                    : 'border-emerald-200 dark:border-emerald-800 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-950/50'"
                >
                  {{ !u.is_blocked ? 'Заблокировать' : 'Разблокировать' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Вкладка 2: Мониторинг парсеров и маркетплейсов -->
    <div v-if="activeTab === 'scrapers'" class="space-y-6">
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div v-for="m in health.marketplaces_health" :key="m.marketplace_id" class="saas-card p-6 space-y-4">
          <div class="flex items-center justify-between">
            <div>
              <span class="badge-primary uppercase">{{ m.marketplace_code }}</span>
              <h3 class="mt-1 text-lg font-bold text-slate-900 dark:text-white">{{ m.marketplace_name }}</h3>
            </div>
            <div class="text-right">
              <div class="text-xs text-slate-400">Среднее время ответа</div>
              <div class="text-lg font-bold text-slate-800 dark:text-slate-200">{{ m.avg_response_time_ms }} мс</div>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-3 text-center">
            <div class="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50">
              <div class="text-xs text-slate-400">Запросов (24ч)</div>
              <div class="mt-1 font-bold text-slate-900 dark:text-white">{{ m.total_requests_24h }}</div>
            </div>
            <div class="p-3 rounded-xl bg-emerald-50/60 dark:bg-emerald-950/30">
              <div class="text-xs text-emerald-600 dark:text-emerald-400">Успешно (24ч)</div>
              <div class="mt-1 font-bold text-emerald-700 dark:text-emerald-300">{{ m.success_requests_24h }}</div>
            </div>
            <div class="p-3 rounded-xl bg-rose-50/60 dark:bg-rose-950/30">
              <div class="text-xs text-rose-600 dark:text-rose-400">Ошибки (24ч)</div>
              <div class="mt-1 font-bold text-rose-700 dark:text-rose-300">{{ m.failed_requests_24h }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- Последние задачи парсинга -->
      <div class="saas-card overflow-hidden">
        <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800">
          <h3 class="text-base font-semibold text-slate-900 dark:text-white">Журнал фоновых обновлений цен</h3>
        </div>
        <div v-if="!health.recent_scraping_jobs?.length" class="p-8 text-center text-sm text-slate-500">
          Задачи парсинга еще не запускались.
        </div>
        <div v-else class="overflow-x-auto">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-slate-200/80 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900/50">
                <th class="py-3 px-6">Время</th>
                <th class="py-3 px-6">Товар</th>
                <th class="py-3 px-6">Маркетплейс</th>
                <th class="py-3 px-6">Время ответа</th>
                <th class="py-3 px-6">Статус</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-200/60 dark:divide-slate-800/80 text-sm">
              <tr v-for="job in health.recent_scraping_jobs" :key="job.id">
                <td class="py-3 px-6 text-xs text-slate-500">{{ formatDate(job.created_at) }}</td>
                <td class="py-3 px-6 font-medium text-slate-900 dark:text-white max-w-xs truncate">
                  {{ job.product_title || `Товар #${job.product_id}` }}
                </td>
                <td class="py-3 px-6 uppercase text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                  {{ job.marketplace_code }}
                </td>
                <td class="py-3 px-6 text-xs text-slate-600 dark:text-slate-300">{{ job.response_time_ms || 0 }} мс</td>
                <td class="py-3 px-6">
                  <span :class="job.http_status === 200 ? 'badge-success' : 'badge-danger'">
                    {{ job.http_status === 200 ? 'Обновлено (200)' : `Код ${job.http_status}` }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Вкладка 3: Каталог и принудительное обновление -->
    <div v-if="activeTab === 'catalog'" class="saas-card p-6 space-y-6">
      <div>
        <h3 class="text-base font-semibold text-slate-900 dark:text-white">Ручной запуск обновления товара</h3>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Выберите товар из каталога, чтобы немедленно получить актуальную цену, остатки и отзывы с маркетплейса.
        </p>
      </div>

      <div v-if="catalogProducts.length === 0" class="p-8 text-center text-sm text-slate-500">
        Каталог товаров пуст.
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="border-b border-slate-200/80 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900/50">
              <th class="py-3 px-4">ID</th>
              <th class="py-3 px-4">Товар</th>
              <th class="py-3 px-4">Артикул</th>
              <th class="py-3 px-4">Текущая цена</th>
              <th class="py-3 px-4">Обновлено</th>
              <th class="py-3 px-4 text-right">Действие</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/60 dark:divide-slate-800/80 text-sm">
            <tr v-for="p in catalogProducts" :key="p.id">
              <td class="py-3 px-4 font-mono text-xs text-slate-400">#{{ p.id }}</td>
              <td class="py-3 px-4 font-medium text-slate-900 dark:text-white max-w-xs truncate">{{ p.title }}</td>
              <td class="py-3 px-4 font-mono text-xs text-slate-500">{{ p.article }}</td>
              <td class="py-3 px-4 font-bold text-slate-900 dark:text-white">
                {{ p.current_price ? formatRub(p.current_price) : '—' }}
              </td>
              <td class="py-3 px-4 text-xs text-slate-500">{{ formatDate(p.last_parsed_at) }}</td>
              <td class="py-3 px-4 text-right">
                <button
                  @click="rescrapeProduct(p.id)"
                  :disabled="rescrapingId === p.id"
                  class="btn-secondary text-xs py-1.5 px-3"
                >
                  {{ rescrapingId === p.id ? 'Обновление...' : 'Обновить данные' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Вкладка 4: Журнал событий (Аудит) -->
    <div v-if="activeTab === 'audit'" class="saas-card overflow-hidden">
      <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800">
        <h3 class="text-base font-semibold text-slate-900 dark:text-white">Журнал событий системы</h3>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="border-b border-slate-200/80 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900/50">
              <th class="py-3 px-6">Время</th>
              <th class="py-3 px-6">Пользователь</th>
              <th class="py-3 px-6">Событие</th>
              <th class="py-3 px-6">Описание</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/60 dark:divide-slate-800/80 text-sm">
            <tr v-for="log in auditLogs" :key="log.id">
              <td class="py-3 px-6 text-xs text-slate-500 whitespace-nowrap">{{ formatDate(log.created_at) }}</td>
              <td class="py-3 px-6 text-xs text-slate-700 dark:text-slate-300">{{ log.actor_email || 'Система' }}</td>
              <td class="py-3 px-6">
                <span class="badge-neutral">{{ log.event_type }}</span>
              </td>
              <td class="py-3 px-6 text-xs text-slate-600 dark:text-slate-300">{{ log.description }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '../api/client'
import { useCurrency } from '../composables/useCurrency'

const { formatPrice: formatRub } = useCurrency()

const tabs = [
  { id: 'users', label: 'Пользователи' },
  { id: 'scrapers', label: 'Мониторинг парсеров' },
  { id: 'catalog', label: 'Каталог товаров' },
  { id: 'audit', label: 'Журнал событий' },
]
const activeTab = ref('users')

const users = ref([])
const userSearch = ref('')
const health = ref({ marketplaces_health: [], recent_scraping_jobs: [] })
const finance = ref(null)
const auditLogs = ref([])
const catalogProducts = ref([])

const runningMaint = ref(false)
const rescrapingId = ref(null)
const msg = ref('')
const err = ref('')

const filteredUsers = computed(() => {
  const q = userSearch.value.trim().toLowerCase()
  if (!q) return users.value
  return users.value.filter(
    (u) =>
      u.email.toLowerCase().includes(q) ||
      (u.full_name && u.full_name.toLowerCase().includes(q))
  )
})

function formatDate(val) {
  if (!val) return '—'
  return new Date(val).toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function loadAll() {
  try {
    const [uRes, hRes, fRes, aRes, cRes] = await Promise.all([
      api.get('/admin/users'),
      api.get('/admin/health-dashboard'),
      api.get('/admin/finance'),
      api.get('/admin/audit-logs?limit=50'),
      api.get('/products/catalog'),
    ])
    users.value = uRes.data?.items || []
    health.value = hRes.data || { marketplaces_health: [], recent_scraping_jobs: [] }
    finance.value = fRes.data
    auditLogs.value = aRes.data || []
    catalogProducts.value = cRes.data || []
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка загрузки данных администратора'
  }
}

async function toggleUserBlock(u) {
  try {
    const action = u.is_blocked ? 'unblock' : 'block'
    await api.post(`/admin/users/${u.id}/status`, {
      action,
      reason: 'Решение администратора',
    })
    await loadAll()
    msg.value = `Статус пользователя ${u.email} обновлен`
  } catch (e) {
    err.value = e.response?.data?.detail || 'Не удалось изменить статус пользователя'
  }
}

async function changeUserRole(u, planCode) {
  try {
    await api.post(`/admin/users/${u.id}/subscription`, {
      plan_code: planCode,
      duration_days: 30,
      reason: 'Изменение тарифа через панель администратора',
    })
    await loadAll()
    msg.value = `Тариф пользователя ${u.email} изменен`
  } catch (e) {
    err.value = e.response?.data?.detail || 'Не удалось изменить тариф пользователя'
  }
}

async function rescrapeProduct(productId) {
  rescrapingId.value = productId
  err.value = ''
  try {
    const { data } = await api.post('/admin/force-reparse', {
      product_id: productId,
      simulate_price_drop_pct: 0,
    })
    const first = data.reparsed_products?.[0]
    msg.value = first
      ? `Товар «${first.title}» обновлен: актуальная цена ${formatRub(first.new_price)}`
      : 'Данные товара обновлены'
    await loadAll()
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка при обновлении товара'
  } finally {
    rescrapingId.value = null
  }
}

async function runMaintenance() {
  runningMaint.value = true
  try {
    await api.post('/admin/optimize-catalog')
    msg.value = 'Оптимизация каталога и архивация неактивных товаров успешно выполнены'
    await loadAll()
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка обслуживания БД'
  } finally {
    runningMaint.value = false
  }
}

onMounted(loadAll)
</script>
