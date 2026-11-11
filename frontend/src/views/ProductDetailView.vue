<template>
  <div class="max-w-7xl mx-auto px-4 py-8 space-y-8">
    <div class="flex items-center justify-between">
      <router-link to="/app/dashboard" class="btn-secondary">
        ← Назад к радару товаров
      </router-link>
      <div class="flex items-center gap-2 font-mono text-xs">
        <span>Период анализа:</span>
        <button
          v-for="d in [14, 30, 60]"
          :key="d"
          @click="changePeriod(d)"
          :class="periodDays === d ? 'bg-ink text-white' : 'bg-paper-card text-ink'"
          class="px-3 py-1 border border-ink font-semibold"
        >
          {{ d }} дн.
        </button>
      </div>
    </div>

    <div v-if="loading" class="terminal-card p-12 text-center font-mono text-sm">
      Загрузка аналитического досье товара...
    </div>

    <template v-else-if="product">
      <!-- Главная карточка товара и индикатор фейковой скидки (UC-14) -->
      <div class="terminal-card p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div class="lg:col-span-3 flex items-center justify-center">
          <img
            :src="product.image_url || 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=500&q=80'"
            :alt="product.title"
            class="w-full max-w-[240px] aspect-square object-cover border border-ink bg-white"
          />
        </div>

        <div class="lg:col-span-9 flex flex-col justify-between space-y-4">
          <div>
            <div class="flex flex-wrap items-center gap-2 mb-2 font-mono text-xs">
              <span class="px-2 py-0.5 bg-ink text-white font-bold uppercase">
                {{ product.marketplace_name }} ({{ product.marketplace_code }})
              </span>
              <span class="px-2 py-0.5 bg-paper-muted border border-ink">
                Артикул: #{{ product.article }}
              </span>
              <span v-if="product.category_name" class="px-2 py-0.5 bg-paper-muted border border-ink">
                {{ product.category_name }}
              </span>
              <span class="px-2 py-0.5 bg-paper-muted border border-ink">
                ★ {{ product.rating }} ({{ product.reviews_count }} отзывов)
              </span>
            </div>

            <h1 class="font-sans text-2xl font-bold tracking-tight mb-3">{{ product.title }}</h1>

            <!-- Баннер детекции фейковых скидок (UC-14) -->
            <div
              v-if="analytics?.is_fake_discount"
              class="p-3.5 bg-signal-amberBg border-2 border-signal-amber text-ink font-mono text-xs flex flex-wrap items-center justify-between gap-2"
            >
              <div>
                <strong class="text-signal-amber uppercase">[UC-14 // ТРИГГЕР trg_sync_product_on_price_insert] ВНИМАНИЕ: ИСКУССТВЕННАЯ СКИДКА!</strong>
                <div class="mt-0.5">
                  Продавец указал зачеркнутую цену <strong>{{ formatRub(product.original_price) }}</strong>, но 60-дневная историческая медиана составляет <strong>{{ formatRub(analytics.median_price) }}</strong>.
                  Реальное отклонение от медианы: <strong>{{ analytics.real_discount_pct > 0 ? `-${analytics.real_discount_pct}%` : `+${Math.abs(analytics.real_discount_pct)}% (дороже обычного)` }}</strong>.
                </div>
              </div>
            </div>
            <div
              v-else
              class="p-3 bg-signal-greenBg border border-signal-green text-signal-green font-mono text-xs"
            >
              <strong>[UC-14 // ЧЕСТНАЯ ЦЕНА]</strong> Зачеркнутая цена не завышена относительно исторической медианы ({{ formatRub(analytics?.median_price) }}). Реальная выгода к медиане: <strong>{{ analytics?.real_discount_pct }}%</strong>.
            </div>
          </div>

          <!-- Экспорт истории цен и аналитики (UC-15) -->
          <div class="pt-4 border-t border-ink flex flex-wrap items-center justify-between gap-4">
            <div class="font-mono">
              <div class="text-[10px] uppercase text-ink-muted">Актуальная котировка</div>
              <div class="text-3xl font-bold">
                {{ formatRub(product.current_price) }}
                <span v-if="product.original_price" class="text-sm text-ink-faint line-through font-normal ml-2">
                  {{ formatRub(product.original_price) }}
                </span>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <span class="font-mono text-xs text-ink-muted mr-1">[UC-15 Экспорт]:</span>
              <button @click="downloadExport('csv')" class="btn-secondary !py-1.5 !px-3">
                ⬇ CSV
              </button>
              <button @click="downloadExport('json')" class="btn-secondary !py-1.5 !px-3">
                ⬇ JSON
              </button>
              <button @click="downloadExport('pdf')" class="btn-secondary !py-1.5 !px-3">
                ⬇ PDF
              </button>
              <a :href="product.url" target="_blank" rel="noopener" class="btn-primary !py-1.5">
                Открыть на {{ product.marketplace_name }} ↗
              </a>
            </div>
          </div>
          <div v-if="exportError" class="font-mono text-xs text-signal-red">
            {{ exportError }}
          </div>
        </div>
      </div>

      <!-- UC-08: Базовая аналитика (Min, Max, Avg, Median) из хранимой функции fn_get_product_price_analytics -->
      <div v-if="analytics" class="space-y-2">
        <div class="flex items-center justify-between font-mono text-xs">
          <span>
            <strong>[UC-08] Статистическая выжимка</strong> (SQL-функция <code>fn_get_product_price_analytics</code>)
          </span>
          <span class="badge-mono bg-paper-card">
            Источник: {{ analytics.from_redis_cache ? '⚡ REDIS CACHE (RAM)' : '🐘 POSTGRESQL ENGINE' }}
          </span>
        </div>

        <div class="grid grid-cols-2 md:grid-cols-5 gap-4 font-mono">
          <div class="terminal-card p-4">
            <div class="text-[11px] text-ink-muted uppercase">Минимум ({{ periodDays }}д)</div>
            <div class="text-xl font-bold text-signal-green mt-1">{{ formatRub(analytics.min_price) }}</div>
          </div>
          <div class="terminal-card p-4">
            <div class="text-[11px] text-ink-muted uppercase">Максимум ({{ periodDays }}д)</div>
            <div class="text-xl font-bold text-signal-red mt-1">{{ formatRub(analytics.max_price) }}</div>
          </div>
          <div class="terminal-card p-4">
            <div class="text-[11px] text-ink-muted uppercase">Средняя цена</div>
            <div class="text-xl font-bold mt-1">{{ formatRub(analytics.avg_price) }}</div>
          </div>
          <div class="terminal-card p-4">
            <div class="text-[11px] text-ink-muted uppercase">Медиана (PERCENTILE_CONT)</div>
            <div class="text-xl font-bold text-signal-orange mt-1">{{ formatRub(analytics.median_price) }}</div>
          </div>
          <div class="terminal-card p-4 col-span-2 md:col-span-1">
            <div class="text-[11px] text-ink-muted uppercase">Волатильность (σ)</div>
            <div class="text-xl font-bold mt-1">±{{ formatRub(analytics.std_deviation) }}</div>
          </div>
        </div>
      </div>

      <!-- UC-09 & UC-13: График истории цен и математический прогноз на 7 дней -->
      <div class="terminal-card p-6 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-4 border-b border-ink pb-4">
          <div>
            <span class="badge-mono bg-ink text-white mr-2">UC-09 & UC-13</span>
            <h2 class="inline font-sans font-bold text-lg">
              Временной ряд истории цен и линейный регрессионный прогноз (7 дней)
            </h2>
          </div>

          <div class="flex items-center gap-3">
            <span v-if="forecast" class="badge-mono bg-signal-orange text-white">
              Вердикт: {{ forecast.recommendation_label }} ({{ forecast.trend_slope_per_day_rub > 0 ? '+' : '' }}{{ forecast.trend_slope_per_day_rub }} ₽/день)
            </span>
            <button
              @click="loadForecast"
              :disabled="loadingForecast"
              class="btn-primary !py-1.5"
            >
              {{ loadingForecast ? 'Расчет модели...' : 'Построить прогноз на 7 дней [UC-13]' }}
            </button>
          </div>
        </div>

        <div v-if="forecastError" class="p-3 bg-signal-amberBg border border-signal-amber font-mono text-xs text-ink">
          {{ forecastError }}
          <router-link v-if="!auth.isPremium" to="/app/settings" class="underline font-bold ml-2">
            Активировать тариф PRO →
          </router-link>
        </div>

        <PriceChart
          :history-points="historyPoints"
          :forecast-points="forecast?.forecast_points || []"
          :median-price="analytics?.median_price"
          :target-price="product.target_price ? Number(product.target_price) : null"
        />
      </div>

      <!-- Две колонки: ИИ-выжимка по отзывам (UC-12) и Поиск выгодных аналогов (UC-11) -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <!-- UC-12: ИИ-выжимка по отзывам -->
        <div class="lg:col-span-6 terminal-card p-6 flex flex-col justify-between space-y-4">
          <div>
            <div class="flex items-center justify-between border-b border-ink pb-3 mb-4">
              <div>
                <span class="badge-mono bg-signal-orange text-white mr-2">UC-12 // PRO</span>
                <h3 class="inline font-sans font-bold text-base">ИИ-выжимка по отзывам покупателей</h3>
              </div>
              <button
                @click="generateAiSummary(!!aiSummary)"
                :disabled="loadingAi"
                class="btn-dark !py-1 !px-3"
              >
                {{ loadingAi ? 'Анализ отзывов...' : (aiSummary ? 'Обновить выжимку' : 'Сгенерировать ИИ-отчет') }}
              </button>
            </div>

            <div v-if="aiError" class="p-3 bg-signal-redBg border border-signal-red font-mono text-xs text-signal-red">
              {{ aiError }}
            </div>

            <div v-if="!aiSummary && !loadingAi" class="p-8 text-center font-mono text-xs text-ink-muted border border-dashed border-ink">
              Нажмите «Сгенерировать ИИ-отчет» для сбора отзывов и выделения главных плюсов, минусов и вердикта нейросетью (без VPN в РФ/РБ + долговечный кэш в таблице <code>product_reviews_summary</code>).
            </div>

            <div v-if="aiSummary" class="space-y-4 font-mono text-xs">
              <div class="flex flex-wrap items-center justify-between gap-2 bg-paper-muted p-2.5 border border-ink">
                <span>Провайдер: <strong>{{ aiSummary.llm_model }}</strong></span>
                <span>Проанализировано: <strong>{{ aiSummary.reviews_analyzed_count }} отз.</strong></span>
                <span class="badge-mono bg-signal-green text-white">
                  Sentiment: {{ aiSummary.sentiment_score }}/100
                </span>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div class="p-3 bg-signal-greenBg border border-signal-green">
                  <div class="font-bold text-signal-green uppercase mb-2">+ Главные плюсы:</div>
                  <ul class="space-y-1.5 list-disc list-inside text-ink">
                    <li v-for="(pro, i) in aiSummary.pros_list" :key="'pro-' + i">{{ pro }}</li>
                  </ul>
                </div>

                <div class="p-3 bg-signal-redBg border border-signal-red">
                  <div class="font-bold text-signal-red uppercase mb-2">− Выявленные минусы:</div>
                  <ul class="space-y-1.5 list-disc list-inside text-ink">
                    <li v-for="(con, i) in aiSummary.cons_list" :key="'con-' + i">{{ con }}</li>
                  </ul>
                </div>
              </div>

              <div class="p-3.5 bg-ink text-paper-card border border-ink">
                <div class="text-[10px] uppercase text-signal-orange font-bold mb-1">Итоговый вердикт нейросети:</div>
                <p class="leading-relaxed">{{ aiSummary.verdict }}</p>
              </div>
            </div>
          </div>
        </div>

        <!-- UC-11: Поиск и рекомендация более выгодных аналогов -->
        <div class="lg:col-span-6 terminal-card p-6 flex flex-col justify-between space-y-4">
          <div>
            <div class="flex items-center justify-between border-b border-ink pb-3 mb-4">
              <div>
                <span class="badge-mono bg-ink text-white mr-2">UC-11 // PRO</span>
                <h3 class="inline font-sans font-bold text-base">Более выгодные аналоги (Value Score)</h3>
              </div>
              <button
                @click="loadAlternatives"
                :disabled="loadingAlt"
                class="btn-secondary !py-1 !px-3"
              >
                {{ loadingAlt ? 'Поиск...' : 'Найти аналоги [UC-11]' }}
              </button>
            </div>

            <div v-if="altError" class="p-3 bg-signal-amberBg border border-signal-amber font-mono text-xs">
              {{ altError }}
            </div>

            <div v-if="!alternativesLoaded && !loadingAlt" class="p-8 text-center font-mono text-xs text-ink-muted border border-dashed border-ink">
              Нажмите «Найти аналоги» для запуска хранимой функции <code>fn_find_better_alternatives</code>, ранжирующей товары категории по комплексному Индексу выгоды (цена + рейтинг + отзывы).
            </div>

            <div v-else-if="alternatives.length === 0 && alternativesLoaded" class="p-6 text-center font-mono text-xs text-ink-muted">
              {{ altMessage || 'Аналогов с лучшим соотношением цена/качество не найдено' }}
            </div>

            <div v-else class="space-y-3">
              <div
                v-for="cand in alternatives"
                :key="cand.candidate_id"
                class="p-3 bg-white border border-ink flex items-center justify-between gap-3 font-mono text-xs"
              >
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2 mb-0.5">
                    <span class="px-1.5 py-0.2 bg-ink text-white text-[10px] uppercase">{{ cand.marketplace_code }}</span>
                    <span class="text-ink-muted">#{{ cand.article }} • ★ {{ cand.rating }} ({{ cand.reviews_count }})</span>
                    <span class="badge-mono bg-signal-greenBg text-signal-green border-signal-green">
                      Score: {{ cand.candidate_value_score }} (vs {{ cand.source_value_score }})
                    </span>
                  </div>
                  <router-link
                    :to="`/app/product/${cand.candidate_id}`"
                    class="font-sans font-bold text-sm hover:text-signal-orange block truncate"
                  >
                    {{ cand.title }}
                  </router-link>
                </div>

                <div class="text-right shrink-0">
                  <div class="font-bold text-base">{{ formatRub(cand.current_price) }}</div>
                  <div v-if="cand.price_saving_rub > 0" class="text-[11px] text-signal-green font-semibold">
                    Выгода: −{{ formatRub(cand.price_saving_rub) }} (−{{ cand.price_saving_pct }}%)
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api/client'
import PriceChart from '../components/PriceChart.vue'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const auth = useAuthStore()

const periodDays = ref(30)
const loading = ref(true)
const product = ref(null)
const analytics = ref(null)
const historyPoints = ref([])

const loadingForecast = ref(false)
const forecast = ref(null)
const forecastError = ref('')

const loadingAi = ref(false)
const aiSummary = ref(null)
const aiError = ref('')

const loadingAlt = ref(false)
const alternatives = ref([])
const alternativesLoaded = ref(false)
const altMessage = ref('')
const altError = ref('')

const exportError = ref('')

const loadCoreData = async () => {
  const pid = route.params.id
  loading.value = true
  forecast.value = null
  aiSummary.value = null
  alternativesLoaded.value = false
  try {
    const [detailRes, basicRes, histRes] = await Promise.all([
      api.get(`/products/${pid}/detail`),
      api.get(`/analytics/${pid}/basic`, { params: { days: periodDays.value } }),
      api.get(`/analytics/${pid}/history`, { params: { days: periodDays.value } }),
    ])
    product.value = detailRes.data
    analytics.value = basicRes.data
    historyPoints.value = histRes.data.points

    if (auth.isPremium) {
      loadForecast()
      loadAlternatives()
    }
  } finally {
    loading.value = false
  }
}

const changePeriod = async (days) => {
  periodDays.value = days
  const pid = route.params.id
  const [basicRes, histRes] = await Promise.all([
    api.get(`/analytics/${pid}/basic`, { params: { days } }),
    api.get(`/analytics/${pid}/history`, { params: { days } }),
  ])
  analytics.value = basicRes.data
  historyPoints.value = histRes.data.points
}

const loadForecast = async () => {
  forecastError.value = ''
  loadingForecast.value = true
  try {
    const res = await api.get(`/analytics/${route.params.id}/forecast`, {
      params: { history_days: 60, forecast_days: 7 },
    })
    forecast.value = res.data
  } catch (err) {
    forecastError.value = err.response?.data?.detail || 'Не удалось построить прогноз'
  } finally {
    loadingForecast.value = false
  }
}

const generateAiSummary = async (forceRefresh = false) => {
  aiError.value = ''
  loadingAi.value = true
  try {
    const res = await api.post(`/analytics/${route.params.id}/ai-reviews`, null, {
      params: { force_refresh: forceRefresh },
    })
    aiSummary.value = res.data
  } catch (err) {
    aiError.value = err.response?.data?.detail || 'Ошибка генерации ИИ-выжимки'
  } finally {
    loadingAi.value = false
  }
}

const loadAlternatives = async () => {
  altError.value = ''
  loadingAlt.value = true
  try {
    const res = await api.get(`/analytics/${route.params.id}/alternatives`)
    alternatives.value = res.data.alternatives
    altMessage.value = res.data.message
    alternativesLoaded.value = true
  } catch (err) {
    altError.value = err.response?.data?.detail || 'Ошибка поиска аналогов'
  } finally {
    loadingAlt.value = false
  }
}

const downloadExport = async (fmt) => {
  exportError.value = ''
  try {
    const res = await api.get(`/analytics/${route.params.id}/export`, {
      params: { days: periodDays.value, fmt },
      responseType: 'blob',
    })
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `pulseprice_${product.value.article}_${periodDays.value}d.${fmt}`)
    document.body.appendChild(link)
    link.click()
    link.remove()
  } catch (err) {
    exportError.value = 'Экспорт аналитики доступен только пользователям с тарифом PRO (UC-15).'
  }
}

const formatRub = (v) =>
  new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(v || 0)

watch(() => route.params.id, () => {
  if (route.params.id) loadCoreData()
})

onMounted(() => {
  loadCoreData()
})
</script>
