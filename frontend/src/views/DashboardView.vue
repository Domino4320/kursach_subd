<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="saas-card p-5 flex flex-col justify-between relative overflow-hidden">
        <div class="flex items-center justify-between">
          <span class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Мониторинг</span>
          <span class="text-xs font-semibold text-[#B0841D] dark:text-[#E5B94C]">{{ totalTracked }} / {{ maxLimit }}</span>
        </div>
        <div class="mt-2 flex items-baseline gap-2">
          <span class="text-3xl font-bold text-[#151922] dark:text-white">{{ totalTracked }}</span>
          <span class="text-xs text-slate-500 dark:text-slate-400">товаров</span>
        </div>
        <svg viewBox="0 0 120 28" class="w-full h-7 mt-2 overflow-visible">
          <defs>
            <linearGradient id="miniGoldGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#E5B94C" stop-opacity="0.35" />
              <stop offset="100%" stop-color="#E5B94C" stop-opacity="0" />
            </linearGradient>
          </defs>
          <polygon points="0,28 0,22 24,18 48,20 72,11 96,13 120,4 120,28" fill="url(#miniGoldGrad)" />
          <polyline points="0,22 24,18 48,20 72,11 96,13 120,4" fill="none" stroke="#E5B94C" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </div>

      <div class="saas-card p-5 flex items-center justify-between gap-4">
        <div>
          <div class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Цель достигнута</div>
          <div class="mt-2 flex items-baseline gap-2">
            <span class="text-3xl font-bold text-emerald-600 dark:text-emerald-400">{{ targetReachedCount }}</span>
            <span class="text-xs text-slate-500 dark:text-slate-400">позиций</span>
          </div>
          <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-1">Готовы к покупке</div>
        </div>
        <div class="relative w-16 h-16 shrink-0 flex items-center justify-center">
          <svg class="w-16 h-16 -rotate-90" viewBox="0 0 64 64">
            <circle cx="32" cy="32" r="26" fill="none" stroke-width="5" class="stroke-[#D5D9E0] dark:stroke-[#232A34]" />
            <circle
              cx="32"
              cy="32"
              r="26"
              fill="none"
              stroke-width="5"
              stroke="#E5B94C"
              stroke-linecap="round"
              :stroke-dasharray="163.36"
              :stroke-dashoffset="163.36 - (163.36 * (totalTracked ? targetReachedCount / totalTracked : 0))"
            />
          </svg>
          <span class="absolute text-xs font-bold text-[#151922] dark:text-white">
            {{ totalTracked ? Math.round((targetReachedCount / totalTracked) * 100) : 0 }}%
          </span>
        </div>
      </div>

      <div class="saas-card p-5 flex flex-col justify-between">
        <div class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Фейк-скидки</div>
        <div class="mt-2 flex items-baseline gap-2">
          <span class="text-3xl font-bold text-[#B0841D] dark:text-[#E5B94C]">{{ fakeDiscountsCount }}</span>
          <span class="text-xs text-slate-500 dark:text-slate-400">выявлено</span>
        </div>
        <div class="text-[11px] text-slate-500 dark:text-slate-400 mt-2">
          {{ fakeDiscountsCount > 0 ? 'Обнаружено завышение цены' : 'Все цены честные' }}
        </div>
      </div>

      <div class="saas-card p-5 flex flex-col justify-between">
        <div class="flex items-center justify-between">
          <span class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Telegram</span>
          <span
            :class="auth.user?.telegram_linked ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/25' : 'bg-amber-500/15 text-amber-700 dark:text-[#E5B94C] border border-amber-500/25'"
            class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold"
          >
            {{ auth.user?.telegram_linked ? 'Активен' : 'Не подключён' }}
          </span>
        </div>
        <div class="text-xs text-slate-500 dark:text-slate-400 mt-2">
          Мгновенные уведомления при падении цены
        </div>
        <router-link to="/app/settings" class="text-xs text-[#B0841D] dark:text-[#E5B94C] font-semibold hover:underline mt-2 inline-block">
          Настроить каналы →
        </router-link>
      </div>
    </div>

    <div class="saas-card p-6">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div>
          <h2 class="text-lg font-bold text-slate-900 dark:text-white">Добавить товар на отслеживание</h2>
          <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Вставьте ссылку или артикул — цена рассчитывается по вашим текущим ПВЗ из личных настроек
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

      <form @submit.prevent="handleAddProduct" novalidate class="space-y-3">
        <div class="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
          <div v-if="inputMode === 'url'" class="md:col-span-8">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
              Ссылка на товар Wildberries
            </label>
            <input
              v-model="trackForm.url"
              @input="addFormErrors.source = ''"
              type="text"
              maxlength="550"
              placeholder="https://www.wildberries.by/catalog/269960855/detail.aspx"
              class="input-field"
            />
            <p v-if="addFormErrors.source" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ addFormErrors.source }}
            </p>
          </div>

          <div v-else class="md:col-span-8">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Артикул Wildberries</label>
            <input
              v-model="trackForm.article"
              @input="addFormErrors.source = ''"
              type="text"
              inputmode="numeric"
              maxlength="24"
              placeholder="Например: 269960855"
              class="input-field"
            />
            <p v-if="addFormErrors.source" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ addFormErrors.source }}
            </p>
          </div>

          <div class="md:col-span-2">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
              Цель ({{ currencySymbol }})
            </label>
            <input
              v-model.number="trackForm.target_price"
              @input="addFormErrors.targetPrice = ''"
              type="number"
              step="any"
              min="0.01"
              placeholder="Авто"
              class="input-field"
            />
            <p v-if="addFormErrors.targetPrice" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ addFormErrors.targetPrice }}
            </p>
          </div>

          <div class="md:col-span-2 md:pt-6">
            <button type="submit" :disabled="adding" class="btn-primary w-full">
              {{ adding ? 'Загрузка...' : 'Отслеживать' }}
            </button>
          </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
          <div class="md:col-span-6 space-y-1">
            <div class="flex items-center gap-2">
              <input
                v-model="trackForm.custom_note"
                @input="addFormErrors.customNote = ''"
                type="text"
                maxlength="300"
                placeholder="Заметка к товару (например: подарок на ДР)"
                class="input-field !py-1.5 !text-xs flex-1"
              />
              <span
                class="text-[11px] font-mono shrink-0"
                :class="(trackForm.custom_note || '').length > FIELD_LIMITS.customNote.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
              >
                {{ (trackForm.custom_note || '').length }}/{{ FIELD_LIMITS.customNote.max }}
              </span>
            </div>
            <p v-if="addFormErrors.customNote" class="text-[11px] text-rose-600 dark:text-rose-400">
              {{ addFormErrors.customNote }}
            </p>
          </div>
          <div class="md:col-span-6 flex flex-wrap items-center gap-4 text-xs text-slate-600 dark:text-slate-300 md:pt-1.5">
            <label class="inline-flex items-center gap-2 cursor-pointer select-none">
              <input
                v-model="trackForm.notify_on_restock"
                type="checkbox"
                class="rounded border-slate-300 dark:border-slate-600 text-amber-500 focus:ring-amber-500"
              />
              <span>Уведомлять о появлении в наличии</span>
            </label>
            <label class="inline-flex items-center gap-2 cursor-pointer select-none">
              <input
                v-model="trackForm.notify_on_any_drop"
                type="checkbox"
                class="rounded border-slate-300 dark:border-slate-600 text-amber-500 focus:ring-amber-500"
              />
              <span>При любом снижении цены</span>
            </label>
          </div>
        </div>

        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl bg-[#ECEEF2]/70 dark:bg-[#10141A] border border-[#D0D5DD] dark:border-[#262E3A] text-xs">
          <div class="flex items-center gap-1.5 min-w-0 leading-none">
            <span class="text-slate-400 shrink-0">ПВЗ Wildberries:</span>
            <span class="font-medium text-[#151922] dark:text-white truncate">📍 {{ currentWbPvzLabel }}</span>
          </div>
          <router-link
            to="/app/settings"
            class="inline-flex items-center text-[#B0841D] dark:text-[#E5B94C] font-semibold hover:underline shrink-0 leading-none"
          >
            Изменить ПВЗ в настройках →
          </router-link>
        </div>
      </form>
    </div>

    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="flex flex-wrap items-center gap-3 flex-1">
        <input
          v-model="searchQuery"
          @input="debouncedFetchTrackedProducts"
          type="text"
          maxlength="120"
          placeholder="Поиск по названию, бренду или артикулу..."
          class="input-field max-w-xs !py-2"
        />
        <label class="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer select-none">
          <input
            v-model="onlyFakeDiscounts"
            @change="fetchTrackedProducts"
            type="checkbox"
            class="w-4 h-4 rounded accent-indigo-600"
          />
          <span>Завышенная старая цена</span>
        </label>
      </div>

      <button @click="fetchTrackedProducts" class="btn-secondary !py-2 !text-xs">
        Обновить список
      </button>
    </div>

    <div v-if="loading" class="saas-card p-12 text-center text-sm text-slate-500">
      Загрузка списка отслеживаемых товаров...
    </div>

    <div v-else-if="trackedItems.length === 0" class="saas-card p-12 text-center space-y-2">
      <div class="text-base font-semibold text-slate-900 dark:text-white">У вас пока нет отслеживаемых товаров</div>
      <p class="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
        Вставьте ссылку на любой товар Wildberries в форму выше, чтобы получать уведомления о снижении цены и просматривать аналитику.
      </p>
    </div>

    <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      <div
        v-for="item in trackedItems"
        :key="item.tracking_id"
        class="saas-card overflow-hidden flex flex-col justify-between hover:border-[#C59626]/60 dark:hover:border-[#E5B94C]/50 hover:shadow-lg transition-all"
      >
        <div>
          <div class="px-5 py-3 bg-[#ECEEF2]/80 dark:bg-[#10141A] border-b border-[#D5D9E0] dark:border-[#232A34] flex items-center justify-between text-xs">
            <div class="flex items-center gap-2">
              <span class="px-2.5 py-0.5 rounded-full bg-[#C59626]/15 text-[#9A7214] dark:bg-[#E5B94C]/15 dark:text-[#E5B94C] border border-[#C59626]/30 dark:border-[#E5B94C]/30 font-semibold uppercase text-[10px] tracking-wide">
                {{ item.marketplace_name }}
              </span>
              <span class="text-slate-400 font-mono text-[11px]">#{{ item.article }}</span>
            </div>

            <span
              v-if="item.product_status === 'unavailable'"
              class="px-2.5 py-0.5 rounded-full bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/25 text-[11px] font-medium"
            >
              Удалён с WB
            </span>
            <span
              v-else-if="!item.in_stock"
              class="px-2.5 py-0.5 rounded-full bg-slate-500/15 text-slate-600 dark:text-slate-300 border border-slate-500/25 text-[11px] font-medium"
            >
              Нет в наличии
            </span>
            <span
              v-else-if="item.is_fake_discount"
              class="px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/25 text-[11px] font-medium"
            >
              Искусственная скидка
            </span>
            <span
              v-else
              class="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/25 text-[11px] font-medium"
            >
              Честная цена
            </span>
          </div>

          <div class="p-5 flex gap-4">
            <img
              :src="item.image_url"
              :alt="item.title"
              @error="onImgError"
              class="w-20 h-24 object-cover rounded-xl border border-[#D5D9E0] dark:border-[#262E3A] bg-white shrink-0"
            />
            <div class="min-w-0 flex-1">
              <div class="text-xs text-slate-500 dark:text-slate-400 mb-1 flex items-center gap-1.5 truncate">
                <span class="truncate">{{ item.brand && item.brand !== item.marketplace_name ? item.brand : 'Без бренда' }}</span>
                <span v-if="item.reviews_count > 0" class="text-[#C59626] dark:text-[#E5B94C] shrink-0">• ★ {{ item.rating }} ({{ item.reviews_count }})</span>
              </div>
              <router-link
                :to="`/app/product/${item.product_id}`"
                class="font-semibold text-sm text-[#151922] dark:text-white hover:text-[#B0841D] dark:hover:text-[#E5B94C] line-clamp-2 transition-colors"
              >
                {{ item.title }}
              </router-link>
              <div v-if="item.pvz_label || item.delivery_city" class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400 flex items-center gap-1 truncate" :title="item.pvz_label">
                <span>📍 ПВЗ: {{ item.pvz_label || `${item.delivery_country ? `${item.delivery_country}, ` : ''}${item.delivery_city}` }}</span>
              </div>
            </div>
          </div>

          <div class="px-5 py-3.5 bg-[#ECEEF2]/60 dark:bg-[#10141A]/80 border-t border-b border-[#D5D9E0] dark:border-[#232A34] space-y-2.5">
            <div class="grid grid-cols-2 gap-3">
              <div>
                <div class="text-[11px] text-slate-500 dark:text-slate-400">Текущая цена</div>
                <div v-if="item.product_status === 'unavailable'" class="text-sm font-bold text-rose-600 dark:text-rose-400 mt-1">
                  Товар удалён с WB
                </div>
                <div v-else-if="!item.in_stock || !item.current_price" class="text-sm font-bold text-amber-600 dark:text-amber-400 mt-1">
                  Нет в наличии
                </div>
                <div v-else class="text-lg font-bold text-[#151922] dark:text-white mt-0.5">
                  {{ formatRub(item.current_price, item, 'current') }}
                  <span v-if="item.original_price" class="text-xs text-slate-400 line-through font-normal ml-1">
                    {{ formatRub(item.original_price, item, 'original') }}
                  </span>
                </div>
              </div>
              <div class="text-right">
                <div class="text-[11px] text-slate-500 dark:text-slate-400">Желаемая цена</div>
                <div
                  :class="item.is_target_reached ? 'text-emerald-600 dark:text-emerald-400' : 'text-[#B0841D] dark:text-[#E5B94C]'"
                  class="text-lg font-bold mt-0.5"
                >
                  {{ item.target_price > 0 ? formatRub(item.target_price) : '—' }}
                </div>
              </div>
            </div>

            <div v-if="item.product_status === 'unavailable'" class="text-[11px] font-medium text-rose-600 dark:text-rose-400">
              Товар больше не продаётся на Wildberries
            </div>
            <div v-else-if="!item.in_stock || !item.current_price" class="text-[11px] font-medium text-amber-600 dark:text-amber-400">
              Нет в наличии — уведомим при появлении
            </div>
            <div v-else>
              <div class="flex justify-between text-[10px] text-slate-500 dark:text-slate-400 mb-1">
                <span>{{ item.is_target_reached ? 'Цель достигнута!' : 'До желаемой цены' }}</span>
                <span class="font-semibold" :class="item.is_target_reached ? 'text-emerald-600 dark:text-emerald-400' : 'text-[#B0841D] dark:text-[#E5B94C]'">
                  {{ item.is_target_reached ? 'Готово' : `-${formatRub(Math.max(0, item.current_price - item.target_price))}` }}
                </span>
              </div>
              <div class="h-1.5 w-full rounded-full bg-[#D5D9E0] dark:bg-[#232A34] overflow-hidden">
                <div
                  class="h-full rounded-full transition-all duration-300"
                  :class="item.is_target_reached ? 'bg-emerald-500' : 'bg-gradient-to-r from-[#C59626] to-[#E5B94C]'"
                  :style="{ width: item.is_target_reached ? '100%' : `${Math.min(95, Math.max(12, Math.round((item.target_price / (item.current_price || 1)) * 100)))}%` }"
                ></div>
              </div>
            </div>
          </div>
        </div>

        <div class="p-5 space-y-3">
          <div class="flex items-center gap-2">
            <input
              v-model.number="editThresholds[item.product_id]"
              type="number"
              step="any"
              min="0.01"
              class="input-field !py-1.5 !text-xs"
              :placeholder="String(fromRub(item.target_price) ?? item.target_price)"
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

          <div class="space-y-1">
            <textarea
              v-model="editNotes[item.product_id]"
              rows="2"
              maxlength="300"
              placeholder="Заметка к товару..."
              class="input-field !py-1.5 !text-xs resize-none max-h-[54px] overflow-y-auto"
            />
            <div class="flex items-center justify-between gap-2">
              <span
                class="text-[10px] font-mono"
                :class="(editNotes[item.product_id] || '').length > FIELD_LIMITS.customNote.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
              >
                {{ (editNotes[item.product_id] || '').length }} / {{ FIELD_LIMITS.customNote.max }}
              </span>
              <router-link
                :to="`/app/product/${item.product_id}`"
                class="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-[#B0841D] dark:hover:text-[#E5B94C] px-1.5 py-0.5 rounded-md hover:bg-slate-200/60 dark:hover:bg-slate-800 transition-colors"
                title="Открыть полную заметку на карточке товара"
              >
                <MoreHorizontal class="w-3.5 h-3.5" />
              </router-link>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-slate-600 dark:text-slate-300">
            <label class="inline-flex items-center gap-1.5 cursor-pointer select-none">
              <input
                v-model="editRestock[item.product_id]"
                type="checkbox"
                @change="saveTrackingFlags(item)"
                class="rounded border-slate-300 dark:border-slate-600 text-amber-500 focus:ring-amber-500"
              />
              <span>Появление в наличии</span>
            </label>
            <label class="inline-flex items-center gap-1.5 cursor-pointer select-none">
              <input
                v-model="editAnyDrop[item.product_id]"
                type="checkbox"
                @change="saveTrackingFlags(item)"
                class="rounded border-slate-300 dark:border-slate-600 text-amber-500 focus:ring-amber-500"
              />
              <span>Любое снижение цены</span>
            </label>
          </div>

          <router-link
            :to="`/app/product/${item.product_id}`"
            class="btn-primary w-full !py-2 !text-xs"
          >
            Аналитика и история цен →
          </router-link>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { useCurrency } from '../composables/useCurrency'
const { currency, currencySymbol, formatPrice: formatRub, fromRub, toRub } = useCurrency()
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { MoreHorizontal } from 'lucide-vue-next'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import {
  FIELD_LIMITS,
  validateWbUrl,
  validateArticle,
  validateTargetPrice,
  validateCustomNote,
  extractApiError,
} from '../utils/validation'

const auth = useAuthStore()
const toast = useToast()

const inputMode = ref('url')
const regionsList = ref([
  { code: 'by_minsk', country: 'Беларусь', city: 'Минск', pvz_label: 'Минск (Центральный р-н)' },
  { code: 'by_brest', country: 'Беларусь', city: 'Брест', pvz_label: 'Брест (Ленинский р-н)' },
  { code: 'by_grodno', country: 'Беларусь', city: 'Гродно', pvz_label: 'Гродно (Ленинский р-н)' },
  { code: 'by_gomel', country: 'Беларусь', city: 'Гомель', pvz_label: 'Гомель (Советский р-н)' },
  { code: 'by_vitebsk', country: 'Беларусь', city: 'Витебск', pvz_label: 'Витебск (Железнодорожный р-н)' },
  { code: 'by_mogilev', country: 'Беларусь', city: 'Могилёв', pvz_label: 'Могилёв (Ленинский р-н)' },
  { code: 'ru_moscow', country: 'Россия', city: 'Москва', pvz_label: 'Москва (Тверской р-н)' },
  { code: 'ru_spb', country: 'Россия', city: 'Санкт-Петербург', pvz_label: 'Санкт-Петербург (Центр)' },
  { code: 'ru_kazan', country: 'Россия', city: 'Казань', pvz_label: 'Казань (Вахитовский р-н)' },
  { code: 'ru_ekb', country: 'Россия', city: 'Екатеринбург', pvz_label: 'Екатеринбург (Верх-Исетский р-н)' },
  { code: 'ru_novosibirsk', country: 'Россия', city: 'Новосибирск', pvz_label: 'Новосибирск (Октябрьский р-н)' },
  { code: 'ru_krasnodar', country: 'Россия', city: 'Краснодар', pvz_label: 'Краснодар (Центр)' },
  { code: 'kz_almaty', country: 'Казахстан', city: 'Алматы', pvz_label: 'Алматы (Алмалинский р-н)' },
  { code: 'kz_astana', country: 'Казахстан', city: 'Астана', pvz_label: 'Астана (Есильский р-н)' },
])

const trackForm = reactive({
  url: '',
  marketplace_code: 'wb',
  article: '',
  target_price: null,
  initial_price: null,
  notify_on_restock: true,
  notify_on_any_drop: false,
  custom_note: '',
})

const editNotes = reactive({})
const editRestock = reactive({})
const editAnyDrop = reactive({})
const addFormErrors = reactive({
  source: '',
  targetPrice: '',
  customNote: '',
})

const getSavedPvzFor = (mp) => {
  const userPvz = auth.user?.pvz_settings?.[mp]
  if (userPvz && userPvz.region_code) {
    return {
      region_code: userPvz.region_code,
      custom_dest: userPvz.custom_dest ?? undefined,
      pvz_address: userPvz.pvz_address || undefined,
    }
  }
  return {
    region_code: 'by_minsk',
    custom_dest: undefined,
    pvz_address: undefined,
  }
}

const formatPvzDisplay = (mp) => {
  const cfg = getSavedPvzFor(mp)
  if (cfg.pvz_address) return cfg.pvz_address
  const r = regionsList.value.find((x) => x.code === cfg.region_code)
  return r ? `${r.country}, ${r.city} (стандартный)` : 'Минск (стандартный)'
}

const currentWbPvzLabel = computed(() => formatPvzDisplay('wb'))

const adding = ref(false)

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

const fetchRegions = async () => {
  try {
    const res = await api.get('/products/regions')
    if (Array.isArray(res.data) && res.data.length > 0) {
      regionsList.value = res.data
    }
  } catch {
  }
}

let searchDebounceTimer = null
const debouncedFetchTrackedProducts = () => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
  searchDebounceTimer = setTimeout(() => {
    fetchTrackedProducts()
  }, 280)
}

