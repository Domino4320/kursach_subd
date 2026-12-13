<template>
  <div class="min-h-[80vh] flex items-center justify-center px-4 py-12">
    <div class="w-full max-w-md saas-card p-6 sm:p-8 space-y-6">
      <div class="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-4">
        <div class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center font-bold text-sm shadow-sm">
            Pay
          </div>
          <div>
            <div class="text-sm font-bold text-slate-900 dark:text-white">Безопасная оплата</div>
            <div class="text-[11px] text-slate-400">Защищенное соединение SSL</div>
          </div>
        </div>
        <div class="text-right">
          <div class="text-xs text-slate-400">К оплате</div>
          <div class="text-xl font-extrabold text-indigo-600 dark:text-indigo-400">{{ formatPrice(sessionInfo?.amount || amount) }}</div>
        </div>
      </div>

      <div v-if="auth.isAdmin" class="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/60 text-amber-900 dark:text-amber-200 text-sm text-center space-y-3">
        <div class="font-semibold">Для учётной записи администратора оплата подписки не требуется.</div>
        <router-link to="/app/dashboard" class="btn-primary inline-flex text-xs py-2 px-4">
          Вернуться на главную
        </router-link>
      </div>

      <template v-else>
        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/60 dark:border-slate-800 space-y-1.5 text-xs">
          <div class="flex justify-between">
            <span class="text-slate-500 dark:text-slate-400">Назначение:</span>
            <span class="font-semibold text-slate-800 dark:text-slate-200">
              Подписка PulsePrice PRO ({{ sessionInfo?.duration_days || 30 }} дней)
            </span>
          </div>
          <div class="flex justify-between">
            <span class="text-slate-500 dark:text-slate-400">Номер счета:</span>
            <span class="font-mono text-slate-600 dark:text-slate-300">{{ paymentId }}</span>
          </div>
        </div>

        <div v-if="loadingSession" class="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
          Проверка статуса платёжной сессии...
        </div>

        <div v-else-if="resultMsg || sessionInfo?.status === 'succeeded'" class="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm text-center space-y-3">
          <div class="font-semibold">
            {{ resultMsg || 'Этот счёт уже был оплачен ранее. Повторная оплата не требуется.' }}
          </div>
          <router-link to="/app/billing" class="btn-primary inline-flex text-xs py-2 px-4">
            Вернуться к тарифам
          </router-link>
        </div>

        <div v-else-if="sessionInfo && (sessionInfo.status === 'cancelled' || sessionInfo.status === 'failed')" class="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-sm text-center space-y-3">
          <div class="font-semibold">
            Эта платёжная сессия уже закрыта или отменена. Создайте новый счёт на странице тарифов.
          </div>
          <router-link to="/app/billing" class="btn-primary inline-flex text-xs py-2 px-4">
            Перейти к тарифам
          </router-link>
        </div>

        <div v-else-if="errorMsg && !sessionInfo" class="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm text-center space-y-3">
          <div>{{ errorMsg }}</div>
          <router-link to="/app/billing" class="btn-secondary inline-flex text-xs py-2 px-4">
            Вернуться к тарифам
          </router-link>
        </div>

        <form v-else-if="sessionInfo?.status === 'pending'" @submit.prevent="submitPayment('succeeded')" novalidate class="space-y-4">
          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Номер карты</label>
            <input
              v-model="cardNumber"
              @input="onCardNumberInput"
              type="text"
              inputmode="numeric"
              maxlength="19"
              placeholder="2200 7004 1234 5678"
              class="input-field font-mono tracking-wider"
            />
            <p v-if="cardErrors.number" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ cardErrors.number }}
            </p>
          </div>

          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Срок действия</label>
              <input
                v-model="cardExpiry"
                @input="onCardExpiryInput"
                type="text"
                inputmode="numeric"
                maxlength="5"
                placeholder="12/28"
                class="input-field font-mono text-center"
              />
              <p v-if="cardErrors.expiry" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ cardErrors.expiry }}
              </p>
            </div>
            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">CVV / CVC</label>
              <PasswordInput
                v-model="cardCvv"
                @input="cardErrors.cvv = ''"
                inputmode="numeric"
                :maxlength="3"
                placeholder="•••"
                input-class="font-mono text-center"
              />
              <p v-if="cardErrors.cvv" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ cardErrors.cvv }}
              </p>
            </div>
          </div>

          <div class="pt-2 space-y-2.5">
            <button
              type="submit"
              :disabled="processing"
              class="btn-primary w-full py-3 text-sm"
            >
              {{ processing ? 'Обработка платежа...' : `Оплатить ${formatPrice(sessionInfo?.amount || amount)}` }}
            </button>

            <button
              type="button"
              @click="submitPayment('cancelled')"
              :disabled="processing"
              class="btn-secondary w-full py-2.5 text-xs text-slate-500"
            >
              Отменить и вернуться назад
            </button>
          </div>
        </form>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useCurrency } from '../composables/useCurrency'
