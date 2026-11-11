<template>
  <div class="max-w-7xl mx-auto px-4 py-8 space-y-8">
    <!-- Верхняя панель сводки и добавления товара (UC-04) -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- Карточка добавления товара на отслеживание -->
      <div class="lg:col-span-8 terminal-card p-6">
        <div class="flex flex-wrap items-center justify-between gap-2 pb-4 mb-4 border-b border-ink">
          <div>
            <span class="badge-mono bg-signal-orange text-white border-ink mr-2">UC-04</span>
            <h2 class="inline font-sans font-bold text-lg">Добавить товар на отслеживание</h2>
          </div>
          <div class="flex gap-1 font-mono text-xs">
            <button
              type="button"
              @click="inputMode = 'url'"
              :class="inputMode === 'url' ? 'bg-ink text-white' : 'bg-paper-muted text-ink'"
              class="px-3 py-1 border border-ink"
            >
              По прямой ссылке (URL)
            </button>
            <button
              type="button"
              @click="inputMode = 'article'"
              :class="inputMode === 'article' ? 'bg-ink text-white' : 'bg-paper-muted text-ink'"
              class="px-3 py-1 border border-ink"
            >
              По артикулу и МП
            </button>
          </div>
        </div>

        <form @submit.prevent="handleAddProduct" class="space-y-4">
          <div class="grid grid-cols-1 md:grid-cols-12 gap-3">
            <div v-if="inputMode === 'url'" class="md:col-span-8">
              <label class="block font-mono text-[11px] uppercase text-ink-muted mb-1">
                Ссылка на карточку Wildberries или Ozon
              </label>
              <input
                v-model="trackForm.url"
                type="url"
                required
                placeholder="https://www.wildberries.ru/catalog/149283712/detail.aspx"
                class="input-terminal"
              />
            </div>

            <template v-else>
              <div class="md:col-span-3">
                <label class="block font-mono text-[11px] uppercase text-ink-muted mb-1">Маркетплейс</label>
                <select v-model="trackForm.marketplace_code" class="input-terminal">
                  <option value="wb">Wildberries (WB)</option>
                  <option value="ozon">Ozon</option>
                </select>
              </div>
              <div class="md:col-span-5">
                <label class="block font-mono text-[11px] uppercase text-ink-muted mb-1">Артикул товара</label>
                <input
                  v-model="trackForm.article"
                  type="text"
                  required
                  placeholder="Например: 311849205"
                  class="input-terminal"
                />
              </div>
            </template>

            <div class="md:col-span-4">
              <label class="block font-mono text-[11px] uppercase text-ink-muted mb-1">
                Желаемая целевая цена (₽)
              </label>
              <input
                v-model.number="trackForm.target_price"
                type="number"
                min="1"
                placeholder="Авто (-7% от текущей)"
                class="input-terminal"
              />
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-3 pt-1">
            <div class="flex flex-wrap items-center gap-2 font-mono text-[11px] text-ink-muted">
              <span>Быстрые пресеты для теста скрапера:</span>
              <button
                type="button"
                @click="fillPreset('https://www.wildberries.ru/catalog/192837465/detail.aspx', 24900)"
                class="underline hover:text-signal-orange"
              >
                Bose QC Ultra (WB)
              </button>
              <span>•</span>
              <button
                type="button"
                @click="fillPreset('https://www.ozon.ru/product/948573621/', 104990)"
                class="underline hover:text-signal-orange"
              >
                iPhone 16 Pro (Ozon)
              </button>
              <span>•</span>
              <button
                type="button"
                @click="fillPreset('https://www.wildberries.ru/catalog/384920115/detail.aspx', 12900)"
                class="underline hover:text-signal-orange"
              >
                Новый артикул (Первичный парсинг)
              </button>
            </div>

            <button type="submit" :disabled="adding" class="btn-primary">
              {{ adding ? 'Парсинг карточки...' : '+ Поставить на радар' }}
            </button>
          </div>
        </form>

        <div
          v-if="feedbackMsg"
          :class="feedbackError ? 'bg-signal-redBg border-signal-red text-signal-red' : 'bg-signal-greenBg border-signal-green text-signal-green'"
          class="mt-4 p-3 border font-mono text-xs"
        >
          {{ feedbackMsg }}
        </div>
      </div>

      <!-- Сводная карточка тарифа и детектора скидок -->
      <div class="lg:col-span-4 terminal-card p-6 flex flex-col justify-between bg-ink text-paper-card">
        <div>
          <div class="flex items-center justify-between mb-3">
            <span class="font-mono text-xs uppercase text-zinc-400">Статус вашего радара</span>
            <span class="badge-mono bg-signal-orange text-white border-white">
              {{ auth.user?.role?.code?.toUpperCase() }}
            </span>
          </div>
          <div class="font-mono text-3xl font-bold mb-1">
            {{ totalTracked }} <span class="text-base font-normal text-zinc-400">/ {{ maxLimit }} товаров</span>
          </div>
          <p class="font-mono text-xs text-zinc-300 mb-4">
            Контролируется триггером СУБД <code class="text-signal-orange">trg_check_tracking_limit</code>
          </p>

          <div class="grid grid-cols-2 gap-2 pt-3 border-t border-zinc-700 font-mono text-xs">
            <div class="p-2.5 bg-zinc-900 border border-zinc-700">
              <div class="text-zinc-400 text-[10px] uppercase">Целей достигнуто</div>
              <div class="text-lg font-bold text-emerald-400">{{ targetReachedCount }}</div>
            </div>
            <div class="p-2.5 bg-zinc-900 border border-zinc-700">
              <div class="text-zinc-400 text-[10px] uppercase">Фейковых скидок (UC-14)</div>
              <div class="text-lg font-bold text-amber-400">{{ fakeDiscountsCount }}</div>
            </div>
          </div>
        </div>

        <div class="mt-4 pt-3 border-t border-zinc-700 flex items-center justify-between">
          <span class="font-mono text-[11px] text-zinc-300">
            Telegram: <strong :class="auth.user?.telegram_linked ? 'text-emerald-400' : 'text-amber-400'">
              {{ auth.user?.telegram_linked ? 'Привязан' : 'Не привязан' }}
            </strong>
          </span>
          <router-link to="/app/settings" class="font-mono text-xs text-signal-orange underline">
            Настроить / PRO →
          </router-link>
        </div>
      </div>
    </div>

    <!-- Панель фильтрации и поиска (UC-05, UC-14) -->
    <div class="terminal-card p-4 flex flex-wrap items-center justify-between gap-4">
      <div class="flex flex-wrap items-center gap-3 flex-1">
        <span class="badge-mono bg-ink text-white">UC-05</span>
        <input
          v-model="searchQuery"
          @input="fetchTrackedProducts"
          type="text"
          placeholder="Фильтр по названию, бренду или артикулу..."
          class="input-terminal max-w-sm !py-1.5"
        />
        <label class="inline-flex items-center gap-2 font-mono text-xs cursor-pointer select-none">
          <input
            v-model="onlyFakeDiscounts"
            @change="fetchTrackedProducts"
            type="checkbox"
            class="w-4 h-4 accent-signal-orange"
          />
          <span>Только с искусственной («фейковой») скидкой [UC-14]</span>
        </label>
      </div>

      <button @click="fetchTrackedProducts" class="btn-secondary !py-1.5">
        Обновить котировки
      </button>
    </div>

    <!-- Сетка отслеживаемых товаров -->
    <div v-if="loading" class="p-12 text-center font-mono text-sm">
      Загрузка котировок из представления <code class="font-bold">v_user_tracked_catalog_detailed</code>...
    </div>

    <div v-else-if="trackedItems.length === 0" class="terminal-card p-12 text-center space-y-3">
      <div class="font-sans font-bold text-lg">Список отслеживания пуст</div>
      <p class="font-mono text-xs text-ink-muted">
        Добавьте товар по ссылке выше или выберите позицию из глобального каталога ниже.
      </p>
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <div
        v-for="item in trackedItems"
        :key="item.tracking_id"
        class="terminal-card flex flex-col justify-between overflow-hidden group"
      >
        <div>
          <!-- Верхняя шапка карточки -->
          <div class="px-4 py-2.5 bg-paper-muted border-b border-ink flex items-center justify-between font-mono text-xs">
            <div class="flex items-center gap-2">
              <span class="px-1.5 py-0.5 bg-ink text-white font-bold uppercase text-[10px]">
                {{ item.marketplace_code }}
              </span>
              <span class="text-ink-muted">#{{ item.article }}</span>
            </div>
            <div class="flex items-center gap-1.5">
              <!-- Индикатор фейковой скидки (UC-14) -->
              <span
                v-if="item.is_fake_discount"
                title="Зачеркнутая цена продавца завышена относительно 60-дневной медианы"
                class="badge-mono bg-signal-amberBg text-signal-amber border-signal-amber"
              >
                ⚠ Фейк-скидка
              </span>
              <span
                v-else
                class="badge-mono bg-signal-greenBg text-signal-green border-signal-green"
              >
                ✓ Честная цена
              </span>
            </div>
          </div>

          <!-- Изображение и заголовок -->
          <div class="p-4 flex gap-4">
            <img
              :src="item.image_url || 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=300&q=80'"
              :alt="item.title"
              class="w-20 h-20 object-cover border border-ink bg-white shrink-0"
            />
            <div class="min-w-0 flex-1">
              <div class="font-mono text-[11px] uppercase text-ink-muted">{{ item.brand }} • ★ {{ item.rating }} ({{ item.reviews_count }})</div>
              <router-link
                :to="`/app/product/${item.product_id}`"
                class="font-sans font-bold text-sm line-clamp-2 hover:text-signal-orange transition"
              >
                {{ item.title }}
              </router-link>
              <div v-if="item.is_fake_discount" class="mt-1 font-mono text-[11px] text-signal-amber">
                Реальная скидка к медиане: <strong>{{ item.real_discount_pct > 0 ? `-${item.real_discount_pct}%` : `+${Math.abs(item.real_discount_pct)}% дороже` }}</strong>
              </div>
            </div>
          </div>

          <!-- Котировки цен -->
          <div class="px-4 py-3 bg-white border-t border-b border-ink grid grid-cols-2 gap-2 font-mono">
            <div>
              <div class="text-[10px] uppercase text-ink-muted">Актуальная цена</div>
              <div class="text-lg font-bold text-ink">
                {{ formatRub(item.current_price) }}
                <span v-if="item.original_price" class="text-xs text-ink-faint line-through font-normal ml-1">
                  {{ formatRub(item.original_price) }}
                </span>
              </div>
            </div>
            <div class="text-right">
              <div class="text-[10px] uppercase text-ink-muted">Ваш целевой порог</div>
              <div
                :class="item.is_target_reached ? 'text-signal-green' : 'text-signal-orange'"
                class="text-lg font-bold"
              >
                {{ formatRub(item.target_price) }}
              </div>
            </div>
          </div>
        </div>

        <!-- Быстрое редактирование порога (UC-06) и переход к аналитике/удалению (UC-07) -->
        <div class="p-4 bg-paper-card space-y-3">
          <div class="flex items-center gap-2">
            <input
              v-model.number="editThresholds[item.product_id]"
              type="number"
              class="input-terminal !py-1 !text-xs"
              :placeholder="String(item.target_price)"
            />
            <button
              @click="saveTargetPrice(item)"
              class="btn-secondary !py-1 !px-2.5 shrink-0"
              title="UC-06: Сохранить новый порог цены"
            >
              UC-06 Изм.
            </button>
            <button
              @click="deleteTracked(item.product_id)"
              class="btn-secondary !py-1 !px-2.5 !text-signal-red !border-signal-red shrink-0"
              title="UC-07: Удалить из списка отслеживания"
            >
              ✕
            </button>
          </div>

          <router-link
            :to="`/app/product/${item.product_id}`"
            class="btn-dark w-full !py-2"
          >
            Аналитика, ИИ-отзывы, Аналоги и Прогноз →
          </router-link>
        </div>
      </div>
    </div>

    <!-- Секция отправленных алертов пользователя (UC-18, UC-19) -->
    <div v-if="alertsLog.length > 0" class="terminal-card p-6">
      <div class="flex items-center justify-between mb-4 pb-2 border-b border-ink">
        <div>
          <span class="badge-mono bg-signal-green text-white mr-2">UC-18 & UC-19</span>
          <h3 class="inline font-sans font-bold text-base">Журнал сработавших ценовых и складских алертов</h3>
        </div>
        <span class="font-mono text-xs text-ink-muted">Защита от повторного спама активна</span>
      </div>
      <div class="space-y-2 max-h-60 overflow-y-auto font-mono text-xs">
        <div
          v-for="al in alertsLog"
          :key="al.id"
          class="p-3 bg-white border border-ink flex flex-wrap items-center justify-between gap-2"
        >
          <div>
            <span class="font-bold text-signal-green mr-2">[{{ al.alert_type.toUpperCase() }}]</span>
            <span>{{ al.product_title }} (#{{ al.article }})</span>
            <span class="text-ink-muted ml-2">Новая цена: <strong>{{ formatRub(al.new_price) }}</strong> (Порог: {{ formatRub(al.target_price) }})</span>
          </div>
          <div class="text-ink-muted text-[11px]">
            Канал: {{ al.channel_type }} • {{ new Date(al.sent_at).toLocaleString('ru-RU') }}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const inputMode = ref('url')
const trackForm = reactive({
  url: '',
  marketplace_code: 'wb',
  article: '',
  target_price: null,
})

const adding = ref(false)
const feedbackMsg = ref('')
const feedbackError = ref(false)

const loading = ref(true)
const trackedItems = ref([])
const totalTracked = ref(0)
const maxLimit = ref(5)
const searchQuery = ref('')
const onlyFakeDiscounts = ref(false)
const editThresholds = reactive({})
const alertsLog = ref([])

const targetReachedCount = computed(() => trackedItems.value.filter((i) => i.is_target_reached).length)
const fakeDiscountsCount = computed(() => trackedItems.value.filter((i) => i.is_fake_discount).length)

const fetchTrackedProducts = async () => {
  loading.value = true
  try {
    const res = await api.get('/products/tracked', {
      params: {
        search: searchQuery.value || undefined,
        only_fake_discounts: onlyFakeDiscounts.value,
      },
    })
    trackedItems.value = res.data.items
    totalTracked.value = res.data.total
    maxLimit.value = res.data.max_limit
    res.data.items.forEach((item) => {
      editThresholds[item.product_id] = item.target_price
    })
  } finally {
    loading.value = false
  }
}

const fetchAlerts = async () => {
  try {
    const res = await api.get('/products/alerts/my')
    alertsLog.value = res.data
  } catch {
    // ignore
  }
}

const fillPreset = (url, price) => {
  inputMode.value = 'url'
  trackForm.url = url
  trackForm.target_price = price
}

const handleAddProduct = async () => {
  feedbackMsg.value = ''
  feedbackError.value = false
  adding.value = true
  try {
    const payload =
      inputMode.value === 'url'
        ? { url: trackForm.url, target_price: trackForm.target_price || undefined }
        : {
            marketplace_code: trackForm.marketplace_code,
            article: trackForm.article,
            target_price: trackForm.target_price || undefined,
          }
    const res = await api.post('/products/track', payload)
    feedbackMsg.value = `Товар «${res.data.title}» (#${res.data.article}) успешно поставлен на отслеживание!`
    trackForm.url = ''
    trackForm.article = ''
    trackForm.target_price = null
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Ошибка при добавлении товара'
  } finally {
    adding.value = false
  }
}

const saveTargetPrice = async (item) => {
  const newTarget = editThresholds[item.product_id]
  if (!newTarget || newTarget <= 0) return
  try {
    await api.patch(`/products/tracked/${item.product_id}`, {
      target_price: newTarget,
    })
    feedbackError.value = false
    feedbackMsg.value = `[UC-06] Целевой порог для #${item.article} обновлен на ${formatRub(newTarget)}`
    await fetchTrackedProducts()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Не удалось обновить порог'
  }
}

const deleteTracked = async (productId) => {
  try {
    await api.delete(`/products/tracked/${productId}`)
    feedbackError.value = false
    feedbackMsg.value = `[UC-07] Товар удален из отслеживания (триггер trg_handle_tracking_lifecycle актуализировал статус активности)`
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Ошибка удаления'
  }
}

const formatRub = (v) =>
  new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(v || 0)

onMounted(() => {
  fetchTrackedProducts()
  fetchAlerts()
})
</script>