const fetchTrackedProducts = async () => {
  loading.value = true
  try {
    const res = await api.get('/products/tracked', {
      params: {
        search: searchQuery.value || undefined,
        marketplace_code: 'wb',
        only_fake_discounts: onlyFakeDiscounts.value,
      },
    })
    trackedItems.value = res.data.items
    totalTracked.value = res.data.total
    maxLimit.value = res.data.max_limit
    res.data.items.forEach((item) => {
      editThresholds[item.product_id] = fromRub(item.target_price)
      editNotes[item.product_id] = item.custom_note || ''
      editRestock[item.product_id] = item.notify_on_restock ?? true
      editAnyDrop[item.product_id] = item.notify_on_any_drop ?? false
    })
  } finally {
    loading.value = false
  }
}

watch(currency, () => {
  trackedItems.value.forEach((item) => {
    editThresholds[item.product_id] = fromRub(item.target_price)
  })
})

const handleAddProduct = async () => {
  addFormErrors.source =
    inputMode.value === 'url'
      ? validateWbUrl(trackForm.url)
      : validateArticle(trackForm.article)
  addFormErrors.targetPrice = validateTargetPrice(trackForm.target_price, { required: false })
  addFormErrors.customNote = validateCustomNote(trackForm.custom_note)

  if (addFormErrors.source || addFormErrors.targetPrice || addFormErrors.customNote) {
    toast.error(addFormErrors.source || addFormErrors.targetPrice || addFormErrors.customNote)
    return
  }

  adding.value = true
  try {
    let normalizedUrl = (trackForm.url || '').trim()
    if (inputMode.value === 'url' && normalizedUrl && !/^\d+$/.test(normalizedUrl) && !/^https?:\/\//i.test(normalizedUrl)) {
      normalizedUrl = `https://${normalizedUrl}`
      trackForm.url = normalizedUrl
    }
    const pvzCfg = getSavedPvzFor('wb')
    const targetRub = trackForm.target_price ? toRub(trackForm.target_price) : undefined
    const cleanNote = (trackForm.custom_note || '').trim()
    const payload =
      inputMode.value === 'url'
        ? {
            url: normalizedUrl,
            marketplace_code: 'wb',
            region_code: pvzCfg.region_code,
            custom_dest: pvzCfg.custom_dest,
            pvz_address: pvzCfg.pvz_address,
            target_price: targetRub || undefined,
            notify_on_restock: trackForm.notify_on_restock,
            notify_on_any_drop: trackForm.notify_on_any_drop,
            custom_note: cleanNote || undefined,
          }
        : {
            marketplace_code: 'wb',
            article: trackForm.article.trim(),
            region_code: pvzCfg.region_code,
            custom_dest: pvzCfg.custom_dest,
            pvz_address: pvzCfg.pvz_address,
            target_price: targetRub || undefined,
            notify_on_restock: trackForm.notify_on_restock,
            notify_on_any_drop: trackForm.notify_on_any_drop,
            custom_note: cleanNote || undefined,
          }
    const res = await api.post('/products/track', payload)
    toast.success(`Товар «${res.data.title}» (арт. ${res.data.article}) успешно добавлен в отслеживание.`)
    trackForm.url = ''
    trackForm.article = ''
    trackForm.target_price = null
    trackForm.initial_price = null
    trackForm.notify_on_restock = true
    trackForm.notify_on_any_drop = false
    trackForm.custom_note = ''
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось добавить товар'))
  } finally {
    adding.value = false
  }
}

