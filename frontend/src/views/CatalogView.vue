<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold text-slate-900 dark:text-white">Каталог товаров Wildberries</h1>
        <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Все карточки товаров Wildberries, которые были спарсены и доступны для отслеживания
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <router-link to="/app/dashboard" class="btn-primary !text-xs">
          + Добавить новый товар
        </router-link>
      </div>
    </div>

    <div v-if="loading" class="saas-card p-12 text-center text-sm text-slate-500">
      Загрузка каталога...
    </div>

    <div v-else-if="catalog.length === 0" class="saas-card p-12 text-center space-y-3">
      <div class="text-base font-semibold text-slate-900 dark:text-white">Каталог пока пуст</div>
      <p class="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
        В системе нет предзагруженных фейковых товаров. Перейдите во вкладку «Мои товары» и добавьте любую реальную ссылку с Wildberries.
      </p>
      <router-link to="/app/dashboard" class="btn-primary !text-xs mt-2">
        Перейти к добавлению товара
      </router-link>
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <div
        v-for="p in catalog"
        :key="p.id"
        class="saas-card p-5 flex flex-col justify-between gap-4"
      >
        <div class="flex gap-4">
          <img
            :src="p.image_url"
            :alt="p.title"
            @error="onImgError"
            class="w-20 h-24 object-cover rounded-xl border border-slate-200 dark:border-slate-700 bg-white shrink-0"
          />
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2 text-xs text-slate-400 mb-1 flex-wrap">
              <span class="uppercase font-semibold text-indigo-600 dark:text-indigo-400">{{ p.marketplace_name }}</span>
              <span>•</span>
              <span class="font-mono">#{{ p.article }}</span>
              <span v-if="p.status === 'unavailable'" class="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-400 text-[10px] font-semibold">
                Удалён с WB
              </span>
              <span v-else-if="!p.in_stock" class="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-500 dark:text-slate-400 text-[10px] font-semibold">
                Нет в наличии
              </span>
            </div>
            <router-link
              :to="`/app/product/${p.id}`"
              class="font-semibold text-sm text-slate-900 dark:text-white hover:text-indigo-600 line-clamp-2"
            >
              {{ p.title }}
            </router-link>
            <div class="text-xs text-slate-500 mt-1">{{ p.brand }} • ★ {{ p.rating }} ({{ p.reviews_count }})</div>
            <div v-if="p.pvz_label || p.delivery_city" class="text-[11px] text-slate-400 mt-0.5 truncate" :title="p.pvz_label">
              📍 ПВЗ: {{ p.pvz_label || `${p.delivery_country ? `${p.delivery_country}, ` : ''}${p.delivery_city}` }}
            </div>
            <div v-if="p.status === 'unavailable'" class="text-sm font-semibold text-rose-600 dark:text-rose-400 mt-2">
              Товар удалён с WB
            </div>
            <div v-else-if="!p.in_stock || !p.current_price" class="text-sm font-semibold text-amber-600 dark:text-amber-400 mt-2">
              Нет в наличии
            </div>
            <div v-else class="text-lg font-bold text-slate-900 dark:text-white mt-2">
              {{ formatRub(p.current_price, p, 'current') }}
            </div>
          </div>
        </div>

        <div class="flex items-center gap-2 pt-3 border-t border-slate-100 dark:border-slate-800">
          <router-link :to="`/app/product/${p.id}`" class="btn-secondary flex-1 !py-2 !text-xs">
            Аналитика
          </router-link>
          <span
            v-if="p.is_tracked_by_me"
            class="px-3 py-2 text-xs font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/50 rounded-xl"
          >
            Отслеживается ✓
          </span>
          <span
            v-else-if="p.status === 'unavailable'"
            class="flex-1 text-center px-3 py-2 text-xs font-semibold text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/40 rounded-xl"
          >
            Недоступен
          </span>
          <button
            v-else
            @click="quickTrack(p)"
            :disabled="trackingProductId === p.id"
            class="btn-primary flex-1 !py-2 !text-xs"
          >
            {{ trackingProductId === p.id ? 'Добавление...' : 'Отслеживать' }}
          </button>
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
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { extractApiError } from '../utils/validation'

const auth = useAuthStore()
const toast = useToast()
const loading = ref(true)
const catalog = ref([])
const trackingProductId = ref(null)

const onImgError = (e) => {
  e.target.src = 'https://placehold.co/200x240/e2e8f0/475569?text=WB'
}

const fetchCatalog = async () => {
  loading.value = true
  try {
    const res = await api.get('/products/catalog', {
      params: {
        marketplace_code: 'wb',
      },
    })
    catalog.value = res.data
  } finally {
    loading.value = false
  }
}

const quickTrack = async (p) => {
  trackingProductId.value = p.id
  try {
    const mpPvz = auth.user?.pvz_settings?.[p.marketplace_code] || {}
    await api.post('/products/track', {
      marketplace_code: p.marketplace_code,
      article: p.article,
      region_code: mpPvz.region_code || p.region_code || 'by_minsk',
      custom_dest: mpPvz.custom_dest ?? p.wb_dest ?? undefined,
      pvz_address: mpPvz.pvz_address || p.pvz_label || undefined,
    })
    p.is_tracked_by_me = true
    toast.success(`Товар «${p.title}» добавлен в отслеживание`)
    await auth.fetchMe()
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось добавить товар в отслеживание'))
  } finally {
    trackingProductId.value = null
  }
}

onMounted(() => {
  fetchCatalog()
})
</script>
