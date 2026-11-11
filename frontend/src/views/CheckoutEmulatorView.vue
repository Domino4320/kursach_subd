<template>
  <div class="min-h-[calc(100vh-6rem)] flex items-center justify-center px-4 py-10">
    <div class="w-full max-w-xl terminal-card overflow-hidden">
      <div class="bg-ink text-paper-card p-6 border-b border-ink flex items-center justify-between">
        <div>
          <span class="badge-mono bg-signal-orange text-white border-white mr-2">UC-10 // PAYMENT GATEWAY</span>
          <h1 class="font-sans font-bold text-lg mt-1">Тестовый платежный шлюз PulsePay</h1>
        </div>
        <div class="text-right font-mono">
          <div class="text-xs text-zinc-400">Сумма к оплате</div>
          <div class="text-2xl font-bold text-signal-orange">{{ session?.amount || 490 }} ₽</div>
        </div>
      </div>

      <div v-if="loading" class="p-8 text-center font-mono text-xs">
        Загрузка платежной сессии...
      </div>

      <div v-else-if="session" class="p-6 space-y-5 font-mono text-xs">
        <div class="p-3 bg-paper-muted border border-ink space-y-1">
          <div>ID транзакции: <strong>{{ session.external_payment_id }}</strong></div>
          <div>Тариф: <strong>PRO (Premium) на {{ session.duration_days }} дней</strong></div>
          <div>Статус сессии: <strong class="uppercase">{{ session.status }}</strong></div>
        </div>

        <!-- Тестовая банковская карта -->
        <div class="p-4 bg-white border border-ink space-y-3">
          <div class="uppercase font-bold text-ink">Данные тестовой карты:</div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div class="sm:col-span-2">
              <label class="block text-[10px] text-ink-muted mb-1">Номер карты</label>
              <input v-model="cardNumber" type="text" class="input-terminal !py-1.5" />
            </div>
            <div>
              <label class="block text-[10px] text-ink-muted mb-1">CVV / Срок</label>
              <input value="12/29 • 777" disabled class="input-terminal !py-1.5 bg-paper-muted" />
            </div>
          </div>
        </div>

        <div
          v-if="resultMsg"
          :class="resultError ? 'bg-signal-redBg border-signal-red text-signal-red' : 'bg-signal-greenBg border-signal-green text-signal-green'"
          class="p-3 border"
        >
          {{ resultMsg }}
        </div>

        <!-- Три сценария UC-10: Основной поток + 2 исключения -->
        <div class="space-y-2.5 pt-2">
          <div class="text-[11px] uppercase text-ink-muted font-bold">
            Выберите сценарий отправки Webhook на сервер (для защиты UC-10):
          </div>

          <button
            @click="sendWebhook('succeeded', true)"
            :disabled="processing"
            class="btn-primary w-full !py-2.5"
          >
            ✓ 1. Оплатить успешно (Валидный HMAC Webhook → триггер trg_upgrade_role_on_payment)
          </button>

          <button
            @click="sendWebhook('failed', true)"
            :disabled="processing"
            class="btn-secondary w-full !py-2"
          >
            ✕ 2. Симулировать «Недостаточно средств / Отмена» (Исключение 1: роль остается Free)
          </button>

          <button
            @click="sendWebhook('succeeded', false)"
            :disabled="processing"
            class="btn-secondary w-full !py-2 !text-signal-red !border-signal-red"
          >
            ⚠ 3. Симулировать атаку: поддельный Webhook с неверной подписью (Исключение 2: HTTP 403)
          </button>
        </div>

        <div class="pt-3 border-t border-ink flex justify-between">
          <router-link to="/app/settings" class="underline text-ink-muted hover:text-ink">
            ← Вернуться в настройки
          </router-link>
          <router-link to="/app/dashboard" class="underline font-bold text-signal-orange">
            Перейти в радар цен →
          </router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const auth = useAuthStore()

const loading = ref(true)
const session = ref(null)
const cardNumber = ref('4276 3800 1928 9012')
const processing = ref(false)
const resultMsg = ref('')
const resultError = ref(false)

const loadSession = async () => {
  loading.value = true
  try {
    const res = await api.get(`/payments/session/${route.params.paymentId}`)
    session.value = res.data
  } finally {
    loading.value = false
  }
}

const sendWebhook = async (eventStatus, useValidSignature) => {
  if (!session.value) return
  processing.value = true
  resultMsg.value = ''
  resultError.value = false

  const signature = useValidSignature
    ? eventStatus === 'succeeded'
      ? session.value.valid_signature_succeeded
      : session.value.valid_signature_failed
    : 'forged_invalid_hmac_signature_00000000000'

  try {
    const res = await api.post(
      '/payments/webhook',
      {
        external_payment_id: session.value.external_payment_id,
        event_status: eventStatus,
        card_pan_masked: cardNumber.value,
      },
      {
        headers: {
          'X-Webhook-Signature': signature,
        },
      }
    )
    resultError.value = eventStatus !== 'succeeded'
    resultMsg.value = res.data.message
    await loadSession()
    await auth.fetchMe()
  } catch (err) {
    resultError.value = true
    resultMsg.value = `[HTTP ${err.response?.status}] ${err.response?.data?.detail || 'Ошибка обработки Webhook'}`
  } finally {
    processing.value = false
  }
}

onMounted(() => {
  loadSession()
})
</script>
