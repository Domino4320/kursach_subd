<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
    <!-- Верхние сводные карточки -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Отслеживается товаров</div>
        <div class="mt-2 flex items-baseline gap-2">
          <span class="text-2xl font-bold text-slate-900 dark:text-white">{{ totalTracked }}</span>
          <span class="text-xs text-slate-400">из {{ maxLimit }} доступных</span>
        </div>
      </div>

      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Достигли желаемой цены</div>
        <div class="mt-2 flex items-baseline gap-2">
          <span class="text-2xl font-bold text-emerald-600 dark:text-emerald-400">{{ targetReachedCount }}</span>
          <span class="text-xs text-slate-400">позиций</span>
        </div>
      </div>

      <div class="saas-card p-5">
        <div class="text-xs font-medium text-slate-500 dark:text-slate-400">Искусственные скидки</div>
        <div class="mt-2 flex items-baseline gap-2">
          <span class="text-2xl font-bold text-amber-600 dark:text-amber-400">{{ fakeDiscountsCount }}</span>
          <span class="text-xs text-slate-400">выявлено</span>
        </div>
      </div>

      <div class="saas-card p-5 flex flex-col justify-between">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-slate-500 dark:text-slate-400">Уведомления Telegram</span>
          <span
            :class="auth.user?.telegram_linked ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950/70 dark:text-emerald-400' : 'bg-amber-50 text-amber-600 dark:bg-amber-950/70 dark:text-amber-400'"
            class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
          >
            {{ auth.user?.telegram_linked ? 'Активны' : 'Не подключены' }}
          </span>
        </div>
        <router-link to="/app/settings" class="text-xs text-indigo-600 dark:text-indigo-400 font-medium hover:underline mt-2 inline-block">
          Настроить каналы связи →
        </router-link>
      </div>
    </div>

    <!-- Карточка добавления товара на отслеживание -->
    <div class="saas-card p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div>
          <h2 class="text-lg font-bold text-slate-900 dark:text-white">Добавить товар на отслеживание</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Вставьте ссылку на карточку товара Wildberries или Ozon либо укажите артикул вручную
          </p>
        </div>

        <div class="inline-flex p-1 bg-slate-100 dark:bg-slate-800 rounded-xl text-xs font-medium">
          <button
            type="button"
            @click="inputMode = 'url'"
            :class="inputMode === 'url' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
            class="px-3 py-1.5 rounded-lg transition-all"
          >
            По ссылке
          </button>
          <button
            type="button"
            @click="inputMode = 'article'"
            :class="inputMode === 'article' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
            class="px-3 py-1.5 rounded-lg transition-all"
          >
            По артикулу
          </button>
        </div>
      </div>

      <form @submit.prevent="handleAddProduct" class="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
        <div v-if="inputMode === 'url'" class="md:col-span-6">
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
            Ссылка на товар
          </label>
          <input
            v-model="trackForm.url"
            type="url"
            required
            placeholder="https://www.wildberries.ru/catalog/211695539/detail.aspx"
            class="input-field"
          />
        </div>

        <template v-else>
          <div class="md:col-span-2">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Маркетплейс</label>
            <select v-model="trackForm.marketplace_code" class="input-field">
              <option value="wb">Wildberries</option>
              <option value="ozon">Ozon</option>
            </select>
          </div>
          <div class="md:col-span-4">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Артикул</label>
            <input
              v-model="trackForm.article"
              type="text"
              required
              placeholder="Например: 211695539"
              class="input-field"
            />
          </div>
        </template>

        <div class="md:col-span-3">
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
            Желаемая цена (₽)
          </label>
          <input
            v-model.number="trackForm.target_price"
            type="number"
            min="1"
            placeholder="Необязательно"
            class="input-field"
          />
        </div>

        <div class="md:col-span-3">
          <button type="submit" :disabled="adding" class="btn-primary w-full">
            {{ adding ? 'Загрузка карточки...' : 'Начать отслеживание' }}
          </button>
        </div>
      </form>

      <div
        v-if="feedbackMsg"
        :class="feedbackError ? 'bg-rose-50 dark:bg-rose-950/50 border-rose-200 dark:border-rose-800 text-rose-600 dark:text-rose-300' : 'bg-emerald-50 dark:bg-emerald-950/50 border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300'"
        class="mt-4 p-3.5 rounded-xl border text-xs"
      >
        {{ feedbackMsg }}
      </div>
    </div>

    <!-- Панель поиска и фильтрации -->
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex flex-wrap items-center gap-4 flex-1">
        <input
          v-model="searchQuery"
          @input="fetchTrackedProducts"
          type="text"
          placeholder="Поиск по названию, бренду или артикулу..."
          class="input-field max-w-sm !py-2"
        />
        <label class="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer select-none">
          <input
            v-model="onlyFakeDiscounts"
            @change="fetchTrackedProducts"
            type="checkbox"
            class="w-4 h-4 rounded accent-indigo-600"
          />
          <span>Показать товары с завышенной старой ценой</span>
        </label>
      </div>

      <button @click="fetchTrackedProducts" class="btn-secondary !py-2 !text-xs">
        Обновить список
      </button>
    </div>

    <!-- Список карточек товаров -->
    <div v-if="loading" class="saas-card p-12 text-center text-sm text-slate-500">
      Загрузка списка отслеживаемых товаров...
    </div>

    <div v-else-if="trackedItems.length === 0" class="saas-card p-12 text-center space-y-2">
      <div class="text-base font-semibold text-slate-900 dark:text-white">У вас пока нет отслеживаемых товаров</div>
      <p class="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
        Вставьте ссылку на любой товар Wildberries или Ozon в форму выше, чтобы получать уведомления о снижении цены и просматривать аналитику.
      </p>
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <div
        v-for="item in trackedItems"
        :key="item.tracking_id"
        class="saas-card overflow-hidden flex flex-col justify-between hover:shadow-md transition-shadow"
      >
        <div>
          <!-- Верхняя плашка карточки -->
          <div class="px-5 py-3 bg-slate-50/80 dark:bg-slate-800/50 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
            <div class="flex items-center gap-2">
              <span class="px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300 font-semibold uppercase text-[11px]">
                {{ item.marketplace_name }}
              </span>
              <span class="text-slate-400 font-mono">#{{ item.article }}</span>
            </div>

            <span
              v-if="item.is_fake_discount"
              class="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 dark:bg-amber-950/80 dark:text-amber-300 text-[11px] font-medium"
            >
              Искусственная скидка
            </span>
            <span
              v-else
              class="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/80 dark:text-emerald-300 text-[11px] font-medium"
            >
              Честная цена
            </span>
          </div>

          <!-- Контент карточки -->
          <div class="p-5 flex gap-4">
            <img
              :src="item.image_url"
              :alt="item.title"
              @error="onImgError"
              class="w-20 h-24 object-cover rounded-xl border border-slate-200 dark:border-slate-700 bg-white shrink-0"
            />
            <div class="min-w-0 flex-1">
              <div class="text-xs text-slate-400 mb-1">
                {{ item.brand || 'Без бренда' }}
                <span v-if="item.reviews_count > 0">• ★ {{ item.rating }} ({{ item.reviews_count }})</span>
              </div>
              <router-link
                :to="`/app/product/${item.product_id}`"
                class="font-semibold text-sm text-slate-900 dark:text-white hover:text-indigo-600 dark:hover:text-indigo-400 line-clamp-2 transition-colors"
              >
                {{ item.title }}
              </router-link>
              <div v-if="item.category_name" class="text-[11px] text-slate-400 mt-1 truncate">
                {{ item.category_name }}
              </div>
            </div>
          </div>

          <!-- Блок цен -->
          <div class="px-5 py-3.5 bg-slate-50/50 dark:bg-slate-800/30 border-t border-b border-slate-100 dark:border-slate-800 grid grid-cols-2 gap-3">
            <div>
              <div class="text-[11px] text-slate-400">Текущая цена</div>
              <div class="text-lg font-bold text-slate-900 dark:text-white mt-0.5">
                {{ formatRub(item.current_price) }}
                <span v-if="item.original_price" class="text-xs text-slate-400 line-through font-normal ml-1">
                  {{ formatRub(item.original_price) }}
                </span>
              </div>
            </div>
            <div class="text-right">
              <div class="text-[11px] text-slate-400">Желаемая цена</div>
              <div
                :class="item.is_target_reached ? 'text-emerald-600 dark:text-emerald-400' : 'text-indigo-600 dark:text-indigo-400'"
                class="text-lg font-bold mt-0.5"
              >
                {{ formatRub(item.target_price) }}
              </div>
            </div>
          </div>
        </div>

        <!-- Управление порогом и переход к аналитике -->
        <div class="p-5 space-y-3">
          <div class="flex items-center gap-2">
            <input
              v-model.number="editThresholds[item.product_id]"
              type="number"
              class="input-field !py-1.5 !text-xs"
              :placeholder="String(item.target_price)"
            />
            <button
              @click="saveTargetPrice(item)"
              class="btn-secondary !py-1.5 !px-3 !text-xs shrink-0"
            >
              Сохранить
            </button>
            <button
              @click="deleteTracked(item.product_id)"
              class="btn-danger !py-1.5 !px-2.5 !text-xs shrink-0"
              title="Удалить из отслеживания"
            >
              Удалить
            </button>
          </div>

          <router-link
            :to="`/app/product/${item.product_id}`"
            class="btn-primary w-full !py-2 !text-xs"
          >
            Открыть аналитику и историю цен →
          </router-link>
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

const targetReachedCount = computed(() => trackedItems.value.filter((i) => i.is_target_reached).length)
const fakeDiscountsCount = computed(() => trackedItems.value.filter((i) => i.is_fake_discount).length)

const onImgError = (e) => {
  e.target.src = 'https://placehold.co/200x240/e2e8f0/475569?text=WB'
}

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
    feedbackMsg.value = `Товар «${res.data.title}» (арт. ${res.data.article}) успешно добавлен в список отслеживания.`
    trackForm.url = ''
    trackForm.article = ''
    trackForm.target_price = null
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Не удалось добавить товар'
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
    feedbackMsg.value = `Желаемая цена для «${item.title}» обновлена на ${formatRub(newTarget)}.`
    await fetchTrackedProducts()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Не удалось сохранить изменения'
  }
}

const deleteTracked = async (productId) => {
  try {
    await api.delete(`/products/tracked/${productId}`)
    feedbackError.value = false
    feedbackMsg.value = 'Товар удален из вашего списка отслеживания.'
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    feedbackError.value = true
    feedbackMsg.value = err.response?.data?.detail || 'Ошибка при удалении'
  }
}

const formatRub = (v) =>
  new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(v || 0)

onMounted(() => {
  fetchTrackedProducts()
})
</script>
