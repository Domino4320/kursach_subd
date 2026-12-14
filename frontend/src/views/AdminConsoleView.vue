<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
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
        <button @click="refreshAllCatalog" :disabled="refreshProgress.active" class="btn-secondary text-xs py-2 px-3.5">
          <RefreshCw class="w-3.5 h-3.5" :class="refreshProgress.active ? 'animate-spin' : ''" />
          <span>
            {{ refreshProgress.active
              ? `Обновление (${refreshProgress.current}/${refreshProgress.total})...`
              : 'Обновить данные' }}
          </span>
        </button>
        <button @click="runMaintenance" :disabled="runningMaint || refreshProgress.active" class="btn-primary text-xs py-2 px-4">
          {{ runningMaint ? 'Выполнение...' : 'Оптимизация каталога' }}
        </button>
      </div>
    </div>

    <div
      v-if="refreshProgress.active"
      class="saas-card p-4 border-indigo-200 dark:border-indigo-800/70 space-y-2.5"
    >
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div class="font-semibold text-slate-800 dark:text-slate-100">
          Обновление каталога: {{ refreshProgress.current }} из {{ refreshProgress.total }}
          ({{ refreshProgress.total ? Math.round((refreshProgress.current / refreshProgress.total) * 100) : 0 }}%)
        </div>
        <div class="text-slate-500 dark:text-slate-400 truncate max-w-md">
          Текущий товар: <strong class="text-slate-700 dark:text-slate-200">{{ refreshProgress.currentTitle || 'Подготовка...' }}</strong>
        </div>
      </div>
      <div class="w-full h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
        <div
          class="h-full rounded-full bg-gradient-to-r from-indigo-500 to-[#E5B94C] transition-all duration-300"
          :style="{ width: `${refreshProgress.total ? Math.round((refreshProgress.current / refreshProgress.total) * 100) : 0}%` }"
        ></div>
      </div>
    </div>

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

    <div v-if="activeTab === 'users'" class="saas-card overflow-hidden">
      <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <h2 class="text-base font-semibold text-slate-900 dark:text-white">Управление пользователями</h2>
        <input
          v-model="userSearch"
          type="text"
          maxlength="120"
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

    <div v-if="activeTab === 'scrapers'" class="space-y-6">
      <div
        class="grid gap-6"
        :class="health.marketplaces_health?.length > 1 ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1'"
      >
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
                <span v-if="p.status === 'unavailable'" class="px-2 py-0.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-400 text-xs font-semibold">
                  Удалён с WB
                </span>
                <span v-else-if="!p.in_stock || !p.current_price" class="px-2 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-400 text-xs font-semibold">
                  Нет в наличии
                </span>
                <span v-else>{{ formatRub(p.current_price, p, 'current') }}</span>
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

    <div v-if="activeTab === 'audit'" class="saas-card overflow-hidden">
      <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
        <h3 class="text-base font-semibold text-slate-900 dark:text-white">Журнал событий системы</h3>
        <span class="text-xs text-slate-500 dark:text-slate-400">
          Всего записей: <strong class="text-slate-800 dark:text-slate-200">{{ auditTotal }}</strong>
        </span>
      </div>
      <div v-if="auditLoading" class="p-8 text-center text-sm text-slate-500">
        Загрузка событий...
      </div>
      <div v-else-if="auditLogs.length === 0" class="p-8 text-center text-sm text-slate-500">
        Записей в журнале событий пока нет.
      </div>
      <div v-else class="overflow-x-auto">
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

      <div
        v-if="auditTotalPages > 1"
        class="px-6 py-3.5 border-t border-slate-200/80 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 text-xs"
      >
        <div class="text-slate-500 dark:text-slate-400">
          Страница <strong class="text-slate-800 dark:text-slate-200">{{ auditPage }}</strong> из {{ auditTotalPages }}
        </div>
        <div class="flex flex-wrap items-center gap-1">
          <button
            type="button"
            @click="loadAuditLogs(auditPage - 1)"
            :disabled="auditPage <= 1 || auditLoading"
            class="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors"
          >
            ←
          </button>
          <template v-for="(pItem, idx) in auditPaginationItems" :key="`ap-${idx}-${pItem}`">
            <span v-if="pItem === '...'" class="px-1.5 text-slate-400">…</span>
            <button
              v-else
              type="button"
              @click="loadAuditLogs(pItem)"
              :disabled="auditLoading"
              class="min-w-[30px] px-2 py-1.5 rounded-lg border text-xs font-semibold transition-colors"
              :class="pItem === auditPage
                ? 'bg-indigo-600 border-indigo-600 text-white'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'"
            >
              {{ pItem }}
            </button>
          </template>
          <button
            type="button"
            @click="loadAuditLogs(auditPage + 1)"
            :disabled="auditPage >= auditTotalPages || auditLoading"
            class="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 transition-colors"
          >
            →
          </button>
        </div>
      </div>
    </div>
    <div
      v-if="adminModal.open"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4"
      @click.self="closeAdminModal"
    >
      <div class="saas-card w-full max-w-md p-6 space-y-4">
        <div>
          <h3 class="text-base font-bold text-slate-900 dark:text-white">{{ adminModal.title }}</h3>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">{{ adminModal.subtitle }}</p>
        </div>

        <div v-if="adminModal.mode === 'subscription' && adminModal.planCode === 'premium'">
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
            Срок действия подписки (от 1 до 365 дней)
          </label>
          <input
            v-model.number="adminModal.durationDays"
            type="number"
            min="1"
            max="365"
            class="input-field text-sm"
          />
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
              {{ adminModal.mode === 'block' ? 'Причина блокировки' : 'Комментарий / причина изменения тарифа' }}
            </label>
            <span
              class="text-[11px] font-mono"
              :class="(adminModal.reason || '').length > FIELD_LIMITS.adminReason.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
            >
              {{ (adminModal.reason || '').length }} / {{ FIELD_LIMITS.adminReason.max }}
            </span>
          </div>
          <textarea
            v-model="adminModal.reason"
            rows="3"
            maxlength="550"
            :placeholder="adminModal.placeholder"
            class="input-field text-sm resize-none"
          />
        </div>

        <div class="flex justify-end gap-2 pt-1">
          <button type="button" @click="closeAdminModal" class="btn-secondary !text-xs">
            Отмена
          </button>
          <button
            type="button"
            @click="confirmAdminModal"
            :disabled="adminModal.submitting"
            :class="adminModal.mode === 'block' ? 'btn-danger !text-xs' : 'btn-primary !text-xs'"
          >
            {{ adminModal.submitting ? 'Сохранение...' : 'Подтвердить' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import api from '../api/client'
import { useCurrency } from '../composables/useCurrency'
import { useToast } from '../composables/useToast'
import { FIELD_LIMITS, extractApiError } from '../utils/validation'

const { formatPrice: formatRub } = useCurrency()
const toast = useToast()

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
const auditPage = ref(1)
const auditPageSize = ref(15)
const auditTotal = ref(0)
const auditTotalPages = ref(1)
const auditLoading = ref(false)
const catalogProducts = ref([])

const runningMaint = ref(false)
const rescrapingId = ref(null)
const refreshProgress = reactive({
  active: false,
  current: 0,
  total: 0,
  updated: 0,
  failed: 0,
  currentTitle: '',
})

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

const auditPaginationItems = computed(() => {
  const total = auditTotalPages.value
  const current = auditPage.value
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }
  const pages = [1]
  if (current > 3) pages.push('...')
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  for (let p = start; p <= end; p++) pages.push(p)
  if (current < total - 2) pages.push('...')
  pages.push(total)
  return pages
})

async function loadAuditLogs(page = auditPage.value) {
  const target = Math.max(1, Math.min(page, auditTotalPages.value || 1))
  auditLoading.value = true
  try {
    const res = await api.get('/admin/audit-logs', {
      params: { page: target, page_size: auditPageSize.value },
    })
    const data = res.data || {}
    auditLogs.value = Array.isArray(data) ? data : (data.items || [])
    auditTotal.value = Number(data.total ?? auditLogs.value.length)
    auditPage.value = Number(data.page ?? target)
    auditTotalPages.value = Number(data.total_pages ?? 1)
  } catch (e) {
    toast.error(extractApiError(e, 'Ошибка загрузки журнала событий'))
  } finally {
    auditLoading.value = false
  }
}

async function loadAll() {
  try {
    const [uRes, hRes, fRes, aRes, cRes] = await Promise.all([
      api.get('/admin/users'),
      api.get('/admin/health-dashboard'),
      api.get('/admin/finance'),
      api.get('/admin/audit-logs', { params: { page: auditPage.value, page_size: auditPageSize.value } }),
      api.get('/products/catalog'),
    ])
    users.value = uRes.data?.items || []
    health.value = hRes.data || { marketplaces_health: [], recent_scraping_jobs: [] }
    finance.value = fRes.data
    const aData = aRes.data || {}
    auditLogs.value = Array.isArray(aData) ? aData : (aData.items || [])
    auditTotal.value = Number(aData.total ?? auditLogs.value.length)
    auditPage.value = Number(aData.page ?? auditPage.value)
    auditTotalPages.value = Number(aData.total_pages ?? 1)
    catalogProducts.value = cRes.data || []
  } catch (e) {
    toast.error(extractApiError(e, 'Ошибка загрузки данных администратора'))
  }
}

async function refreshAllCatalog() {
  if (refreshProgress.active) return
  refreshProgress.active = true
  refreshProgress.current = 0
  refreshProgress.total = 0
  refreshProgress.updated = 0
  refreshProgress.failed = 0
  refreshProgress.currentTitle = 'Загрузка списка каталога...'

  try {
    await loadAll()
    const items = [...catalogProducts.value]
    if (items.length === 0) {
      toast.info('Данные панели обновлены. В каталоге пока нет товаров.')
      return
    }
    refreshProgress.total = items.length

    for (const p of items) {
      refreshProgress.currentTitle = p.title || `#${p.article}`
      try {
        await api.post(
          '/admin/force-reparse',
          { product_id: p.id, simulate_price_drop_pct: 0 },
          { timeout: 60000 }
        )
        refreshProgress.updated++
      } catch {
        refreshProgress.failed++
      } finally {
        refreshProgress.current++
      }
    }

    await loadAll()
    if (refreshProgress.failed === 0) {
      toast.success(`Каталог обновлён: обработано ${refreshProgress.updated} из ${refreshProgress.total} товаров.`)
    } else {
      toast.warning(`Обновлено ${refreshProgress.updated} из ${refreshProgress.total} товаров (ошибок: ${refreshProgress.failed}).`)
    }
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось обновить каталог'))
  } finally {
    refreshProgress.active = false
    refreshProgress.currentTitle = ''
  }
}

const adminModal = ref({
  open: false,
  mode: 'subscription',
  user: null,
  planCode: 'premium',
  durationDays: 30,
  reason: '',
  title: '',
  subtitle: '',
  placeholder: '',
  submitting: false,
})

function closeAdminModal() {
  adminModal.value.open = false
  adminModal.value.user = null
  loadAll()
}

function toggleUserBlock(u) {
  if (u.is_blocked) {
    submitUserBlock(u, 'unblock', 'Разблокировка администратором')
    return
  }
  adminModal.value = {
    open: true,
    mode: 'block',
    user: u,
    planCode: '',
    durationDays: 30,
    reason: '',
    title: 'Блокировка пользователя',
    subtitle: `Пользователь: ${u.email}`,
    placeholder: 'Укажите причину блокировки (будет записана в users.block_reason и аудит)...',
    submitting: false,
  }
}

function changeUserRole(u, planCode) {
  if (planCode === u.role_code) return
  const isGrant = planCode === 'premium'
  adminModal.value = {
    open: true,
    mode: 'subscription',
    user: u,
    planCode,
    durationDays: 30,
    reason: '',
    title: isGrant ? 'Выдача PRO-подписки' : 'Отзыв PRO-подписки (перевод на Free)',
    subtitle: `Пользователь: ${u.email}`,
    placeholder: isGrant
      ? 'Например: Выдано в качестве бонуса / тестирования...'
      : 'Например: Возврат средств / завершение тестового периода...',
    submitting: false,
  }
}

async function submitUserBlock(u, action, reason) {
  try {
    await api.post(`/admin/users/${u.id}/status`, {
      action,
      reason: reason || 'Решение администратора',
    })
    await loadAll()
    toast.success(`Статус пользователя ${u.email} обновлен`)
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось изменить статус пользователя'))
  }
}

async function confirmAdminModal() {
  const m = adminModal.value
  if (!m.user) return
  if (m.mode === 'subscription' && m.planCode === 'premium') {
    const days = Number(m.durationDays)
    if (!Number.isFinite(days) || days < FIELD_LIMITS.adminDurationDays.min || days > FIELD_LIMITS.adminDurationDays.max) {
      toast.error(`Срок действия подписки должен быть от ${FIELD_LIMITS.adminDurationDays.min} до ${FIELD_LIMITS.adminDurationDays.max} дней`)
      return
    }
  }
  if ((m.reason || '').trim().length > FIELD_LIMITS.adminReason.max) {
    toast.error(`Комментарий не должен превышать ${FIELD_LIMITS.adminReason.max} символов`)
    return
  }
  m.submitting = true
  try {
    if (m.mode === 'block') {
      await submitUserBlock(m.user, 'block', (m.reason || '').trim() || 'Решение администратора')
    } else {
      await api.post(`/admin/users/${m.user.id}/subscription`, {
        plan_code: m.planCode,
        duration_days: m.planCode === 'premium' ? Math.max(1, Number(m.durationDays) || 30) : 1,
        reason: (m.reason || '').trim() || 'Изменение тарифа через панель администратора',
      })
      await loadAll()
      toast.success(`Тариф пользователя ${m.user.email} изменен`)
    }
    m.open = false
    m.user = null
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось выполнить действие'))
  } finally {
    m.submitting = false
  }
}

async function rescrapeProduct(productId) {
  rescrapingId.value = productId
  try {
    const { data } = await api.post('/admin/force-reparse', {
      product_id: productId,
      simulate_price_drop_pct: 0,
    })
    await loadAll()
    const first = data.reparsed_products?.[0]
    const refreshed = catalogProducts.value.find((x) => x.id === productId)
    if (!first) {
      toast.success('Данные товара обновлены')
    } else if (first.status === 'unavailable') {
      toast.warning(`Товар «${first.title}» удалён с Wildberries (404)`)
    } else if (!first.in_stock || !first.new_price) {
      toast.info(`Товар «${first.title}» обновлён: нет в наличии на Wildberries`)
    } else {
      const formattedPrice =
        refreshed && refreshed.in_stock && refreshed.current_price
          ? formatRub(refreshed.current_price, refreshed, 'current')
          : formatRub(first.new_price, first, 'current')
      toast.success(`Товар «${first.title}» обновлен: актуальная цена ${formattedPrice}`)
    }
  } catch (e) {
    toast.error(extractApiError(e, 'Ошибка при обновлении товара'))
  } finally {
    rescrapingId.value = null
  }
}

async function runMaintenance() {
  runningMaint.value = true
  try {
    await api.post('/admin/optimize-catalog')
    toast.success('Оптимизация каталога и архивация неактивных товаров успешно выполнены')
    await loadAll()
  } catch (e) {
    toast.error(extractApiError(e, 'Ошибка обслуживания БД'))
  } finally {
    runningMaint.value = false
  }
}

onMounted(loadAll)
</script>
