<template>
  <div class="max-w-7xl mx-auto px-4 py-8 space-y-8">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- Левая колонка: UC-03 Привязка Telegram через Redis UUID с TTL -->
      <div class="lg:col-span-6 terminal-card p-6 space-y-5">
        <div class="border-b border-ink pb-3 flex items-center justify-between">
          <div>
            <span class="badge-mono bg-ink text-white mr-2">UC-03</span>
            <h2 class="inline font-sans font-bold text-lg">Привязка Telegram-аккаунта (Redis TTL)</h2>
          </div>
          <span
            :class="auth.user?.telegram_linked ? 'bg-signal-greenBg text-signal-green border-signal-green' : 'bg-signal-amberBg text-signal-amber border-signal-amber'"
            class="badge-mono"
          >
            {{ auth.user?.telegram_linked ? `Привязан (ID: ${auth.user?.telegram_chat_id})` : 'Не привязан' }}
          </span>
        </div>

        <p class="font-mono text-xs text-ink-muted leading-relaxed">
          Система генерирует одноразовый временный UUID, сохраняет его в оперативной памяти <strong>Redis</strong> с установленным <code>TTL = 600 сек</code>. При отправке команды боту UUID валидируется, и ваш <code>telegram_chat_id</code> сохраняется в таблицу <code>user_notification_channels</code>.
        </p>

        <div>
          <button @click="generateBindToken" :disabled="generatingToken" class="btn-primary">
            {{ generatingToken ? 'Генерация в Redis...' : '1. Сгенерировать временный UUID в Redis [UC-03]' }}
          </button>
        </div>

        <div v-if="bindInfo" class="p-4 bg-paper-muted border border-ink font-mono text-xs space-y-3">
          <div class="flex items-center justify-between">
            <span>Сгенерированный UUID: <strong class="text-signal-orange text-sm">{{ bindInfo.bind_uuid }}</strong></span>
            <span class="badge-mono bg-white">TTL: {{ bindInfo.ttl_seconds }}s</span>
          </div>
          <div>
            Отправьте в Telegram-бот <a :href="bindInfo.deep_link_url" target="_blank" class="underline font-bold">@{{ bindInfo.bot_username }}</a> команду:
            <div class="mt-1 p-2 bg-ink text-white font-bold select-all">{{ bindInfo.command_to_send }}</div>
          </div>

          <!-- Встроенный симулятор ответа Telegram-бота (для демонстрации на защите без телефона) -->
          <div class="pt-3 border-t border-ink">
            <div class="text-[11px] uppercase font-bold text-ink mb-2">
              🤖 Эмулятор отправки команды из Telegram-бота (для демонстрации UC-03):
            </div>
            <div class="flex gap-2">
              <input
                v-model="simulatedChatId"
                type="text"
                placeholder="Ваш Telegram Chat ID (напр. 492817364)"
                class="input-terminal !py-1.5"
              />
              <button @click="simulateBotCommand" class="btn-dark shrink-0">
                2. Отправить {{ bindInfo.command_to_send }}
              </button>
            </div>
          </div>
        </div>

        <div v-if="tgMsg" :class="tgError ? 'text-signal-red' : 'text-signal-green'" class="font-mono text-xs font-semibold">
          {{ tgMsg }}
        </div>
      </div>

      <!-- Правая колонка: UC-10 Оформление и оплата премиум-подписки PRO -->
      <div class="lg:col-span-6 terminal-card p-6 flex flex-col justify-between space-y-5">
        <div>
          <div class="border-b border-ink pb-3 flex items-center justify-between mb-4">
            <div>
              <span class="badge-mono bg-signal-orange text-white mr-2">UC-10</span>
              <h2 class="inline font-sans font-bold text-lg">Тарифный план PRO (Premium)</h2>
            </div>
            <span class="font-mono font-bold text-lg">490 ₽ / 30 дн.</span>
          </div>

          <div class="space-y-2.5 font-mono text-xs mb-6">
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span>Лимит отслеживания: <strong>до 100 товаров</strong> (вместо 5 на тарифе Free)</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span><strong>[UC-11]</strong> Поиск более выгодных аналогов по комплексному Индексу выгоды (Value Score)</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span><strong>[UC-12]</strong> Генерация ИИ-выжимки по отзывам покупателей (GigaChat / YandexGPT / Mistral / Local NLP)</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span><strong>[UC-13]</strong> Математический прогноз динамики цен на 7 дней вперед (линейная регрессия)</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span><strong>[UC-15]</strong> Экспорт истории цен и аналитики в <strong>CSV, JSON, PDF</strong></span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-signal-green font-bold">✓</span>
              <span><strong>[UC-22]</strong> Приоритетная очередь парсинга <code>high_priority</code> в Celery</span>
            </div>
          </div>
        </div>

        <div class="space-y-3 pt-4 border-t border-ink">
          <div class="flex items-center justify-between font-mono text-xs">
            <span>Ваш текущий тариф: <strong>{{ auth.user?.role?.name }}</strong></span>
            <span>Лимит: <strong>{{ auth.user?.role?.max_tracked_products }} товаров</strong></span>
          </div>

          <button @click="startCheckout" :disabled="creatingPayment" class="btn-primary w-full !py-3">
            {{ creatingPayment ? 'Формирование платежной сессии...' : 'Оформить подписку PRO и перейти в платежный шлюз [UC-10] →' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const generatingToken = ref(false)
const bindInfo = ref(null)
const simulatedChatId = ref('583920174')
const tgMsg = ref('')
const tgError = ref(false)

const creatingPayment = ref(false)

const generateBindToken = async () => {
  tgMsg.value = ''
  generatingToken.value = true
  try {
    const res = await api.post('/auth/telegram/bind-token')
    bindInfo.value = res.data
  } finally {
    generatingToken.value = false
  }
}

const simulateBotCommand = async () => {
  if (!bindInfo.value) return
  tgMsg.value = ''
  tgError.value = false
  try {
    const res = await api.post('/auth/telegram/confirm', {
      bind_uuid: bindInfo.value.bind_uuid,
      telegram_chat_id: simulatedChatId.value,
      telegram_username: 'ruslan_analyst',
    })
    tgMsg.value = res.data.message
    bindInfo.value = null
    await auth.fetchMe()
  } catch (err) {
    tgError.value = true
    tgMsg.value = err.response?.data?.detail || 'Ошибка привязки UUID'
  }
}

const startCheckout = async () => {
  creatingPayment.value = true
  try {
    const res = await api.post('/payments/checkout', {
      plan_code: 'premium',
      duration_days: 30,
    })
    router.push(`/checkout/${res.data.external_payment_id}`)
  } finally {
    creatingPayment.value = false
  }
}
</script>
