<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold text-slate-900 dark:text-white">История уведомлений о ценах</h1>
        <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Все сработавшие оповещения о достижении желаемой цены или появлении товаров в наличии
        </p>
      </div>
      <router-link to="/app/settings" class="btn-secondary !text-xs">
        Настроить Telegram
      </router-link>
    </div>

    <div v-if="loading" class="saas-card p-12 text-center text-sm text-slate-500">
      Загрузка истории уведомлений...
    </div>

    <div v-else-if="alerts.length === 0" class="saas-card p-12 text-center space-y-2">
      <div class="text-base font-semibold text-slate-900 dark:text-white">Уведомлений пока нет</div>
      <p class="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
        Когда цена отслеживаемого товара опустится до указанного вами порога или товар снова появится в наличии, оповещение отобразится здесь и придет вам в Telegram.
      </p>
    </div>

    <div v-else class="space-y-3">
      <div
        v-for="al in alerts"
        :key="al.id"
        class="saas-card p-5 flex flex-wrap items-center justify-between gap-4"
      >
        <div class="space-y-1">
          <div class="flex items-center gap-2">
            <span
              :class="al.alert_type === 'restock' ? 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300' : 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'"
              class="px-2.5 py-0.5 rounded-full text-xs font-semibold"
            >
              {{ al.alert_type === 'restock' ? 'Появился в наличии' : 'Достигнута желаемая цена' }}
            </span>
            <span class="text-xs text-slate-400 font-mono">Арт. #{{ al.article }}</span>
          </div>

          <router-link
            :to="`/app/product/${al.product_id}`"
            class="font-semibold text-sm text-slate-900 dark:text-white hover:text-indigo-600 block"
          >
            {{ al.product_title }}
          </router-link>

          <div class="text-xs text-slate-500 dark:text-slate-400">
            Новая цена: <strong class="text-slate-900 dark:text-white">{{ formatRub(al.new_price) }}</strong>
            <span v-if="al.target_price" class="ml-2">(Ваш порог: {{ formatRub(al.target_price) }})</span>
          </div>
        </div>

        <div class="text-right text-xs text-slate-400">
          <div>Канал: <strong class="text-slate-700 dark:text-slate-200">{{ formatChannelLabel(al.channel_type) }}</strong></div>
          <div class="mt-0.5">{{ new Date(al.sent_at).toLocaleString('ru-RU') }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useCurrency } from '../composables/useCurrency'
const { formatPrice: formatRub } = useCurrency()
import { onMounted, ref } from 'vue'
import api from '../api/client'

const loading = ref(true)
const alerts = ref([])

const formatChannelLabel = (ch) => {
  const map = {
    in_app: 'В приложении',
    telegram: 'Telegram',
    webhook: 'Webhook',
    email: 'Email',
  }
  return map[ch] || ch || 'В приложении'
}

const fetchAlerts = async () => {
  loading.value = true
  try {
    const res = await api.get('/products/alerts/my')
    alerts.value = res.data
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  fetchAlerts()
})
</script>