import { useToast } from '../composables/useToast'
import PasswordInput from '../components/PasswordInput.vue'
import {
  validateCardNumber,
  validateCardExpiry,
  validateCardCvv,
  extractApiError,
} from '../utils/validation'
import api from '../api/client'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { formatPrice } = useCurrency()
const toast = useToast()

const paymentId = route.params.paymentId
const amount = route.query.amount || '490'

const loadingSession = ref(true)
const sessionInfo = ref(null)
const cardNumber = ref('2200 7004 8891 4412')
const cardExpiry = ref('09/28')
const cardCvv = ref('777')
const cardErrors = reactive({ number: '', expiry: '', cvv: '' })
const processing = ref(false)
const resultMsg = ref('')
const errorMsg = ref('')

function onCardNumberInput(e) {
  cardErrors.number = ''
  const digits = String(e.target.value || '').replace(/\D/g, '').slice(0, 16)
  cardNumber.value = digits.replace(/(.{4})/g, '$1 ').trim()
}

function onCardExpiryInput(e) {
  cardErrors.expiry = ''
  const digits = String(e.target.value || '').replace(/\D/g, '').slice(0, 4)
  cardExpiry.value = digits.length > 2 ? `${digits.slice(0, 2)}/${digits.slice(2)}` : digits
}

async function fetchSession() {
  loadingSession.value = true
  try {
    const { data } = await api.get(`/payments/session/${paymentId}`)
    sessionInfo.value = data
  } catch (e) {
    errorMsg.value = extractApiError(e, 'Платёжная сессия не найдена')
    toast.error(errorMsg.value)
  } finally {
    loadingSession.value = false
  }
}

onMounted(async () => {
  if (!auth.isAdmin) {
    await fetchSession()
  } else {
    loadingSession.value = false
  }
})

async function submitPayment(status) {
  if (status === 'succeeded') {
    cardErrors.number = validateCardNumber(cardNumber.value)
    cardErrors.expiry = validateCardExpiry(cardExpiry.value)
    cardErrors.cvv = validateCardCvv(cardCvv.value)
    if (cardErrors.number || cardErrors.expiry || cardErrors.cvv) {
      return
    }
  }

  processing.value = true
  errorMsg.value = ''
  try {
    if (!sessionInfo.value) {
      await fetchSession()
    }
    if (!sessionInfo.value || sessionInfo.value.status !== 'pending') {
      toast.error('Эта платёжная сессия уже закрыта или оплачена.')
      return
    }

    const sig =
      status === 'succeeded'
        ? sessionInfo.value.valid_signature_succeeded
        : status === 'cancelled'
          ? sessionInfo.value.valid_signature_cancelled
          : sessionInfo.value.valid_signature_failed

    await api.post(
      '/payments/webhook',
      {
        external_payment_id: paymentId,
        event_status: status,
        card_pan_masked: cardNumber.value,
      },
      {
        headers: {
          'X-Webhook-Signature': sig,
        },
      }
    )
    await auth.fetchMe()
    if (status === 'succeeded') {
      sessionInfo.value = { ...sessionInfo.value, status: 'succeeded' }
      resultMsg.value = 'Оплата прошла успешно! Тариф PRO активирован.'
      toast.success(resultMsg.value)
    } else {
      toast.info('Оплата отменена')
      router.push('/app/billing')
    }
  } catch (e) {
    const msg = extractApiError(e, 'Ошибка проведения платежа')
    toast.error(msg)
    if (e.response?.status === 409) {
      await fetchSession()
    }
  } finally {
    processing.value = false
  }
}
</script>
