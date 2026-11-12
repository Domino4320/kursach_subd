<template>
  <div class="min-h-[80vh] flex items-center justify-center px-4 py-12">
    <div class="w-full max-w-md saas-card p-6 sm:p-8 space-y-6">
      <!-- Шапка платежного шлюза -->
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
          <div class="text-xl font-extrabold text-indigo-600 dark:text-indigo-400">{{ sessionInfo?.amount || amount }} ₽</div>
        </div>
      </div>

      <!-- Детали заказа -->
      <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/60 dark:border-slate-800 space-y-1.5 text-xs">
        <div class="flex justify-between">
          <span class="text-slate-500 dark:text-slate-400">Назначение:</span>
          <span class="font-semibold text-slate-800 dark:text-slate-200">Подписка PulsePrice PRO (30 дней)</span>
        </div>
        <div class="flex justify-between">
          <span class="text-slate-500 dark:text-slate-400">Номер счета:</span>
          <span class="font-mono text-slate-600 dark:text-slate-300">{{ paymentId }}</span>
        </div>
      </div>

      <!-- Сообщение о результате -->
      <div v-if="resultMsg" class="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 text-sm text-center space-y-3">
        <div class="font-semibold">{{ resultMsg }}</div>
        <router-link to="/app/billing" class="btn-primary inline-flex text-xs py-2 px-4">
          Вернуться в личный кабинет
        </router-link>
      </div>

      <div v-if="errorMsg" class="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-sm text-center">
        {{ errorMsg }}
      </div>

      <!-- Форма банковской карты -->
      <form v-if="!resultMsg" @submit.prevent="submitPayment('succeeded')" class="space-y-4">
        <div>
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Номер карты</label>
          <input
            v-model="cardNumber"
            type="text"
            maxlength="19"
            required
            placeholder="2200 7004 1234 5678"
            class="input-field font-mono tracking-wider"
          />
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Срок действия</label>
            <input
              v-model="cardExpiry"
              type="text"
              maxlength="5"
              required
              placeholder="12/28"
              class="input-field font-mono text-center"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">CVV / CVC</label>
            <input
              v-model="cardCvv"
              type="password"
              maxlength="3"
              required
              placeholder="•••"
              class="input-field font-mono text-center"
            />
          </div>
        </div>

        <div class="pt-2 space-y-2.5">
          <button
            type="submit"
            :disabled="processing"
            class="btn-primary w-full py-3 text-sm"
          >
            {{ processing ? 'Обработка платежа...' : `Оплатить ${sessionInfo?.amount || amount} ₽` }}
          </button>

          <button
            type="button"
            @click="submitPayment('failed')"
            :disabled="processing"
            class="btn-secondary w-full py-2.5 text-xs text-slate-500"
          >
            Отменить и вернуться назад
          </button>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import api from '../api/client'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const paymentId = route.params.paymentId
const amount = route.query.amount || '490'

const sessionInfo = ref(null)
const cardNumber = ref('2200 7004 8891 4412')
const cardExpiry = ref('09/28')
const cardCvv = ref('777')
const processing = ref(false)
const resultMsg = ref('')
const errorMsg = ref('')

onMounted(async () => {
  try {
    const { data } = await api.get(`/payments/session/${paymentId}`)
    sessionInfo.value = data
  } catch (e) {
    errorMsg.value = e.response?.data?.detail || 'Платежная сессия не найдена'
  }
})

async function submitPayment(status) {
  processing.value = true
  errorMsg.value = ''
  try {
    if (!sessionInfo.value) {
      const { data } = await api.get(`/payments/session/${paymentId}`)
      sessionInfo.value = data
    }
    const sig =
      status === 'succeeded'
        ? sessionInfo.value.valid_signature_succeeded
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
      resultMsg.value = 'Оплата прошла успешно! Тариф PRO активирован.'
    } else {
      router.push('/app/billing')
    }
  } catch (e) {
    errorMsg.value = e.response?.data?.detail || 'Ошибка проведения платежа'
  } finally {
    processing.value = false
  }
}
</script>
