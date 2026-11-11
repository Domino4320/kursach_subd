<template>
  <div class="max-w-7xl mx-auto px-4 py-8 space-y-6">
    <!-- Заголовок отдельного административного терминала -->
    <div class="bg-ink text-paper-card p-6 border-2 border-ink shadow-brutal flex flex-wrap items-center justify-between gap-4">
      <div>
        <div class="flex items-center gap-2 font-mono text-xs text-signal-orange uppercase font-bold mb-1">
          <span>● ROOT ADMINISTRATOR CONSOLE</span>
          <span>//</span>
          <span>UC-23 • UC-24 • UC-25 • UC-26 • UC-27</span>
        </div>
        <h1 class="font-sans text-2xl font-bold tracking-tight">
          Центр управления СУБД, парсерами, подписками и безопасностью
        </h1>
      </div>

      <div class="flex flex-wrap gap-1.5 font-mono text-xs">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          @click="activeTab = tab.id"
          :class="activeTab === tab.id ? 'bg-signal-orange text-white border-white font-bold' : 'bg-zinc-900 text-zinc-300 border-zinc-700 hover:bg-zinc-800'"
          class="px-3.5 py-2 border transition"
        >
          {{ tab.label }}
        </button>
      </div>
    </div>

    <!-- Уведомление об операции администратора -->
    <div
      v-if="adminFeedback"
      :class="adminError ? 'bg-signal-redBg border-signal-red text-signal-red' : 'bg-signal-greenBg border-signal-green text-signal-green'"
      class="p-3.5 border font-mono text-xs flex items-center justify-between"
    >
      <span>{{ adminFeedback }}</span>
      <button @click="adminFeedback = ''" class="font-bold">✕</button>
    </div>

    <!-- ВКЛАДКА 1: UC-25 & UC-27 Мониторинг состояния парсеров и ручной перепарсинг -->
    <div v-if="activeTab === 'health'" class="space-y-6">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 font-mono">
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Активных товаров в расписании</div>
          <div class="text-2xl font-bold mt-1">{{ healthData?.queues?.total_active_tracked_products || 0 }}</div>
          <div class="text-[11px] text-ink-muted mt-1">Ожидают обновления: {{ healthData?.queues?.products_due_for_update || 0 }}</div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Запросов за 24ч</div>
          <div class="text-2xl font-bold text-signal-green mt-1">{{ healthData?.totals_24h?.total_requests || 0 }}</div>
          <div class="text-[11px] text-ink-muted mt-1">Очередь high_priority: {{ healthData?.queues?.high_priority_queue_pending || 0 }}</div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Упавших задач (Failed)</div>
          <div class="text-2xl font-bold text-signal-red mt-1">{{ healthData?.totals_24h?.failed_jobs || 0 }}</div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Anti-Bot блокировок (429/403)</div>
          <div class="text-2xl font-bold text-signal-amber mt-1">{{ healthData?.totals_24h?.antibot_blocks || 0 }}</div>
          <div class="text-[11px] text-ink-muted mt-1">Exponential Backoff активен</div>
        </div>
      </div>

      <!-- UC-27: Ручной запуск перепарсинга и сброс кэша Redis -->
      <div class="terminal-card p-6 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-ink pb-3">
          <div>
            <span class="badge-mono bg-signal-orange text-white mr-2">UC-27 & UC-20</span>
            <h2 class="inline font-sans font-bold text-lg">
              Принудительный перепарсинг (Force Re-parse), сброс Redis-кэша и оптимизация каталога
            </h2>
          </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-12 gap-4 items-end font-mono text-xs">
          <div class="md:col-span-5">
            <label class="block text-[11px] uppercase text-ink-muted mb-1">Выберите товар (или все активные)</label>
            <select v-model="reparseForm.product_id" class="input-terminal">
              <option :value="null">Все активные товары (Пакетный Force Re-parse)</option>
              <option v-for="p in catalogProducts" :key="p.id" :value="p.id">
                #{{ p.article }} — {{ p.title.slice(0, 50) }} ({{ p.current_price }} ₽)
              </option>
            </select>
          </div>

          <div class="md:col-span-3">
            <label class="block text-[11px] uppercase text-ink-muted mb-1">
              Симуляция падения цены (для теста UC-18)
            </label>
            <select v-model.number="reparseForm.simulate_price_drop_pct" class="input-terminal">
              <option :value="0">0% (Реальная цена маркетплейса)</option>
              <option :value="10">−10% (Сработает алерт снижения цены!)</option>
              <option :value="20">−20% (Глубокая распродажа)</option>
            </select>
          </div>

          <div class="md:col-span-4 flex gap-2">
            <button @click="triggerForceReparse" :disabled="reparsing" class="btn-primary flex-1">
              {{ reparsing ? 'Перепарсинг...' : '⚡ Force Re-parse + Сброс кэша [UC-27]' }}
            </button>
            <button
              @click="triggerCatalogCleanup"
              class="btn-secondary"
              title="UC-20: Вызвать хранимую процедуру sp_cleanup_inactive_catalog"
            >
              Очистка [UC-20]
            </button>
          </div>
        </div>
      </div>

      <!-- Представление v_scraper_health_dashboard по маркетплейсам -->
      <div class="terminal-card p-6">
        <h3 class="font-sans font-bold text-base mb-3">
          Метрики маркетплейсов (Представление БД <code class="font-mono text-signal-orange">v_scraper_health_dashboard</code>)
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full font-mono text-xs border-collapse">
            <thead>
              <tr class="bg-ink text-white text-left">
                <th class="p-2.5">Маркетплейс</th>
                <th class="p-2.5">Всего запросов (24ч)</th>
                <th class="p-2.5">Успешно (HTTP 200)</th>
                <th class="p-2.5">Anti-Bot (429/403)</th>
                <th class="p-2.5">Success Rate (%)</th>
                <th class="p-2.5">Средний отклик (мс)</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="mp in healthData?.marketplaces_health || []"
                :key="mp.marketplace_id"
                class="border-b border-ink bg-white"
              >
                <td class="p-2.5 font-bold uppercase">{{ mp.marketplace_name }} ({{ mp.marketplace_code }})</td>
                <td class="p-2.5">{{ mp.total_requests_24h }}</td>
                <td class="p-2.5 text-signal-green font-bold">{{ mp.success_requests_24h }}</td>
                <td class="p-2.5 text-signal-amber font-bold">{{ mp.antibot_blocks_24h }}</td>
                <td class="p-2.5 font-bold">{{ mp.success_rate_pct }}%</td>
                <td class="p-2.5">{{ mp.avg_response_time_ms }} ms</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ВКЛАДКА 2: UC-23 Управление пользователями и блокировками -->
    <div v-if="activeTab === 'users'" class="terminal-card p-6 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-ink pb-4">
        <div>
          <span class="badge-mono bg-ink text-white mr-2">UC-23</span>
          <h2 class="inline font-sans font-bold text-lg">
            Управление пользователями, блокировками и сессиями (Триггер <code class="text-signal-orange">trg_enforce_user_block</code>)
          </h2>
        </div>

        <div class="flex flex-wrap gap-2 font-mono text-xs">
          <input
            v-model="userFilters.search"
            @input="fetchAdminUsers"
            type="text"
            placeholder="Поиск по Email или имени..."
            class="input-terminal !w-56 !py-1.5"
          />
          <select v-model="userFilters.role_code" @change="fetchAdminUsers" class="input-terminal !w-40 !py-1.5">
            <option value="">Все роли</option>
            <option value="free">Free</option>
            <option value="premium">Premium (PRO)</option>
            <option value="admin">Admin</option>
          </select>
        </div>
      </div>

      <div class="overflow-x-auto">
        <table class="w-full font-mono text-xs border-collapse">
          <thead>
            <tr class="bg-ink text-white text-left">
              <th class="p-2.5">ID / Email</th>
              <th class="p-2.5">Роль / Лимит</th>
              <th class="p-2.5">Товаров / Сессий</th>
              <th class="p-2.5">Статус</th>
              <th class="p-2.5">Действия администратора (UC-23 & UC-24)</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="u in adminUsers"
              :key="u.id"
              class="border-b border-ink bg-white hover:bg-paper-muted"
            >
              <td class="p-2.5">
                <div class="font-bold">#{{ u.id }} {{ u.email }}</div>
                <div class="text-[11px] text-ink-muted">{{ u.full_name }}</div>
              </td>
              <td class="p-2.5">
                <span class="badge-mono bg-paper-muted uppercase">{{ u.role_code }}</span>
                <span class="ml-1 text-ink-muted">(макс. {{ u.max_tracked_products }})</span>
              </td>
              <td class="p-2.5">
                Отслеж: <strong>{{ u.active_tracked_count }}</strong> | Сессий: <strong>{{ u.active_sessions_count }}</strong>
              </td>
              <td class="p-2.5">
                <span
                  v-if="u.is_blocked"
                  class="badge-mono bg-signal-redBg text-signal-red border-signal-red"
                >
                  BLOCKED ({{ u.block_reason }})
                </span>
                <span v-else class="badge-mono bg-signal-greenBg text-signal-green border-signal-green">
                  ACTIVE
                </span>
              </td>
              <td class="p-2.5 space-x-1.5">
                <button
                  v-if="!u.is_blocked"
                  @click="changeUserStatus(u, 'block')"
                  class="btn-secondary !py-1 !px-2 !text-signal-red !border-signal-red"
                >
                  Блок [UC-23]
                </button>
                <button
                  v-else
                  @click="changeUserStatus(u, 'unblock')"
                  class="btn-secondary !py-1 !px-2 !text-signal-green !border-signal-green"
                >
                  Разблок
                </button>
                <button
                  @click="changeUserStatus(u, 'revoke_sessions')"
                  class="btn-secondary !py-1 !px-2"
                >
                  Сброс JWT
                </button>
                <button
                  v-if="u.role_code !== 'admin'"
                  @click="grantManualSubscription(u, u.role_code === 'premium' ? 'free' : 'premium')"
                  class="btn-dark !py-1 !px-2"
                >
                  {{ u.role_code === 'premium' ? 'Снять PRO' : 'Выдать PRO [UC-24]' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ВКЛАДКА 3: UC-24 Финансовая аналитика и управление подписками -->
    <div v-if="activeTab === 'finance'" class="space-y-6">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 font-mono">
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Общая выручка (RUB)</div>
          <div class="text-2xl font-bold text-signal-green mt-1">
            {{ formatRub(financeData?.summary?.total_revenue_rub) }}
          </div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Успешных / Отклоненных оплат</div>
          <div class="text-2xl font-bold mt-1">
            {{ financeData?.summary?.succeeded_payments_count || 0 }} /
            <span class="text-signal-red">{{ financeData?.summary?.failed_payments_count || 0 }}</span>
          </div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Активных PRO-подписчиков</div>
          <div class="text-2xl font-bold text-signal-orange mt-1">
            {{ financeData?.summary?.active_premium_users || 0 }}
          </div>
        </div>
        <div class="terminal-card p-4">
          <div class="text-[11px] uppercase text-ink-muted">Конверсия Free → PRO</div>
          <div class="text-2xl font-bold mt-1">
            {{ financeData?.summary?.premium_conversion_pct || 0 }}%
          </div>
        </div>
      </div>

      <div class="terminal-card p-6">
        <h3 class="font-sans font-bold text-base mb-3">
          Реестр транзакций платежного шлюза (Представление <code class="font-mono text-signal-orange">v_admin_financial_metrics</code>)
        </h3>
        <div class="overflow-x-auto">
          <table class="w-full font-mono text-xs border-collapse">
            <thead>
              <tr class="bg-ink text-white text-left">
                <th class="p-2.5">ID транзакции</th>
                <th class="p-2.5">Пользователь</th>
                <th class="p-2.5">Сумма</th>
                <th class="p-2.5">Статус</th>
                <th class="p-2.5">Подпись Webhook</th>
                <th class="p-2.5">Дата</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="pay in financeData?.payments || []"
                :key="pay.id"
                class="border-b border-ink bg-white"
              >
                <td class="p-2.5 font-bold">{{ pay.external_payment_id }}</td>
                <td class="p-2.5">{{ pay.user_email }}</td>
                <td class="p-2.5 font-bold">{{ formatRub(pay.amount) }}</td>
                <td class="p-2.5">
                  <span
                    :class="pay.status === 'succeeded' ? 'bg-signal-greenBg text-signal-green' : 'bg-signal-redBg text-signal-red'"
                    class="badge-mono"
                  >
                    {{ pay.status }}
                  </span>
                </td>
                <td class="p-2.5">
                  {{ pay.webhook_signature_valid === false ? '❌ INVALID HMAC' : '✓ VALID' }}
                </td>
                <td class="p-2.5 text-ink-muted">{{ new Date(pay.created_at).toLocaleString('ru-RU') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- ВКЛАДКА 4: UC-26 Журнал системного аудита и логов ошибок -->
    <div v-if="activeTab === 'audit'" class="terminal-card p-6 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-ink pb-3">
        <div>
          <span class="badge-mono bg-ink text-white mr-2">UC-26</span>
          <h2 class="inline font-sans font-bold text-lg">Журнал аудита и логов ошибок (`audit_logs`)</h2>
        </div>
        <div class="flex gap-2 font-mono text-xs">
          <select v-model="auditSeverity" @change="fetchAuditLogs" class="input-terminal !w-44 !py-1.5">
            <option value="">Все уровни</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
          <button @click="fetchAuditLogs" class="btn-secondary !py-1.5">Обновить</button>
        </div>
      </div>

      <div class="space-y-2 font-mono text-xs max-h-[540px] overflow-y-auto">
        <div
          v-for="log in auditLogs"
          :key="log.id"
          class="p-3 bg-white border border-ink flex flex-col gap-1"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span
                :class="{
                  'bg-signal-red text-white': log.severity === 'ERROR',
                  'bg-signal-amber text-white': log.severity === 'WARNING',
                  'bg-ink text-white': log.severity === 'INFO',
                }"
                class="px-2 py-0.5 font-bold text-[10px]"
              >
                {{ log.severity }}
              </span>
              <span class="font-bold text-signal-orange">{{ log.event_type }}</span>
              <span class="text-ink-muted">[{{ log.entity_type }}: {{ log.entity_id }}]</span>
            </div>
            <span class="text-ink-muted text-[11px]">
              {{ log.actor_email || 'SYSTEM / TRIGGER' }} • {{ new Date(log.created_at).toLocaleString('ru-RU') }}
            </span>
          </div>
          <div class="text-ink">{{ log.description }}</div>
          <pre
            v-if="log.details_json && Object.keys(log.details_json).length"
            class="mt-1 p-2 bg-paper-muted text-[11px] overflow-x-auto"
          >{{ JSON.stringify(log.details_json) }}</pre>
        </div>
      </div>
    </div>

    <!-- ВКЛАДКА 5: Живая интроспекция объектов СУБД PostgreSQL (для защиты курсовой) -->
    <div v-if="activeTab === 'db_objects'" class="grid grid-cols-1 md:grid-cols-2 gap-6 font-mono text-xs">
      <div class="terminal-card p-5">
        <h3 class="font-sans font-bold text-base mb-3 border-b border-ink pb-2">
          Таблицы в схеме public ({{ dbObjects?.tables?.length || 0 }} шт.)
        </h3>
        <div class="grid grid-cols-2 gap-1.5">
          <div v-for="t in dbObjects?.tables || []" :key="t" class="p-1.5 bg-paper-muted border border-ink">
            🐘 {{ t }}
          </div>
        </div>
      </div>

      <div class="space-y-6">
        <div class="terminal-card p-5">
          <h3 class="font-sans font-bold text-base mb-3 border-b border-ink pb-2">
            Активные Триггеры PL/pgSQL ({{ dbObjects?.triggers?.length || 0 }} шт.)
          </h3>
          <ul class="space-y-1.5">
            <li v-for="tg in dbObjects?.triggers || []" :key="tg.trigger_name" class="p-1.5 bg-white border border-ink">
              <strong class="text-signal-orange">{{ tg.trigger_name }}</strong> → таблица <code>{{ tg.table_name }}</code>
            </li>
          </ul>
        </div>

        <div class="terminal-card p-5">
          <h3 class="font-sans font-bold text-base mb-3 border-b border-ink pb-2">
            Хранимые Функции, Процедуры и Представления (VIEW)
          </h3>
          <div class="space-y-1.5">
            <div v-for="rt in dbObjects?.routines || []" :key="rt.routine_name" class="p-1.5 bg-white border border-ink">
              <span class="badge-mono bg-ink text-white mr-2">{{ rt.kind }}</span>
              <strong>{{ rt.routine_name }}()</strong>
            </div>
            <div v-for="v in dbObjects?.views || []" :key="v" class="p-1.5 bg-paper-muted border border-ink">
              <span class="badge-mono bg-signal-green text-white mr-2">VIEW</span>
              <strong>{{ v }}</strong>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import api from '../api/client'

const tabs = [
  { id: 'health', label: '[UC-25 & 27] Парсеры и Кэш' },
  { id: 'users', label: '[UC-23] Пользователи и Блокировки' },
  { id: 'finance', label: '[UC-24] Финансы и Подписки' },
  { id: 'audit', label: '[UC-26] Журнал Аудита' },
  { id: 'db_objects', label: '[СУБД] Объекты PostgreSQL' },
]

const activeTab = ref('health')
const adminFeedback = ref('')
const adminError = ref(false)

const healthData = ref(null)
const catalogProducts = ref([])
const reparsing = ref(false)
const reparseForm = reactive({
  product_id: null,
  simulate_price_drop_pct: 10,
})

const adminUsers = ref([])
const userFilters = reactive({
  search: '',
  role_code: '',
})

const financeData = ref(null)
const auditLogs = ref([])
const auditSeverity = ref('')
const dbObjects = ref(null)

const fetchHealth = async () => {
  const [hRes, cRes] = await Promise.all([
    api.get('/admin/health-dashboard'),
    api.get('/products/catalog'),
  ])
  healthData.value = hRes.data
  catalogProducts.value = cRes.data
}

const fetchAdminUsers = async () => {
  const res = await api.get('/admin/users', {
    params: {
      search: userFilters.search || undefined,
      role_code: userFilters.role_code || undefined,
    },
  })
  adminUsers.value = res.data.items
}

const fetchFinance = async () => {
  const res = await api.get('/admin/finance')
  financeData.value = res.data
}

const fetchAuditLogs = async () => {
  const res = await api.get('/admin/audit-logs', {
    params: { severity: auditSeverity.value || undefined },
  })
  auditLogs.value = res.data
}

const fetchDbObjects = async () => {
  const res = await api.get('/admin/db-objects-summary')
  dbObjects.value = res.data
}

const triggerForceReparse = async () => {
  reparsing.value = true
  adminFeedback.value = ''
  adminError.value = false
  try {
    const res = await api.post('/admin/force-reparse', reparseForm)
    adminFeedback.value = `[UC-27] Перепарсено позиций: ${res.data.reparsed_products.length}, очищено ключей Redis: ${res.data.flushed_redis_keys}. Новые котировки записаны в БД!`
    await fetchHealth()
  } catch (err) {
    adminError.value = true
    adminFeedback.value = err.response?.data?.detail || 'Ошибка принудительного перепарсинга'
  } finally {
    reparsing.value = false
  }
}

const triggerCatalogCleanup = async () => {
  try {
    const res = await api.post('/admin/optimize-catalog')
    adminError.value = false
    adminFeedback.value = `[UC-20] Процедура sp_cleanup_inactive_catalog выполнена: заморожено пользователей — ${res.data.paused_users_count}, архивировано товаров — ${res.data.archived_products_count}`
  } catch (err) {
    adminError.value = true
    adminFeedback.value = 'Ошибка запуска процедуры очистки'
  }
}

const changeUserStatus = async (user, action) => {
  let reason = 'Подозрительная активность / решение администратора'
  if (action === 'block') {
    const input = window.prompt(`Укажите причину блокировки пользователя ${user.email}:`, reason)
    if (input === null) return
    reason = input || reason
  }
  try {
    const res = await api.post(`/admin/users/${user.id}/status`, { action, reason })
    adminError.value = false
    adminFeedback.value = res.data.message
    await fetchAdminUsers()
  } catch (err) {
    adminError.value = true
    adminFeedback.value = err.response?.data?.detail || 'Ошибка операции'
  }
}

const grantManualSubscription = async (user, newPlan) => {
  try {
    const res = await api.post(`/admin/users/${user.id}/subscription`, {
      plan_code: newPlan,
      duration_days: 30,
      reason: 'Ручное переключение тарифа из админ-терминала (UC-24)',
    })
    adminError.value = false
    adminFeedback.value = res.data.message
    await fetchAdminUsers()
  } catch (err) {
    adminError.value = true
    adminFeedback.value = err.response?.data?.detail || 'Ошибка смены тарифа'
  }
}

const formatRub = (v) =>
  new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(v || 0)

watch(activeTab, (tab) => {
  if (tab === 'health') fetchHealth()
  if (tab === 'users') fetchAdminUsers()
  if (tab === 'finance') fetchFinance()
  if (tab === 'audit') fetchAuditLogs()
  if (tab === 'db_objects') fetchDbObjects()
})

onMounted(() => {
  fetchHealth()
})
</script>
