<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
    <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 dark:text-white tracking-tight">
          Тарифные планы и оплата
        </h1>
        <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
          {{ auth.isAdmin
            ? 'Параметры административного доступа и квоты отслеживания товаров'
            : 'Управляйте подпиской, расширяйте лимиты отслеживаемых товаров и просматривайте историю платежей' }}
        </p>
      </div>
      <div class="flex flex-col sm:items-end gap-1">
        <div class="flex items-center gap-3">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Текущий статус:</span>
          <span
            class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold"
            :class="auth.isPremium
              ? 'bg-[#C59626]/15 text-[#9A7214] dark:bg-[#E5B94C]/15 dark:text-[#E5B94C] border border-[#C59626]/30 dark:border-[#E5B94C]/30'
              : 'bg-slate-200/80 dark:bg-slate-800 text-slate-700 dark:text-slate-300'"
          >
            <span class="w-2 h-2 rounded-full" :class="auth.isPremium ? 'bg-[#C59626] dark:bg-[#E5B94C]' : 'bg-slate-400'"></span>
            {{ auth.isAdmin ? 'Администратор' : (auth.isPremium ? 'PRO План активен' : 'Базовый план (Free)') }}
          </span>
        </div>
        <div v-if="!auth.isAdmin && auth.isPremium && subExpiresFormatted" class="text-xs text-slate-500 dark:text-slate-400">
          Срок подписки: до <strong class="text-[#151922] dark:text-[#E5B94C]">{{ subExpiresFormatted }}</strong>
          <span v-if="subDaysLeft !== null"> (осталось {{ subDaysLeft }} дн.)</span>
        </div>
      </div>
    </div>

    <div v-if="auth.isAdmin" class="saas-card p-6 sm:p-8 border-2 border-[#C59626]/50 dark:border-[#E5B94C]/40 space-y-5">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white">
            Учётная запись администратора
          </h2>
          <p class="mt-1.5 text-sm text-slate-600 dark:text-slate-300 max-w-2xl">
            Для учётной записи администратора доступны все возможности тарифа PRO — оплата подписки не требуется.
          </p>
        </div>
      </div>

      <ul class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm text-slate-700 dark:text-slate-200 pt-2">
        <li class="flex items-center gap-2.5">
          <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
          </svg>
          <span>Отслеживание до <strong>{{ maxLimit }} товаров</strong> одновременно</span>
        </li>
        <li class="flex items-center gap-2.5">
          <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
          </svg>
          <span>ИИ-анализ отзывов и сводка плюсов/минусов</span>
        </li>
        <li class="flex items-center gap-2.5">
          <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
          </svg>
          <span>Математический прогноз цен на 7 дней и подбор аналогов</span>
        </li>
        <li class="flex items-center gap-2.5">
          <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
          </svg>
          <span>Полная выгрузка истории цен в <strong>CSV, JSON и PDF</strong></span>
        </li>
      </ul>
    </div>

    <div v-else class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="saas-card p-6 sm:p-8 flex flex-col justify-between relative overflow-hidden">
        <div>
          <div class="flex items-center justify-between">
            <h2 class="text-xl font-bold text-slate-900 dark:text-white">Базовый (Free)</h2>
            <span class="badge-neutral">Для старта</span>
          </div>
          <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">
            Отлично подходит для знакомства с сервисом и отслеживания самых нужных покупок.
          </p>
          <div class="mt-6 flex items-baseline gap-1">
            <span class="text-4xl font-extrabold text-slate-900 dark:text-white">{{ formatPrice(0) }}</span>
            <span class="text-sm text-slate-500 dark:text-slate-400">/ навсегда</span>
          </div>

          <ul class="mt-6 space-y-3 text-sm text-slate-600 dark:text-slate-300">
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Отслеживание до <strong>5 товаров</strong> одновременно</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>История цен и графики динамики</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-emerald-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Уведомления о снижении цены в Telegram</span>
            </li>
            <li class="flex items-center gap-2.5 text-slate-400 dark:text-slate-500">
              <svg class="w-5 h-5 text-slate-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
              <span>Прогноз цен, подбор аналогов и сводка отзывов</span>
            </li>
            <li class="flex items-center gap-2.5 text-slate-400 dark:text-slate-500">
              <svg class="w-5 h-5 text-slate-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
              <span>Экспорт аналитики в CSV / JSON / PDF</span>
            </li>
          </ul>
        </div>

        <div class="mt-8 pt-6 border-t border-slate-100 dark:border-slate-800">
          <button
            disabled
            class="w-full py-2.5 px-4 rounded-xl text-sm font-semibold bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 cursor-default"
          >
            {{ auth.isPremium ? 'Включено в ваш тариф' : 'Ваш текущий тариф' }}
          </button>
        </div>
      </div>

      <div class="saas-card p-6 sm:p-8 flex flex-col justify-between relative overflow-hidden border-2 border-indigo-600 dark:border-indigo-500 shadow-md">
        <div class="absolute top-0 right-0 bg-indigo-600 text-white text-[11px] font-bold uppercase tracking-wider px-3 py-1 rounded-bl-xl">
          Популярный выбор
        </div>

        <div>
          <div class="flex items-center justify-between pr-28">
            <h2 class="text-xl font-bold text-slate-900 dark:text-white">Профессиональный (PRO)</h2>
          </div>
          <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">
            Для активных покупателей и селлеров: расширенные лимиты, глубокая аналитика и экспорт отчетов.
          </p>
          <div class="mt-6 flex items-baseline gap-2">
            <span class="text-4xl font-extrabold text-indigo-600 dark:text-indigo-400">{{ formatPrice(490) }}</span>
            <span class="text-sm text-slate-500 dark:text-slate-400">/ 30 дней</span>
          </div>

          <ul class="mt-6 space-y-3 text-sm text-slate-600 dark:text-slate-300">
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Отслеживание до <strong>100 товаров</strong> одновременно</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Анализ отзывов покупателей с выделением плюсов и минусов</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Математический прогноз цен на 7 дней вперед</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Поиск более выгодных аналогов в категории</span>
            </li>
            <li class="flex items-center gap-2.5">
              <svg class="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              </svg>
              <span>Полная выгрузка истории цен в <strong>CSV, JSON и PDF</strong></span>
            </li>
          </ul>
        </div>

        <div class="mt-8 pt-6 border-t border-slate-100 dark:border-slate-800 space-y-3">
          <div
            v-if="auth.isPremium && subExpiresFormatted"
            class="p-3 rounded-xl bg-[#C59626]/10 dark:bg-[#E5B94C]/10 border border-[#C59626]/25 dark:border-[#E5B94C]/25 text-xs flex items-center justify-between"
          >
            <span class="text-slate-600 dark:text-slate-300">Активна до:</span>
            <span class="font-semibold text-[#9A7214] dark:text-[#E5B94C]">
              {{ subExpiresFormatted }} ({{ subDaysLeft }} дн.)
            </span>
          </div>

          <button
            v-if="!auth.isPremium"
            @click="startCheckout"
            :disabled="loadingCheckout"
            class="btn-primary w-full py-3"
          >
            {{ loadingCheckout ? 'Переход к оплате...' : `Подключить PRO за ${formatPrice(490)}` }}
          </button>

          <button
            v-else
            disabled
            class="w-full py-2.5 px-4 rounded-xl text-sm font-semibold bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60 cursor-default"
          >
            Подписка PRO активна
          </button>

          <button
            v-if="auth.isPremium && auth.user?.subscription_auto_renew !== false"
            @click="cancelSubscription"
            :disabled="cancellingSub"
            class="btn-danger w-full py-2.5 text-xs font-semibold"
          >
            {{ cancellingSub ? 'Отключение автопродления...' : 'Отменить автопродление на следующий месяц' }}
          </button>

          <div
            v-else-if="auth.isPremium && auth.user?.subscription_auto_renew === false"
            class="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/60 text-xs text-amber-800 dark:text-amber-300 space-y-3"
          >
            <div>
              Автопродление отключено — оплата за следующий месяц списываться не будет. Доступ к тарифу PRO действует
              <span v-if="subExpiresFormatted">до <strong>{{ subExpiresFormatted }}</strong></span>
              <span v-else>до конца оплаченного периода</span>.
            </div>
            <button
              type="button"
              @click="resumeSubscription"
              :disabled="resumingSub"
              class="w-full py-2 px-3 rounded-xl font-semibold text-xs bg-emerald-600 hover:bg-emerald-700 text-white transition-colors disabled:opacity-50"
            >
              {{ resumingSub ? 'Включение автопродления...' : 'Возобновить автопродление подписки' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="saas-card p-6">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h3 class="text-base font-semibold text-slate-900 dark:text-white">Использование квоты товаров</h3>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Вы отслеживаете {{ trackedCount }} из {{ maxLimit }} доступных товаров по вашему тарифу
          </p>
        </div>
        <span class="text-sm font-bold text-indigo-600 dark:text-indigo-400">
          {{ trackedCount }} / {{ maxLimit }}
        </span>
      </div>
      <div class="mt-3 w-full h-2.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
        <div
          class="h-full bg-indigo-600 dark:bg-indigo-500 rounded-full transition-all duration-300"
          :style="{ width: `${Math.min(100, Math.round((trackedCount / maxLimit) * 100))}%` }"
        ></div>
      </div>
    </div>

    <div v-if="!auth.isAdmin" class="saas-card overflow-hidden">
      <div class="px-6 py-4 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between">
        <div>
          <h3 class="text-base font-semibold text-slate-900 dark:text-white">История операций</h3>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">Все созданные счета и оплаты подписки</p>
        </div>
        <button @click="loadHistory" class="btn-secondary text-xs py-1.5 px-3">
          Обновить
        </button>
      </div>

      <div v-if="payments.length === 0" class="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
        У вас пока нет платежных операций.
      </div>

      <div v-else class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="border-b border-slate-200/80 dark:border-slate-800 text-xs font-semibold text-slate-500 dark:text-slate-400 bg-slate-50/50 dark:bg-slate-900/50">
              <th class="py-3 px-6">Дата</th>
              <th class="py-3 px-6">Номер транзакции</th>
              <th class="py-3 px-6">Тариф</th>
              <th class="py-3 px-6">Сумма</th>
              <th class="py-3 px-6">Статус</th>
              <th class="py-3 px-6 text-right">Действие</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-200/60 dark:divide-slate-800/80 text-sm">
            <tr v-for="tx in payments" :key="tx.id" class="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors">
              <td class="py-3.5 px-6 text-slate-600 dark:text-slate-300 whitespace-nowrap">
                {{ formatDate(tx.created_at) }}
              </td>
              <td class="py-3.5 px-6 font-mono text-xs text-slate-500 dark:text-slate-400">
                {{ tx.external_payment_id }}
              </td>
              <td class="py-3.5 px-6 font-medium text-slate-900 dark:text-white">
                PRO Подписка ({{ tx.duration_days }} дн.)
              </td>
              <td class="py-3.5 px-6 font-semibold text-slate-900 dark:text-white">
                {{ formatPrice(tx.amount) }}
              </td>
              <td class="py-3.5 px-6">
                <span v-if="tx.status === 'succeeded'" class="badge-success">
                  Оплачено
                </span>
                <span v-else-if="tx.status === 'pending'" class="badge-warning">
                  Ожидает оплаты
                </span>
                <span v-else-if="tx.status === 'cancelled'" class="badge-danger">
                  Отменён
                </span>
                <span v-else class="badge-danger">
                  Отклонён
                </span>
              </td>
              <td class="py-3.5 px-6 text-right">
                <div v-if="tx.status === 'pending'" class="inline-flex items-center gap-3">
                  <router-link
                    :to="`/app/checkout/${tx.external_payment_id}?amount=${tx.amount}`"
                    class="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline whitespace-nowrap"
                  >
                    Перейти к оплате →
                  </router-link>
                  <button
                    type="button"
                    @click="cancelPendingPayment(tx)"
                    :disabled="cancellingPayId === tx.external_payment_id"
                    class="text-xs font-medium text-rose-600 dark:text-rose-400 hover:underline disabled:opacity-50"
                  >
                    {{ cancellingPayId === tx.external_payment_id ? 'Отмена...' : 'Отменить' }}
                  </button>
                </div>
                <span v-else class="text-xs text-slate-400">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useCurrency } from '../composables/useCurrency'
import { useToast } from '../composables/useToast'
import { extractApiError } from '../utils/validation'
import api from '../api/client'

const auth = useAuthStore()
const { formatPrice } = useCurrency()
const router = useRouter()
const toast = useToast()

const payments = ref([])
const loadingCheckout = ref(false)
const cancellingSub = ref(false)
const resumingSub = ref(false)
const cancellingPayId = ref('')

const trackedCount = computed(() => auth.user?.tracked_count || 0)
const maxLimit = computed(() => auth.user?.role?.max_tracked_products || 5)

const subExpiresFormatted = computed(() => {
  const exp = auth.user?.subscription_expires_at
  if (!exp) return null
  return new Date(exp).toLocaleDateString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  })
})