const saveTargetPrice = async (item) => {
  const newTarget = editThresholds[item.product_id]
  const priceErr = validateTargetPrice(newTarget, { required: true })
  if (priceErr) {
    toast.error(priceErr)
    return
  }
  const noteText = editNotes[item.product_id] || ''
  const noteErr = validateCustomNote(noteText)
  if (noteErr) {
    toast.error(noteErr)
    return
  }
  const targetRub = toRub(newTarget)
  if (!targetRub || targetRub <= 0) {
    toast.error('Укажите корректную желаемую цену')
    return
  }
  try {
    await api.patch(`/products/tracked/${item.product_id}`, {
      target_price: targetRub,
      custom_note: noteText.trim(),
      notify_on_restock: Boolean(editRestock[item.product_id]),
      notify_on_any_drop: Boolean(editAnyDrop[item.product_id]),
    })
    toast.success(`Параметры отслеживания для «${item.title}» сохранены.`)
    await fetchTrackedProducts()
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось сохранить изменения'))
  }
}

const saveTrackingFlags = async (item) => {
  try {
    await api.patch(`/products/tracked/${item.product_id}`, {
      notify_on_restock: Boolean(editRestock[item.product_id]),
      notify_on_any_drop: Boolean(editAnyDrop[item.product_id]),
    })
    toast.success(`Настройки уведомлений для «${item.title}» обновлены.`)
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось обновить настройки уведомлений'))
    await fetchTrackedProducts()
  }
}

const deleteTracked = async (productId) => {
  try {
    await api.delete(`/products/tracked/${productId}`)
    toast.success('Товар удален из вашего списка отслеживания.')
    await fetchTrackedProducts()
    await auth.fetchMe()
  } catch (err) {
    toast.error(extractApiError(err, 'Ошибка при удалении'))
  }
}

onMounted(async () => {
  await auth.fetchMe().catch(() => {})
  fetchRegions()
  fetchTrackedProducts()
})
</script>
