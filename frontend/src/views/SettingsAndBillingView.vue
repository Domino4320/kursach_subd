<template>
  <div class="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
    <!-- Заголовок -->
    <div>
      <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 dark:text-white tracking-tight">
        Настройки профиля и интеграций
      </h1>
      <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
        Подключите уведомления в Telegram, настройте внешний Webhook и управляйте параметрами аккаунта
      </p>
    </div>

    <!-- Уведомления -->
    <div v-if="msg" class="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800/60 text-emerald-700 dark:text-emerald-300 text-sm flex items-center justify-between">
      <span>{{ msg }}</span>
      <button @click="msg = ''" class="text-xs underline ml-4">Закрыть</button>
    </div>
    <div v-if="err" class="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800/60 text-rose-700 dark:text-rose-300 text-sm flex items-center justify-between">
      <span>{{ err }}</span>
      <button @click="err = ''" class="text-xs underline ml-4">Закрыть</button>
    </div>

    <!-- Карточка профиля -->
    <div class="saas-card p-6">
      <h2 class="text-lg font-semibold text-slate-900 dark:text-white mb-4">Личные данные</h2>
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
          <div class="text-xs text-slate-500 dark:text-slate-400">Электронная почта</div>
          <div class="mt-1 font-semibold text-slate-900 dark:text-white truncate">{{ auth.user?.email }}</div>
          <div class="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
            <svg class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
            </svg>
            Почта подтверждена
          </div>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
          <div class="text-xs text-slate-500 dark:text-slate-400">Имя пользователя</div>
          <div class="mt-1 font-semibold text-slate-900 dark:text-white">{{ auth.user?.full_name || 'Не указано' }}</div>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
          <div class="text-xs text-slate-500 dark:text-slate-400">Текущий тариф</div>
          <div class="mt-1 font-semibold text-indigo-600 dark:text-indigo-400">
            {{ auth.user?.role?.name || 'Базовый (Free)' }}
          </div>
          <router-link to="/app/billing" class="mt-1 inline-block text-xs text-slate-500 hover:text-indigo-600 dark:hover:text-indigo-400 underline">
            Управление подпиской →
          </router-link>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
          <div class="text-xs text-slate-500 dark:text-slate-400">Тема оформления</div>
          <div class="mt-2 flex items-center gap-2">
            <button
              @click="auth.toggleTheme()"
              class="btn-secondary text-xs py-1.5 px-3 w-full justify-center"
            >
              {{ auth.theme === 'dark' ? '🌙 Тёмная тема' : '☀️ Светлая тема' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Настройки ПВЗ для Wildberries -->
    <div class="saas-card p-6 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Пункт выдачи заказов (ПВЗ) Wildberries</h2>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Настройте свой город и конкретный адрес ПВЗ Wildberries — этот адрес используется для точного расчёта цен при добавлении новых товаров.
          </p>
        </div>
        <button
          type="button"
          @click="savePvzSettings"
          :disabled="savingPvz"
          class="btn-primary text-xs py-2 px-4 shrink-0"
        >
          {{ savingPvz ? 'Сохранение...' : 'Сохранить ПВЗ' }}
        </button>
      </div>

      <div class="grid grid-cols-1 gap-6">
        <div
          v-for="mp in ['wb']"
          :key="mp"
          class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800 space-y-4"
        >
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span
                class="px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wide bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/25"
              >
                Wildberries
              </span>
              <span class="text-xs text-slate-500 dark:text-slate-400">
                ПВЗ по умолчанию
              </span>
            </div>
            <button
              v-if="pvzForms[mp].pvz_address"
              type="button"
              @click="clearPvz(mp)"
              class="text-xs text-slate-400 hover:text-rose-500 font-medium"
              title="Сбросить до стандартного ПВЗ города"
            >
              Сбросить ✕
            </button>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Страна и город
            </label>
            <select
              v-model="pvzForms[mp].region_code"
              @change="onPvzRegionChange(mp)"
              class="input-field !py-2 !text-xs"
            >
              <option v-for="reg in regionsList" :key="reg.code" :value="reg.code">
                {{ reg.country }} — {{ reg.city }}
              </option>
            </select>
          </div>

          <div class="space-y-2">
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Поиск конкретного адреса ПВЗ
            </label>
            <div class="flex gap-2">
              <input
                v-model="pvzSearch[mp].query"
                @keydown.enter.prevent="searchPvzFor(mp)"
                type="text"
                placeholder="Улица или номер дома (напр. Притыцкого)..."
                class="input-field !py-2 !text-xs flex-1"
              />
              <button
                type="button"
                @click="searchPvzFor(mp)"
                :disabled="pvzSearch[mp].loading"
                class="btn-secondary !py-2 !px-3.5 !text-xs shrink-0"
              >
                {{ pvzSearch[mp].loading ? 'Поиск...' : 'Найти' }}
              </button>
            </div>
          </div>

          <div
            v-if="pvzSearch[mp].searched"
            class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden"
          >
            <div class="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700 flex items-center justify-between text-[11px] text-slate-500">
              <span>Найдено: {{ pvzSearch[mp].results.length }}</span>
              <button type="button" @click="pvzSearch[mp].searched = false" class="hover:text-slate-800 dark:hover:text-white">
                Скрыть ✕
              </button>
            </div>
            <div v-if="pvzSearch[mp].results.length === 0" class="p-3 text-xs text-slate-500 text-center">
              Ничего не найдено. Попробуйте другую улицу.
            </div>
            <div v-else class="max-h-44 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
              <button
                v-for="pt in pvzSearch[mp].results"
                :key="pt.id"
                type="button"
                @click="selectPvzFor(mp, pt)"
                class="w-full px-3 py-2 text-left text-xs hover:bg-indigo-50 dark:hover:bg-indigo-950/40 flex items-center justify-between gap-2 transition-colors"
                :class="pvzForms[mp].pvz_address === pt.address ? 'bg-indigo-50 dark:bg-indigo-950/50 font-semibold' : ''"
              >
                <span class="truncate text-slate-800 dark:text-slate-100">📍 {{ pt.address }}</span>
                <span v-if="pt.rating" class="text-[11px] text-amber-500 shrink-0">★ {{ pt.rating }}</span>
              </button>
            </div>
          </div>

          <div class="px-3 py-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs">
            <span class="text-slate-400 mr-1">Текущий ПВЗ:</span>
            <span class="font-medium text-slate-900 dark:text-white">
              📍 {{ pvzForms[mp].pvz_address || `Стандартный ПВЗ (${regionLabel(pvzForms[mp].region_code)})` }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <!-- Подключение Telegram-бота -->
    <div class="saas-card p-6 space-y-6">
      <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div class="flex items-start gap-3.5">
          <div class="w-11 h-11 rounded-2xl bg-sky-500/10 text-sky-600 dark:text-sky-400 flex items-center justify-center shrink-0">
            <svg class="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69a.2.2 0 00-.05-.18c-.06-.05-.14-.03-.21-.02-.09.02-1.49.95-4.22 2.79-.4.27-.76.41-1.08.4-.36-.01-1.04-.2-1.55-.37-.63-.2-1.12-.31-1.08-.66.02-.18.27-.36.74-.55 2.92-1.27 4.86-2.11 5.83-2.51 2.78-1.16 3.35-1.36 3.73-1.36.08 0 .27.02.39.12.1.08.13.19.14.27-.01.06.01.24 0 .38z"/>
            </svg>
          </div>
          <div>
            <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Уведомления в Telegram</h2>
            <p class="text-sm text-slate-500 dark:text-slate-400">
              Получайте мгновенные сообщения в мессенджер, как только цена выбранного товара достигнет вашей цели.
            </p>
          </div>
        </div>

        <span
          class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold shrink-0"
          :class="auth.user?.telegram_linked
            ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60'
            : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400'"
        >
          <span class="w-2 h-2 rounded-full" :class="auth.user?.telegram_linked ? 'bg-emerald-500' : 'bg-slate-400'"></span>
          {{ auth.user?.telegram_linked ? `Подключен (ID: ${auth.user.telegram_chat_id})` : 'Не подключен' }}
        </span>
      </div>

      <!-- Шаг 1: Генерация одноразового токена для бота -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6 pt-2">
        <div class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/70 dark:border-slate-800 space-y-4">
          <div class="text-sm font-semibold text-slate-900 dark:text-white">
            Способ 1: Быстрая привязка через код
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            Сгенерируйте персональный код привязки и отправьте его нашему Telegram-боту командой <code class="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-slate-800 dark:text-slate-200">/start КОД</code>.
          </p>
          <div class="flex items-center gap-3">
            <button @click="generateToken" :disabled="loadingToken" class="btn-primary text-xs py-2 px-4">
              {{ loadingToken ? 'Создание кода...' : 'Получить код привязки' }}
            </button>
          </div>

          <div v-if="tgTokenData" class="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-800/60 space-y-2">
            <div class="text-xs text-slate-500 dark:text-slate-400">Отправьте боту следующую команду:</div>
            <div class="font-mono text-xs font-bold text-indigo-600 dark:text-indigo-400 select-all break-all">
              {{ tgTokenData.command_to_send }}
            </div>
          </div>
        </div>

        <!-- Способ 2: Прямое указание Chat ID -->
        <div class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/70 dark:border-slate-800 space-y-4">
          <div class="text-sm font-semibold text-slate-900 dark:text-white">
            Способ 2: Указать Chat ID напрямую
          </div>
          <p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            Если вы уже знаете свой числовой Telegram Chat ID и открыли диалог с ботом, укажите данные ниже:
          </p>
          <form @submit.prevent="confirmTelegramDirect" class="space-y-3">
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                v-model="directChatId"
                type="text"
                required
                placeholder="Chat ID (напр. 123456789)"
                class="input-field text-xs py-2"
              />
              <input
                v-model="directUsername"
                type="text"
                placeholder="Ваш @username"
                class="input-field text-xs py-2"
              />
            </div>
            <button type="submit" class="btn-secondary text-xs py-2 px-4">
              Сохранить Chat ID
            </button>
          </form>
        </div>
      </div>
    </div>

    <!-- Настройка внешнего Webhook -->
    <div class="saas-card p-6 space-y-4">
      <div>
        <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Интеграция по Webhook</h2>
        <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Укажите URL вашего сервера, чтобы автоматически получать POST-уведомления в формате JSON при изменении цен.
        </p>
      </div>

      <form @submit.prevent="saveWebhook" class="flex flex-col sm:flex-row gap-3">
        <input
          v-model="webhookUrl"
          type="url"
          required
          placeholder="https://your-domain.com/api/price-webhook"
          class="input-field flex-1"
        />
        <button type="submit" :disabled="savingWebhook" class="btn-primary shrink-0">
          {{ savingWebhook ? 'Сохранение...' : 'Сохранить URL' }}
        </button>
      </form>
    </div>

    <!-- Настройка SMTP для отправки писем -->
    <div class="saas-card p-6 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Почтовый сервер (SMTP) для подтверждения Email</h2>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Настройки реальной отправки 6-значных кодов подтверждения при регистрации новых пользователей (Gmail / Яндекс / Mail.ru).
          </p>
        </div>
        <span
          :class="smtpConfigured ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'"
          class="px-3 py-1 rounded-full text-xs font-semibold"
        >
          {{ smtpConfigured ? `Настроен (${smtpForm.user})` : 'Не настроен' }}
        </span>
      </div>

      <form @submit.prevent="saveSmtpSettings" class="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
        <div class="sm:col-span-3">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">SMTP Хост</label>
          <input v-model="smtpForm.host" type="text" required placeholder="smtp.gmail.com" class="input-field !py-2 !text-xs" />
        </div>
        <div class="sm:col-span-2">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Порт</label>
          <input v-model.number="smtpForm.port" type="number" required placeholder="465" class="input-field !py-2 !text-xs" />
        </div>
        <div class="sm:col-span-3">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Email отправителя</label>
          <input v-model="smtpForm.user" type="email" required placeholder="you@gmail.com" class="input-field !py-2 !text-xs" />
        </div>
        <div class="sm:col-span-2">
          <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Пароль приложения</label>
          <input v-model="smtpForm.password" type="password" required placeholder="16 символов" class="input-field !py-2 !text-xs" />
        </div>
        <div class="sm:col-span-2">
          <button type="submit" :disabled="savingSmtp" class="btn-primary w-full !py-2 !text-xs">
            {{ savingSmtp ? '...' : 'Сохранить SMTP' }}
          </button>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useAuthStore } from '../stores/auth'
import api from '../api/client'

const auth = useAuthStore()

const tgTokenData = ref(null)
const loadingToken = ref(false)
const directChatId = ref('')
const directUsername = ref('')
const webhookUrl = ref('')
const savingWebhook = ref(false)
const smtpConfigured = ref(false)
const savingSmtp = ref(false)
const smtpForm = reactive({
  host: 'smtp.gmail.com',
  port: 465,
  user: '',
  password: '',
})
const msg = ref('')
const err = ref('')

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

const pvzForms = reactive({
  wb: { region_code: 'by_minsk', custom_dest: null, pvz_address: '' },
})
const pvzSearch = reactive({
  wb: { query: '', results: [], loading: false, searched: false },
})
const savingPvz = ref(false)

function regionLabel(code) {
  const r = regionsList.value.find((x) => x.code === code)
  return r ? `${r.country}, ${r.city}` : 'Минск'
}

function hydratePvzFromUser() {
  const saved = auth.user?.pvz_settings || {}
  for (const mp of ['wb']) {
    const s = saved[mp]
    if (s && s.region_code) {
      pvzForms[mp].region_code = s.region_code
      pvzForms[mp].custom_dest = s.custom_dest ?? null
      pvzForms[mp].pvz_address = s.pvz_address || ''
    } else {
      try {
        const ls = JSON.parse(localStorage.getItem(`pulseprice_pvz_${mp}`) || 'null')
        if (ls && ls.region_code) {
          pvzForms[mp].region_code = ls.region_code
          pvzForms[mp].custom_dest = ls.custom_dest ?? null
          pvzForms[mp].pvz_address = ls.pvz_address || ''
        }
      } catch (_) {}
    }
  }
}

async function searchPvzFor(mp) {
  const q = pvzSearch[mp].query.trim()
  if (!q) {
    pvzSearch[mp].results = []
    pvzSearch[mp].searched = false
    return
  }
  pvzSearch[mp].loading = true
  try {
    const { data } = await api.get('/products/pvz', {
      params: { region_code: pvzForms[mp].region_code, q, limit: 40 },
    })
    pvzSearch[mp].results = Array.isArray(data) ? data : []
    pvzSearch[mp].searched = true
  } catch {
    pvzSearch[mp].results = []
    pvzSearch[mp].searched = true
  } finally {
    pvzSearch[mp].loading = false
  }
}

function selectPvzFor(mp, pt) {
  pvzForms[mp].custom_dest = pt.dest
  pvzForms[mp].pvz_address = pt.address
  pvzSearch[mp].searched = false
}

function clearPvz(mp) {
  pvzForms[mp].custom_dest = null
  pvzForms[mp].pvz_address = ''
}

function onPvzRegionChange(mp) {
  pvzSearch[mp].query = ''
  pvzSearch[mp].results = []
  pvzSearch[mp].searched = false
  clearPvz(mp)
}

async function savePvzSettings() {
  savingPvz.value = true
  err.value = ''
  msg.value = ''
  try {
    await api.put('/auth/pvz-settings', {
      wb: { ...pvzForms.wb },
    })
    localStorage.setItem('pulseprice_pvz_wb', JSON.stringify(pvzForms.wb))
    await auth.fetchMe()
    msg.value = 'Настройки ПВЗ для Wildberries успешно сохранены!'
  } catch (e) {
    err.value = e.response?.data?.detail || 'Не удалось сохранить настройки ПВЗ'
  } finally {
    savingPvz.value = false
  }
}

async function generateToken() {
  loadingToken.value = true
  err.value = ''
  try {
    const { data } = await api.post('/auth/telegram/bind-token')
    tgTokenData.value = data
  } catch (e) {
    err.value = e.response?.data?.detail || 'Не удалось создать код привязки'
  } finally {
    loadingToken.value = false
  }
}

async function confirmTelegramDirect() {
  err.value = ''
  msg.value = ''
  try {
    if (!tgTokenData.value) {
      const { data } = await api.post('/auth/telegram/bind-token')
      tgTokenData.value = data
    }
    await api.post('/auth/telegram/confirm', {
      bind_uuid: tgTokenData.value.bind_uuid,
      telegram_chat_id: String(directChatId.value).trim(),
      telegram_username: directUsername.value.replace('@', '') || 'telegram_user',
    })
    await auth.fetchMe()
    msg.value = 'Telegram-аккаунт успешно привязан к вашему профилю!'
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка при привязке Telegram'
  }
}

async function saveWebhook() {
  savingWebhook.value = true
  err.value = ''
  msg.value = ''
  try {
    await api.post('/auth/webhook/configure', {
      webhook_url: webhookUrl.value,
      is_enabled: true,
    })
    await auth.fetchMe()
    msg.value = 'Настройки Webhook успешно сохранены!'
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка при сохранении Webhook'
  } finally {
    savingWebhook.value = false
  }
}

async function saveSmtpSettings() {
  savingSmtp.value = true
  err.value = ''
  msg.value = ''
  try {
    const { data } = await api.post('/auth/smtp-config', {
      host: smtpForm.host,
      port: smtpForm.port,
      user: smtpForm.user,
      password: smtpForm.password,
      from_name: 'PulsePrice',
    })
    smtpConfigured.value = data.configured
    msg.value = `SMTP-сервер (${data.host}) успешно сохранен для отправки писем подтверждения!`
  } catch (e) {
    err.value = e.response?.data?.detail || 'Ошибка при сохранении настроек SMTP'
  } finally {
    savingSmtp.value = false
  }
}

onMounted(async () => {
  await auth.fetchMe()
  hydratePvzFromUser()
  webhookUrl.value = auth.user?.webhook_url || ''
  if (auth.user?.telegram_chat_id) {
    directChatId.value = auth.user.telegram_chat_id
  }
  try {
    const { data } = await api.get('/products/regions')
    if (Array.isArray(data) && data.length > 0) {
      regionsList.value = data
    }
  } catch (_) {}
  try {
    const { data } = await api.get('/auth/smtp-status')
    smtpConfigured.value = data.configured
    if (data.host) smtpForm.host = data.host
    if (data.port) smtpForm.port = data.port
    if (data.user) smtpForm.user = data.user
  } catch (_) {}
})
</script>
