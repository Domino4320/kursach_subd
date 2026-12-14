<template>
  <div class="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <router-link to="/app/dashboard" class="btn-secondary !py-2 !text-xs">
        ← К списку товаров
      </router-link>

      <div class="inline-flex p-1 bg-slate-100 dark:bg-slate-800 rounded-xl text-xs font-medium">
        <button
          v-for="d in [14, 30, 60, 90]"
          :key="d"
          @click="changePeriod(d)"
          :class="periodDays === d ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
          class="px-3 py-1.5 rounded-lg transition-all"
        >
          {{ d }} дней
        </button>
      </div>
    </div>

    <div v-if="loading" class="saas-card p-12 text-center text-sm text-slate-500">
      Загрузка карточки товара и расчет аналитики...
    </div>

    <template v-else-if="product">
      <div class="saas-card p-6 grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
        <div class="lg:col-span-3 flex justify-center">
          <img
            :src="product.image_url"
            :alt="product.title"
            @error="onImgError"
            class="w-44 h-52 object-cover rounded-2xl border border-slate-200 dark:border-slate-800 bg-white"
          />
        </div>

        <div class="lg:col-span-9 space-y-4">
          <div class="flex flex-wrap items-center gap-2 text-xs">
            <span class="px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300 font-semibold uppercase">
              {{ product.marketplace_name }}
            </span>
            <span class="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-mono">
              Артикул: {{ product.article }}
            </span>
            <span v-if="product.category_name" class="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
              {{ product.category_name }}
            </span>
            <span v-if="product.reviews_count > 0" class="px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-medium">
              ★ {{ product.rating }} ({{ product.reviews_count }} отзывов)
            </span>
            <span v-if="product.status === 'unavailable'" class="px-2.5 py-1 rounded-lg bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 font-semibold">
              Удалён с Wildberries
            </span>
            <span v-else-if="!product.in_stock" class="px-2.5 py-1 rounded-lg bg-slate-200/80 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-semibold">
              Нет в наличии
            </span>
          </div>

          <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white leading-snug">
            {{ product.title }}
          </h1>

          <div
            v-if="product.status === 'unavailable'"
            class="p-3.5 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800/70 text-xs text-rose-800 dark:text-rose-200"
          >
            <span class="font-semibold">Товар удалён с Wildberries:</span> карточка больше не продаётся на маркетплейсе. Исторические данные сохранены для справки.
          </div>
          <div
            v-else-if="!product.in_stock || !product.current_price"
            class="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800/70 text-xs text-amber-900 dark:text-amber-200"
          >
            <span class="font-semibold">Товара сейчас нет в наличии на Wildberries:</span> актуальная цена отсутствует. Вы можете оставить отслеживание, чтобы получить уведомление о поступлении.
          </div>
          <div
            v-else-if="analytics?.is_fake_discount"
            class="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800/70 text-xs text-amber-900 dark:text-amber-200"
          >
            <span class="font-semibold">Внимание: признак искусственной скидки (завышенной старой цены).</span>
            Зачеркнутая цена продавца ({{ formatRub(product.original_price, product, 'original') }}) существенно превышает реальную историческую медиану ({{ formatRub(analytics.median_price) }}) и не подтверждается историей продаж.
          </div>
          <div
            v-else
            class="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 text-xs text-emerald-800 dark:text-emerald-300"
          >
            <span class="font-semibold">Честная цена:</span> текущая стоимость соответствует реальной исторической динамике (медиана — {{ formatRub(analytics?.median_price) }}).
          </div>

          <div class="pt-3 border-t border-slate-100 dark:border-slate-800 space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div class="text-xs text-slate-400">
                  Актуальная стоимость
                  <span v-if="product.pvz_label || product.delivery_city">
                    (📍 ПВЗ: {{ product.pvz_label || `${product.delivery_country}, ${product.delivery_city}` }})
                  </span>
                </div>
                <div v-if="product.status === 'unavailable'" class="text-2xl font-bold text-rose-600 dark:text-rose-400 mt-1">
                  Товар удалён с WB
                </div>
                <div v-else-if="!product.in_stock || !product.current_price" class="text-2xl font-bold text-amber-600 dark:text-amber-400 mt-1">
                  Нет в наличии
                </div>
                <div v-else class="text-3xl font-bold text-slate-900 dark:text-white mt-0.5">
                  {{ formatRub(product.current_price, product, 'current') }}
                  <span v-if="product.original_price" class="text-sm text-slate-400 line-through font-normal ml-2">
                    {{ formatRub(product.original_price, product, 'original') }}
                  </span>
                </div>
              </div>

              <div class="flex flex-wrap items-center gap-2">
                <span
                  v-if="product.tracking_active"
                  class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60 text-xs font-semibold"
                >
                  ✓ Отслеживается
                </span>
                <button
                  v-else-if="product.status !== 'unavailable'"
                  type="button"
                  @click="trackCurrentProduct"
                  :disabled="trackingMainProduct"
                  class="btn-secondary !text-xs !py-2 !px-3.5"
                >
                  {{ trackingMainProduct ? 'Добавление...' : '+ Отслеживать' }}
                </button>
                <a :href="product.url" target="_blank" rel="noopener" class="btn-primary !text-xs">
                  Открыть на {{ product.marketplace_name }} ↗
                </a>
              </div>
            </div>

            <div
              v-if="product.tracking_active"
              class="p-3.5 rounded-xl bg-amber-50/60 dark:bg-amber-950/20 border border-amber-200/70 dark:border-amber-800/40 space-y-2"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="text-xs font-semibold text-amber-800 dark:text-amber-300">Заметка к товару</span>
                <button
                  v-if="!editingNote"
                  type="button"
                  @click="startEditNote"
                  class="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  {{ product.custom_note ? 'Изменить' : '+ Добавить заметку' }}
                </button>
              </div>

              <div v-if="!editingNote">
                <p
                  v-if="product.custom_note"
                  class="text-xs text-slate-700 dark:text-slate-200 whitespace-pre-wrap break-words [overflow-wrap:anywhere] leading-relaxed"
                  :class="!noteExpanded && isLongNote(product.custom_note) ? 'line-clamp-2' : ''"
                >
                  {{ product.custom_note }}
                </p>
                <p v-else class="text-xs text-slate-400 dark:text-slate-500">
                  Заметка пока не добавлена.
                </p>
                <button
                  v-if="product.custom_note && isLongNote(product.custom_note)"
                  type="button"
                  @click="noteExpanded = !noteExpanded"
                  class="mt-1 text-[11px] font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  {{ noteExpanded ? 'Свернуть' : 'Показать полностью' }}
                </button>
              </div>

              <div v-else class="space-y-2">
                <textarea
                  v-model="noteDraft"
                  @input="noteError = ''"
                  rows="3"
                  maxlength="300"
                  placeholder="Например: подарок на день рождения, дождаться скидки..."
                  class="input-field !py-2 !text-xs resize-y"
                />
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <span
                    class="text-[11px] font-mono"
                    :class="noteDraft.length > FIELD_LIMITS.customNote.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
                  >
                    {{ noteDraft.length }} / {{ FIELD_LIMITS.customNote.max }}
                  </span>
                  <div class="flex items-center gap-2">
                    <button type="button" @click="cancelEditNote" class="btn-secondary !py-1.5 !px-3 !text-xs">
                      Отмена
                    </button>
                    <button type="button" @click="saveProductNote" :disabled="savingNote" class="btn-primary !py-1.5 !px-3.5 !text-xs">
                      {{ savingNote ? 'Сохранение...' : 'Сохранить' }}
                    </button>
                  </div>
                </div>
                <p v-if="noteError" class="text-[11px] text-rose-600 dark:text-rose-400">{{ noteError }}</p>
              </div>
            </div>

            <div class="pt-1 space-y-2">
              <div class="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-center">
                <div class="md:col-span-4">
                  <select
                    v-model="selectedRegion"
                    @change="onDetailRegionSelectChange"
                    :disabled="updatingRegion"
                    class="input-field !py-1.5 !text-xs"
                    title="Выберите страну и город доставки"
                  >
                    <option v-for="reg in regionsList" :key="reg.code" :value="reg.code">
                      {{ reg.country }} — {{ reg.city }}
                    </option>
                  </select>
                </div>
                <div class="md:col-span-8 flex gap-2">
                  <input
                    v-model="detailPvzSearch"
                    @keydown.enter.prevent="searchDetailPvzList"
                    :disabled="updatingRegion"
                    type="text"
                    placeholder="🔍 Введите улицу или номер дома ПВЗ для поиска..."
                    class="input-field !py-1.5 !text-xs flex-1"
                  />
                  <button
                    type="button"
                    @click="searchDetailPvzList"
                    :disabled="updatingRegion || detailPvzSearching"
                    class="btn-secondary !py-1.5 !px-3.5 !text-xs shrink-0"
                  >
                    {{ detailPvzSearching ? 'Поиск...' : 'Найти ПВЗ' }}
                  </button>
                </div>
              </div>

              <div
                v-if="detailPvzSearched"
                class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0F1318] overflow-hidden"
              >
                <div class="px-3 py-1.5 bg-slate-50 dark:bg-[#141920] border-b border-slate-200 dark:border-slate-700 flex items-center justify-between text-[11px] text-slate-500">
                  <span>Найдено по запросу «{{ lastDetailPvzQuery }}»: {{ detailPvzList.length }}</span>
                  <button type="button" @click="detailPvzSearched = false" class="hover:text-slate-800 dark:hover:text-white">
                    Скрыть ✕
                  </button>
                </div>
                <div v-if="detailPvzList.length === 0" class="p-3 text-xs text-slate-500 text-center">
                  Пункты выдачи по запросу не найдены.
                </div>
                <div v-else class="max-h-48 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
                  <button
                    v-for="pt in detailPvzList"
                    :key="pt.id"
                    type="button"
                    :disabled="updatingRegion"
                    @click="selectDetailPvz(pt)"
                    class="w-full px-3 py-2 text-left text-xs hover:bg-indigo-50/70 dark:hover:bg-slate-800 flex items-center justify-between gap-2 transition-colors"
                    :class="product.pvz_label === pt.address ? 'bg-indigo-50 dark:bg-slate-800/80 font-semibold' : ''"
                  >
                    <span class="truncate text-slate-900 dark:text-white">📍 {{ pt.address }}</span>
                    <span class="text-[11px] text-slate-400 shrink-0">
                      {{ pt.work_time ? pt.work_time.split(',')[0] : '' }}
                      <span v-if="pt.rating" class="text-amber-500 ml-1">★ {{ pt.rating }}</span>
                    </span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="border-b border-slate-200 dark:border-slate-800 flex items-center gap-2 overflow-x-auto text-sm font-medium">
        <button
          v-for="t in productTabs"
          :key="t.id"
          @click="activeTab = t.id"
          :class="activeTab === t.id ? 'border-b-2 border-indigo-600 text-indigo-600 dark:text-indigo-400 font-semibold' : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'"
          class="px-4 py-3 whitespace-nowrap transition-all"
        >
          {{ t.label }}
        </button>
      </div>

      <div v-if="activeTab === 'overview'" class="space-y-6">
        <div v-if="analytics" class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          <div class="saas-card p-4">
            <div class="text-xs text-slate-500">Минимальная цена</div>
            <div class="text-lg font-bold text-emerald-600 dark:text-emerald-400 mt-1">{{ formatRub(analytics.min_price) }}</div>
          </div>
          <div class="saas-card p-4">
            <div class="text-xs text-slate-500">Максимальная цена</div>
            <div class="text-lg font-bold text-rose-600 dark:text-rose-400 mt-1">{{ formatRub(analytics.max_price) }}</div>
          </div>
          <div class="saas-card p-4">
            <div class="text-xs text-slate-500">Средняя цена</div>
            <div class="text-lg font-bold text-slate-900 dark:text-white mt-1">{{ formatRub(analytics.avg_price) }}</div>
          </div>
          <div class="saas-card p-4">
            <div class="text-xs text-slate-500">Медианная цена</div>
            <div class="text-lg font-bold text-indigo-600 dark:text-indigo-400 mt-1">{{ formatRub(analytics.median_price) }}</div>
          </div>
          <div class="saas-card p-4 col-span-2 sm:col-span-1">
            <div class="text-xs text-slate-500">Разброс (волатильность)</div>
            <div class="text-lg font-bold text-slate-900 dark:text-white mt-1">±{{ formatRub(analytics.std_deviation) }}</div>
          </div>
        </div>

        <div class="saas-card p-6 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 class="text-base font-bold text-slate-900 dark:text-white">Динамика цены за {{ periodDays }} дней</h2>
              <p class="text-xs text-slate-500">Точек наблюдения: {{ historyPoints.length }}</p>
            </div>
          </div>

          <PriceChart
            :history-points="historyPoints"
            :forecast-points="[]"
            :median-price="analytics?.median_price"
            :target-price="product.target_price ? Number(product.target_price) : null"
          />
        </div>
      </div>

      <div v-if="activeTab === 'forecast'" class="saas-card p-6 space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">Прогноз цены на ближайшие 7 дней</h2>
            <p class="text-xs text-slate-500 mt-0.5">
              Математическая трендовая модель на основе накопленной истории цен и волатильности
            </p>
          </div>
          <button @click="loadForecast" :disabled="loadingForecast" class="btn-primary !text-xs">
            {{ loadingForecast ? 'Расчет...' : 'Рассчитать прогноз' }}
          </button>
        </div>

        <div v-if="forecastError" class="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-200">
          {{ forecastError }}
          <router-link v-if="!auth.isPremium" to="/app/billing" class="font-semibold underline ml-2">
            Перейти на тариф PRO →
          </router-link>
        </div>

        <template v-if="forecast">
          <div class="p-4 rounded-xl bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div class="text-xs text-slate-500">Рекомендация системы:</div>
              <div class="text-base font-bold text-indigo-600 dark:text-indigo-400 mt-0.5">
                {{ forecast.recommendation_label }}
              </div>
            </div>
            <div class="text-xs text-slate-600 dark:text-slate-300">
              Среднесуточный тренд: <strong>{{ forecast.trend_slope_per_day_rub > 0 ? '+' : '' }}{{ formatRub(forecast.trend_slope_per_day_rub) }}/день</strong>
            </div>
          </div>

          <PriceChart
            :history-points="historyPoints"
            :forecast-points="forecast.forecast_points"
            :median-price="analytics?.median_price"
            :target-price="product.target_price ? Number(product.target_price) : null"
          />

          <div class="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 pt-2">
            <div
              v-for="fp in forecast.forecast_points"
              :key="fp.day_offset"
              class="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/70 dark:border-slate-700 text-xs"
            >
              <div class="text-slate-400">{{ fp.forecast_date }}</div>
              <div class="font-bold text-sm text-slate-900 dark:text-white mt-1">{{ formatRub(fp.predicted_price) }}</div>
              <div class="text-[10px] text-slate-400 mt-0.5">
                {{ formatRub(fp.lower_bound) }} – {{ formatRub(fp.upper_bound) }}
              </div>
            </div>
          </div>
        </template>
      </div>

      <div v-if="activeTab === 'ai'" class="saas-card p-6 space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">Анализ отзывов покупателей</h2>
            <p class="text-xs text-slate-500 mt-0.5">
              Автоматическое выделение главных плюсов, минусов и общего вывода по реальным отзывам о товаре
            </p>
          </div>
          <button
            @click="generateAiSummary(!!aiSummary)"
            :disabled="loadingAi"
            class="btn-primary !text-xs"
          >
            {{ loadingAi ? 'Анализируем отзывы...' : (aiSummary ? 'Обновить анализ' : 'Сформировать отчет по отзывам') }}
          </button>
        </div>

        <div v-if="aiError" class="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-xs text-rose-600 dark:text-rose-300">
          {{ aiError }}
        </div>

        <div v-if="!aiSummary && !loadingAi && !aiError" class="p-10 text-center text-sm text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-xl">
          Нажмите кнопку «Сформировать отчет по отзывам», чтобы загрузить отзывы покупателей с маркетплейса и получить сводку.
        </div>

        <div v-if="aiSummary" class="space-y-5">
          <div class="flex flex-wrap items-center justify-between gap-3 p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 text-xs">
            <span>Обработано отзывов: <strong>{{ aiSummary.reviews_analyzed_count }}</strong></span>
            <span class="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300 font-semibold">
              Индекс одобрения: {{ aiSummary.sentiment_score }} из 100
            </span>
          </div>

          <div class="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div class="p-4 rounded-xl bg-emerald-50/60 dark:bg-emerald-950/30 border border-emerald-200/70 dark:border-emerald-900/60 space-y-2">
              <div class="font-semibold text-emerald-700 dark:text-emerald-400 text-sm">Достоинства товара</div>
              <ul class="space-y-1.5 list-disc list-inside text-slate-700 dark:text-slate-200">
                <li v-for="(pro, i) in aiSummary.pros_list" :key="'pro-' + i">{{ pro }}</li>
              </ul>
            </div>

            <div class="p-4 rounded-xl bg-rose-50/60 dark:bg-rose-950/30 border border-rose-200/70 dark:border-rose-900/60 space-y-2">
              <div class="font-semibold text-rose-700 dark:text-rose-400 text-sm">На что обратить внимание</div>
              <ul class="space-y-1.5 list-disc list-inside text-slate-700 dark:text-slate-200">
                <li v-for="(con, i) in aiSummary.cons_list" :key="'con-' + i">{{ con }}</li>
              </ul>
            </div>
          </div>

          <div class="p-4 rounded-xl bg-slate-900 text-slate-100 text-xs leading-relaxed">
            <div class="text-[11px] uppercase tracking-wider text-indigo-400 font-semibold mb-1">Итоговое резюме</div>
            <p>{{ aiSummary.verdict }}</p>
          </div>
        </div>
      </div>

      <div v-if="activeTab === 'alternatives'" class="saas-card p-6 space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 class="text-lg font-bold text-slate-900 dark:text-white">Подборка аналогов в категории</h2>
            <p class="text-xs text-slate-500 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
              <span>Похожие товары на маркетплейсе, отсортированные по индексу выгоды (0–100) с учетом цены, рейтинга и отзывов.</span>
              <router-link
                to="/app/guide#benefit-index"
                class="text-indigo-600 dark:text-indigo-400 hover:underline font-semibold inline-flex items-center gap-1"
              >
                Как считается индекс? Справочник ↗
              </router-link>
            </p>
          </div>
          <button @click="loadAlternatives" :disabled="loadingAlt" class="btn-secondary !text-xs">
            {{ loadingAlt ? 'Поиск...' : 'Обновить подборку' }}
          </button>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-800 text-xs">
          <div class="flex items-center gap-2 truncate">
            <span class="text-indigo-600 dark:text-indigo-400 font-semibold">📍 ПВЗ доставки:</span>
            <span class="font-medium text-slate-800 dark:text-slate-200 truncate">
              {{ altPvzLabel || product.pvz_label || `${product.delivery_country || ''}, ${product.delivery_city || ''}` || 'Пункт выдачи заказа' }}
            </span>
          </div>
          <span class="text-[11px] text-slate-400 shrink-0">
            Цены всех аналогов приведены к данному ПВЗ
          </span>
        </div>

        <div v-if="altError" class="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 text-xs text-amber-800 dark:text-amber-200">
          {{ altError }}
        </div>

        <div v-else-if="alternatives.length === 0" class="p-10 text-center text-sm text-slate-400 border border-dashed border-slate-200 dark:border-slate-800 rounded-xl">
          {{ altMessage || 'В этой категории пока нет других отслеживаемых товаров с лучшим соотношением цена/качество.' }}
        </div>

        <div v-else class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div
            v-for="cand in alternatives"
            :key="cand.candidate_id || cand.article"
            class="p-4 rounded-xl border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-4 hover:border-indigo-300 dark:hover:border-indigo-800 transition-colors"
          >
            <div class="flex items-center gap-3 min-w-0 flex-1">
              <img
                v-if="cand.image_url"
                :src="cand.image_url"
                :alt="cand.title"
                @error="onImgError"
                class="w-14 h-18 sm:w-16 sm:h-20 object-cover rounded-xl border border-slate-200 dark:border-slate-800 bg-white shrink-0"
              />
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2 text-xs text-slate-400 mb-1">
                  <span class="uppercase font-semibold text-indigo-600">{{ cand.marketplace_code }}</span>
                  <span>#{{ cand.article }}</span>
                  <span v-if="cand.brand" class="font-medium text-slate-600 dark:text-slate-300">• {{ cand.brand }}</span>
                  <span>• ★ {{ cand.rating }} ({{ cand.reviews_count }})</span>
                </div>
                <router-link
                  v-if="cand.candidate_id || cand.product_id"
                  :to="`/app/product/${cand.candidate_id || cand.product_id}`"
                  class="font-semibold text-sm text-slate-900 dark:text-white hover:text-indigo-600 block truncate"
                >
                  {{ cand.title }}
                </router-link>
                <a
                  v-else
                  :href="cand.url"
                  target="_blank"
                  rel="noopener"
                  class="font-semibold text-sm text-slate-900 dark:text-white hover:text-indigo-600 block truncate"
                >
                  {{ cand.title }} ↗
                </a>
                <div class="flex flex-wrap items-center gap-2 mt-1.5 text-xs">
                  <span
                    class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md font-semibold text-[11px]"
                    :class="getBenefitBadgeClass(cand.candidate_value_score ?? cand.benefit_index)"
                    title="Шкала 0–100: ≥70 Отличная выгода, 55–69 Выгоднее, 40–54 Сопоставимо, <40 Низкая выгода"
                  >
                    Индекс выгоды: {{ cand.candidate_value_score ?? cand.benefit_index }}/100
                    <span v-if="cand.benefit_label" class="font-normal opacity-90">· {{ cand.benefit_label }}</span>
                  </span>
                  <span v-if="cand.pvz_label || product.pvz_label" class="text-[11px] text-slate-400 truncate max-w-[200px]" :title="cand.pvz_label || product.pvz_label">
                    📍 {{ cand.pvz_label || product.pvz_label }}
                  </span>
                </div>
              </div>
            </div>

            <div class="text-right shrink-0">
              <div class="text-base font-bold text-slate-900 dark:text-white">
                {{ formatRub(cand.current_price, cand, 'current') }}
                <span v-if="cand.original_price && cand.original_price > cand.current_price" class="text-xs text-slate-400 line-through font-normal ml-1">
                  {{ formatRub(cand.original_price, cand, 'original') }}
                </span>
              </div>
              <div v-if="cand.wallet_price" class="text-[11px] text-purple-600 dark:text-purple-400 font-medium">
                Кошелек: {{ formatRub(cand.wallet_price, cand, 'wallet') }}
              </div>
              <div
                v-if="getAnalogPriceDiff(cand).direction === 'cheaper'"
                class="text-xs text-emerald-600 dark:text-emerald-400 font-medium"
              >
                Дешевле на {{ getAnalogPriceDiff(cand).formatted }}
                <span v-if="getAnalogPriceDiff(cand).pct !== null"> ({{ getAnalogPriceDiff(cand).pct }}%)</span>
              </div>
              <div
                v-else-if="getAnalogPriceDiff(cand).direction === 'pricier'"
                class="text-xs text-rose-600 dark:text-rose-400 font-medium"
              >
                Дороже на {{ getAnalogPriceDiff(cand).formatted }}
                <span v-if="getAnalogPriceDiff(cand).pct !== null"> (+{{ Math.abs(getAnalogPriceDiff(cand).pct) }}%)</span>
              </div>
              <div
                v-else-if="getAnalogPriceDiff(cand).direction === 'same'"
                class="text-xs text-slate-400 font-medium"
              >
                Та же цена
              </div>
              <span
                v-if="cand.is_tracked_by_me"
                class="mt-2 inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60 font-semibold"
              >
                ✓ Отслеживается
              </span>
              <button
                v-else
                @click="trackAnalogProduct(cand)"
                :disabled="trackingAnalogArt === cand.article"
                class="mt-2 text-[11px] px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100 font-medium transition-colors"
              >
                {{ trackingAnalogArt === cand.article ? 'Добавление...' : '+ Отслеживать' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <div v-if="activeTab === 'export'" class="saas-card p-6 space-y-5">
        <div>
          <h2 class="text-lg font-bold text-slate-900 dark:text-white">Экспорт истории цен и аналитики</h2>
          <p class="text-xs text-slate-500 mt-0.5">
            Скачайте полный отчет с историей котировок, расчетной медианой и экстремумами за выбранный период ({{ periodDays }} дней, валюта: <strong>{{ currency }}</strong>)
          </p>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <button @click="downloadExport('csv')" class="saas-card p-5 text-left hover:border-indigo-500 transition-all">
            <div class="font-bold text-sm text-slate-900 dark:text-white">Таблица CSV (Excel)</div>
            <p class="text-xs text-slate-500 mt-1">Удобно для построения собственных таблиц и сводных графиков</p>
          </button>

          <button @click="downloadExport('json')" class="saas-card p-5 text-left hover:border-indigo-500 transition-all">
            <div class="font-bold text-sm text-slate-900 dark:text-white">Структурированный JSON</div>
            <p class="text-xs text-slate-500 mt-1">Машиночитаемый формат со всеми метаданными и точками цен</p>
          </button>

          <button @click="downloadExport('pdf')" class="saas-card p-5 text-left hover:border-indigo-500 transition-all">
            <div class="font-bold text-sm text-slate-900 dark:text-white">Печатный отчет PDF</div>
            <p class="text-xs text-slate-500 mt-1">Готовый документ с ключевыми показателями по товару</p>
          </button>
        </div>

        <div v-if="exportError" class="text-xs text-rose-600 dark:text-rose-400">
          {{ exportError }}
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { useCurrency } from '../composables/useCurrency'
const { currency, CURRENCIES, formatPrice: formatRub } = useCurrency()
import { onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api/client'
import PriceChart from '../components/PriceChart.vue'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import {
  FIELD_LIMITS,
  validateCustomNote,
  validatePvzQuery,
  extractApiError,
} from '../utils/validation'

const route = useRoute()
const auth = useAuthStore()
const toast = useToast()

const productTabs = [
  { id: 'overview', label: 'Обзор и график цен' },
  { id: 'forecast', label: 'Прогноз на 7 дней' },
  { id: 'ai', label: 'Отзывы и ИИ-выжимка' },
  { id: 'alternatives', label: 'Выгодные аналоги' },
  { id: 'export', label: 'Экспорт данных' },
]
const activeTab = ref('overview')

const periodDays = ref(30)
const loading = ref(true)
const product = ref(null)
const analytics = ref(null)
const historyPoints = ref([])

const selectedRegion = ref('by_minsk')
const overridePvz = ref(null)
const updatingRegion = ref(false)
const detailPvzList = ref([])
const detailPvzSearch = ref('')
const lastDetailPvzQuery = ref('')
const detailPvzSearching = ref(false)
const detailPvzSearched = ref(false)
const regionsList = ref([
  { code: 'by_minsk', country: 'Беларусь', city: 'Минск' },
  { code: 'by_brest', country: 'Беларусь', city: 'Брест' },
  { code: 'by_grodno', country: 'Беларусь', city: 'Гродно' },
  { code: 'by_gomel', country: 'Беларусь', city: 'Гомель' },
  { code: 'by_vitebsk', country: 'Беларусь', city: 'Витебск' },
  { code: 'by_mogilev', country: 'Беларусь', city: 'Могилёв' },
  { code: 'ru_moscow', country: 'Россия', city: 'Москва' },
  { code: 'ru_spb', country: 'Россия', city: 'Санкт-Петербург' },
  { code: 'ru_kazan', country: 'Россия', city: 'Казань' },
  { code: 'ru_ekb', country: 'Россия', city: 'Екатеринбург' },
  { code: 'ru_novosibirsk', country: 'Россия', city: 'Новосибирск' },
  { code: 'ru_krasnodar', country: 'Россия', city: 'Краснодар' },
  { code: 'kz_almaty', country: 'Казахстан', city: 'Алматы' },
  { code: 'kz_astana', country: 'Казахстан', city: 'Астана' },
])

const loadingForecast = ref(false)
const forecast = ref(null)
const forecastError = ref('')

const loadingAi = ref(false)
const aiSummary = ref(null)
const aiError = ref('')

const loadingAlt = ref(false)
const alternatives = ref([])
const altMessage = ref('')
const altError = ref('')
const altPvzLabel = ref('')
const trackingAnalogArt = ref('')
const trackingMainProduct = ref(false)

const noteExpanded = ref(false)
const editingNote = ref(false)
const noteDraft = ref('')
const noteError = ref('')
const savingNote = ref(false)

const exportError = ref('')

const onImgError = (e) => {
  e.target.src = 'https://placehold.co/300x360/e2e8f0/475569?text=Product'
}

const getBenefitBadgeClass = (score) => {
  const s = Number(score ?? 0)
  if (s >= 70) return 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-200/70 dark:border-emerald-800/60'
  if (s >= 55) return 'bg-teal-50 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60'
  if (s >= 40) return 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 border border-slate-200 dark:border-slate-700'
  return 'bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200/70 dark:border-rose-800/60'
}

const getAnalogPriceDiff = (cand) => {
  if (!cand || !product.value) {
    return { direction: 'none', formatted: '', pct: null }
  }
  const code = currency.value
  const cfg = CURRENCIES[code] || CURRENCIES.RUB
  const maxDigits = cfg.digits ?? (cfg.code === 'RUB' || cfg.code === 'KZT' ? 0 : 2)

  const prodExact = product.value?.currency_prices?.[code]?.current
  const candExact = cand?.currency_prices?.[code]?.current

  let diffLocal = null
  let pct = cand.price_diff_pct ?? null

  if (prodExact > 0 && candExact > 0) {
    diffLocal = Number(candExact) - Number(prodExact)
    if (pct === null || pct === undefined) {
      pct = Number(((diffLocal / Number(prodExact)) * 100).toFixed(1))
    }
  } else if (cand.price_diff_rub !== undefined && cand.price_diff_rub !== null) {
    diffLocal = Number(cand.price_diff_rub) * cfg.rate
  } else if (product.value.current_price > 0 && cand.current_price > 0) {
    diffLocal = (Number(cand.current_price) - Number(product.value.current_price)) * cfg.rate
  }

  if (diffLocal === null || Number.isNaN(diffLocal)) {
    return { direction: 'none', formatted: '', pct: null }
  }

  const absVal = Math.abs(diffLocal)
  if (absVal < (maxDigits === 2 ? 0.01 : 1)) {
    return { direction: 'same', formatted: '', pct: 0 }
  }

  const formatted = `${absVal.toLocaleString('ru-RU', {
    minimumFractionDigits: maxDigits === 2 && cfg.code !== 'RUB' ? 2 : 0,
    maximumFractionDigits: maxDigits,
  })} ${cfg.symbol}`

  return {
    direction: diffLocal < 0 ? 'cheaper' : 'pricier',
    formatted,
    pct: pct !== null && pct !== undefined ? Number(pct) : null,
  }
}

const searchDetailPvzList = async () => {
  const q = detailPvzSearch.value.trim()
  const errText = validatePvzQuery(q)
  if (errText) {
    toast.error(errText)
    return
  }
  detailPvzSearching.value = true
  lastDetailPvzQuery.value = q
  try {
    const res = await api.get('/products/pvz', {
      params: {
        region_code: selectedRegion.value,
        q,
        limit: 40,
      },
    })
    detailPvzList.value = Array.isArray(res.data) ? res.data : []
    detailPvzSearched.value = true
  } catch (e) {
    detailPvzList.value = []
    detailPvzSearched.value = true
    toast.error(extractApiError(e, 'Не удалось выполнить поиск ПВЗ'))
  } finally {
    detailPvzSearching.value = false
  }
}

const loadCoreData = async () => {
  const pid = route.params.id
  loading.value = true
  forecast.value = null
  forecastError.value = ''
  aiSummary.value = null
  aiError.value = ''
  alternatives.value = []
  altMessage.value = ''
  altError.value = ''
  try {
    const pvzParams = overridePvz.value
      ? {
          region_code: overridePvz.value.region_code,
          custom_dest: overridePvz.value.custom_dest ?? undefined,
          pvz_address: overridePvz.value.pvz_address || undefined,
        }
      : {}
    const [detailRes, basicRes, histRes, regRes] = await Promise.all([
      api.get(`/products/${pid}/detail`, { params: pvzParams }),
      api.get(`/analytics/${pid}/basic`, { params: { days: periodDays.value, ...pvzParams } }),
      api.get(`/analytics/${pid}/history`, { params: { days: periodDays.value } }),
      api.get('/products/regions').catch(() => ({ data: [] })),
    ])
    if (String(route.params.id) !== String(pid)) return
    if (Array.isArray(regRes.data) && regRes.data.length > 0) {
      regionsList.value = regRes.data
    }
    product.value = detailRes.data
    selectedRegion.value = detailRes.data.region_code || 'by_minsk'
    editingNote.value = false
    noteExpanded.value = false
    noteError.value = ''
    analytics.value = basicRes.data
    historyPoints.value = histRes.data.points
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось загрузить карточку товара'))
  } finally {
    if (String(route.params.id) === String(pid)) {
      loading.value = false
    }
  }
}

const onDetailRegionSelectChange = async () => {
  detailPvzSearch.value = ''
  detailPvzList.value = []
  detailPvzSearched.value = false
  await applyRegionOrPvzUpdate(selectedRegion.value, null, null)
}

const selectDetailPvz = async (chosen) => {
  if (!chosen) return
  detailPvzSearched.value = false
  await applyRegionOrPvzUpdate(selectedRegion.value, chosen.dest, chosen.address)
}

const applyRegionOrPvzUpdate = async (regCode, customDest, pvzAddress) => {
  if (!product.value) return
  updatingRegion.value = true
  try {
    overridePvz.value = {
      region_code: regCode,
      custom_dest: customDest ?? null,
      pvz_address: pvzAddress || null,
    }
    await api.post(`/products/${product.value.id}/region`, {
      region_code: regCode,
      custom_dest: customDest || undefined,
      pvz_address: pvzAddress || undefined,
    })
    await loadCoreData()
    if (product.value?.status === 'unavailable') {
      toast.warning('Товар удалён с Wildberries — цена недоступна')
    } else if (!product.value?.in_stock || !product.value?.current_price) {
      toast.info('Товара нет в наличии на выбранном ПВЗ')
    } else {
      toast.success('Цена пересчитана для выбранного ПВЗ')
    }
    if (activeTab.value === 'alternatives') {
      await loadAlternatives()
    } else {
      alternatives.value = []
    }
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось обновить цену для выбранного ПВЗ'))
  } finally {
    updatingRegion.value = false
  }
}

const changePeriod = async (days) => {
  periodDays.value = days
  const pid = route.params.id
  const pvzParams = overridePvz.value
    ? {
        region_code: overridePvz.value.region_code,
        custom_dest: overridePvz.value.custom_dest ?? undefined,
        pvz_address: overridePvz.value.pvz_address || undefined,
      }
    : {}
  const [basicRes, histRes] = await Promise.all([
    api.get(`/analytics/${pid}/basic`, { params: { days, ...pvzParams } }),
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
  const requestedPid = String(route.params.id)
  aiError.value = ''
  loadingAi.value = true
  try {
    const res = await api.post(`/analytics/${requestedPid}/ai-reviews`, null, {
      params: { force_refresh: forceRefresh },
    })
    if (String(route.params.id) === requestedPid) {
      aiSummary.value = res.data
    }
  } catch (err) {
    if (String(route.params.id) === requestedPid) {
      aiError.value = err.response?.data?.detail || 'Не удалось проанализировать отзывы'
    }
  } finally {
    if (String(route.params.id) === requestedPid) {
      loadingAi.value = false
    }
  }
}

const loadAlternatives = async () => {
  altError.value = ''
  loadingAlt.value = true
  try {
    const res = await api.get(`/analytics/${route.params.id}/alternatives`, {
      params: overridePvz.value
        ? {
            region_code: overridePvz.value.region_code,
            custom_dest: overridePvz.value.custom_dest ?? undefined,
            pvz_address: overridePvz.value.pvz_address || undefined,
          }
        : {},
    })
    alternatives.value = Array.isArray(res.data.alternatives) ? res.data.alternatives : []
    altMessage.value = res.data.message || ''
    altPvzLabel.value = res.data.pvz_label || product.value?.pvz_label || ''
  } catch (err) {
    if (err.response?.status === 403) {
      altError.value = err.response?.data?.detail || 'Поиск аналогов доступен на тарифе PRO'
    } else {
      altError.value = err.response?.data?.detail || 'Не удалось загрузить аналоги (таймаут шлюза Wildberries). Нажмите «Обновить».'
    }
  } finally {
    loadingAlt.value = false
  }
}

const isLongNote = (text) => {
  const s = String(text || '')
  return s.length > 120 || s.includes('\n')
}

const startEditNote = () => {
  noteDraft.value = product.value?.custom_note || ''
  noteError.value = ''
  editingNote.value = true
}

const cancelEditNote = () => {
  editingNote.value = false
  noteError.value = ''
}

const saveProductNote = async () => {
  if (!product.value) return
  const errText = validateCustomNote(noteDraft.value)
  if (errText) {
    noteError.value = errText
    toast.error(errText)
    return
  }
  savingNote.value = true
  try {
    const cleanNote = noteDraft.value.trim()
    await api.patch(`/products/tracked/${product.value.id}`, {
      custom_note: cleanNote,
    })
    product.value = { ...product.value, custom_note: cleanNote || null }
    editingNote.value = false
    toast.success('Заметка к товару сохранена')
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось сохранить заметку'))
  } finally {
    savingNote.value = false
  }
}

const trackCurrentProduct = async () => {
  if (!product.value) return
  trackingMainProduct.value = true
  try {
    const { data } = await api.post('/products/track', {
      marketplace_code: product.value.marketplace_code || 'wb',
      article: product.value.article,
      region_code: selectedRegion.value || product.value.region_code || 'by_minsk',
      custom_dest: product.value.wb_dest !== undefined ? product.value.wb_dest : undefined,
      pvz_address: product.value.pvz_label || undefined,
    })
    product.value = {
      ...product.value,
      tracking_active: true,
      tracking_id: data.tracking_id,
      target_price: data.target_price,
    }
    await auth.fetchMe()
    toast.success(`Товар «${product.value.title}» добавлен в отслеживание`)
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось добавить товар в отслеживание'))
  } finally {
    trackingMainProduct.value = false
  }
}

const trackAnalogProduct = async (cand) => {
  if (!cand || !cand.article) return
  trackingAnalogArt.value = cand.article
  try {
    const reg = cand.region_code || selectedRegion.value || product.value?.region_code || 'by_minsk'
    const dest = cand.wb_dest !== undefined ? cand.wb_dest : product.value?.wb_dest
    const addr = cand.pvz_label || product.value?.pvz_label
    const { data } = await api.post('/products/track', {
      marketplace_code: cand.marketplace_code || 'wb',
      article: cand.article,
      region_code: reg,
      custom_dest: dest !== undefined ? dest : undefined,
      pvz_address: addr || undefined,
    })
    cand.is_tracked_by_me = true
    if (data?.product_id) {
      cand.product_id = data.product_id
      cand.candidate_id = data.product_id
    }
    await auth.fetchMe()
    toast.success(`Аналог «${cand.title}» добавлен в отслеживание`)
  } catch (err) {
    const msg = extractApiError(err, 'Не удалось добавить аналог в отслеживание')
    altError.value = msg
    toast.error(msg)
  } finally {
    trackingAnalogArt.value = ''
  }
}

const downloadExport = async (fmt) => {
  exportError.value = ''
  try {
    const cur = currency.value || 'RUB'
    const res = await api.get(`/analytics/${route.params.id}/export`, {
      params: { days: periodDays.value, fmt, currency: cur },
      responseType: 'blob',
    })
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `pulseprice_${product.value.article}_${periodDays.value}d_${cur.toLowerCase()}.${fmt}`)
    document.body.appendChild(link)
    link.click()
    link.remove()
  } catch (err) {
    const msg = extractApiError(err, 'Экспорт данных доступен на тарифе PRO.')
    exportError.value = msg
    toast.error(msg)
  }
}

watch(activeTab, (tab) => {
  if (tab === 'forecast' && !forecast.value) loadForecast()
  if (tab === 'alternatives' && !alternatives.value.length) loadAlternatives()
})

watch(() => route.params.id, async () => {
  if (route.params.id) {
    overridePvz.value = null
    await loadCoreData()
    if (activeTab.value === 'forecast') loadForecast()
    if (activeTab.value === 'alternatives') loadAlternatives()
  }
})

onMounted(() => {
  if (route.query.tab && productTabs.some((t) => t.id === route.query.tab)) {
    activeTab.value = String(route.query.tab)
  }
  loadCoreData()
})
</script>