const subDaysLeft = computed(() => {
  const exp = auth.user?.subscription_expires_at
  if (!exp) return null
  const diffMs = new Date(exp).getTime() - Date.now()
  return Math.max(0, Math.ceil(diffMs / (1000 * 60 * 60 * 24)))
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

async function loadHistory() {
  if (auth.isAdmin) return
  try {
    const payRes = await api.get('/payments/my-history')
    payments.value = payRes.data || []
  } catch (e) {
    console.error(e)
  }
}

async function startCheckout() {
  loadingCheckout.value = true
  try {
    const { data } = await api.post('/payments/checkout', {
      plan_code: 'premium',
      duration_days: 30,
    })
    router.push(`/app/checkout/${data.external_payment_id}?amount=${data.amount}`)
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось создать счет на оплату'))
  } finally {
    loadingCheckout.value = false
  }
}

async function cancelPendingPayment(tx) {
  if (!tx?.external_payment_id) return
  cancellingPayId.value = tx.external_payment_id
  try {
    const { data } = await api.post(`/payments/session/${tx.external_payment_id}/cancel`)
    toast.success(data.message || 'Счёт отменён')
    await loadHistory()
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось отменить счёт'))
  } finally {
    cancellingPayId.value = ''
  }
}

async function cancelSubscription() {
  if (!confirm('Отключить автопродление подписки PRO на следующий месяц? Доступ ко всем функциям PRO сохранится до конца оплаченного периода.')) return
  cancellingSub.value = true
  try {
    const { data } = await api.post('/payments/cancel-subscription')
    toast.success(data.message || 'Автопродление отключено')
    await auth.fetchMe()
    await loadHistory()
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось отключить автопродление'))
  } finally {
    cancellingSub.value = false
  }
}

async function resumeSubscription() {
  resumingSub.value = true
  try {
    const { data } = await api.post('/payments/resume-subscription')
    toast.success(data.message || 'Автопродление подписки возобновлено')
    await auth.fetchMe()
    await loadHistory()
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось возобновить автопродление'))
  } finally {
    resumingSub.value = false
  }
}

onMounted(async () => {
  await auth.fetchMe()
  await loadHistory()
})
</script>
