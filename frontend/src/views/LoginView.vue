<template>
  <div class="min-h-[calc(100vh-6rem)] flex items-center justify-center px-4 py-10">
    <div class="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-12 terminal-card overflow-hidden">
      <!-- Левая техническая колонка -->
      <div class="lg:col-span-5 bg-ink text-paper-card p-8 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-ink">
        <div>
          <div class="inline-block px-2 py-1 bg-signal-orange text-white font-mono text-[11px] font-bold uppercase mb-4">
            КУРСОВОЙ ПРОЕКТ ПО СУБД // UC-01 & UC-02
          </div>
          <h1 class="font-sans text-2xl font-bold tracking-tight mb-3">
            Швейцарский терминал мониторинга цен маркетплейсов
          </h1>
          <p class="text-xs text-zinc-300 font-mono leading-relaxed mb-6">
            Отслеживание динамики цен Wildberries и Ozon, автоматическая детекция фейковых скидок триггерами PostgreSQL, регрессионный прогноз и ИИ-анализ отзывов без VPN.
          </p>
        </div>

        <!-- Быстрый вход под демо-аккаунтами для защиты курсовой -->
        <div class="border border-zinc-700 bg-zinc-900/90 p-4">
          <div class="font-mono text-[11px] text-signal-orange uppercase font-bold mb-2">
            ⚡ Демо-аккаунты в 1 клик (для защиты):
          </div>
          <div class="space-y-2">
            <button
              type="button"
              @click="quickLogin('admin@pulseprice.ru', 'Admin123!')"
              class="w-full text-left px-3 py-2 bg-zinc-800 hover:bg-zinc-700 border border-zinc-600 font-mono text-xs flex items-center justify-between transition"
            >
              <span><strong>ROOT ADMIN</strong> (UC-23..27)</span>
              <span class="text-signal-orange">admin@pulseprice.ru →</span>
            </button>
            <button
              type="button"
              @click="quickLogin('pro@pulseprice.ru', 'Premium123!')"
              class="w-full text-left px-3 py-2 bg-zinc-800 hover:bg-zinc-700 border border-zinc-600 font-mono text-xs flex items-center justify-between transition"
            >
              <span><strong>PRO АНАЛИТИК</strong> (UC-11..15)</span>
              <span class="text-emerald-400">pro@pulseprice.ru →</span>
            </button>
            <button
              type="button"
              @click="quickLogin('free@pulseprice.ru', 'User123!')"
              class="w-full text-left px-3 py-2 bg-zinc-800 hover:bg-zinc-700 border border-zinc-600 font-mono text-xs flex items-center justify-between transition"
            >
              <span><strong>FREE ТАРИФ</strong> (UC-03..10)</span>
              <span class="text-zinc-300">free@pulseprice.ru →</span>
            </button>
          </div>
        </div>
      </div>

      <!-- Правая колонка с формой входа / регистрации -->
      <div class="lg:col-span-7 p-8 bg-paper-card">
        <div class="flex border-b border-ink mb-6 font-mono text-xs uppercase">
          <button
            type="button"
            @click="mode = 'login'; errorMsg = ''"
            :class="mode === 'login' ? 'bg-ink text-white font-bold' : 'text-ink-muted hover:text-ink'"
            class="px-5 py-2.5 border-r border-ink transition"
          >
            [UC-02] Вход в систему
          </button>
          <button
            type="button"
            @click="mode = 'register'; errorMsg = ''"
            :class="mode === 'register' ? 'bg-ink text-white font-bold' : 'text-ink-muted hover:text-ink'"
            class="px-5 py-2.5 transition"
          >
            [UC-01] Регистрация
          </button>
        </div>

        <div
          v-if="errorMsg"
          class="mb-5 p-3 bg-signal-redBg border border-signal-red text-signal-red font-mono text-xs"
        >
          <strong>ОШИБКА ДОСТУПА:</strong> {{ errorMsg }}
        </div>

        <form @submit.prevent="handleSubmit" class="space-y-4">
          <div v-if="mode === 'register'">
            <label class="block font-mono text-xs uppercase font-semibold mb-1">Имя / Позывной аналитика</label>
            <input
              v-model="fullName"
              type="text"
              required
              placeholder="Руслан (Аналитик)"
              class="input-terminal"
            />
          </div>

          <div>
            <label class="block font-mono text-xs uppercase font-semibold mb-1">Электронная почта (Email)</label>
            <input
              v-model="email"
              type="email"
              required
              placeholder="analyst@pulseprice.ru"
              class="input-terminal"
            />
          </div>

          <div>
            <label class="block font-mono text-xs uppercase font-semibold mb-1">Пароль (мин. 8 символов, буквы и цифры)</label>
            <input
              v-model="password"
              type="password"
              required
              placeholder="••••••••"
              class="input-terminal"
            />
          </div>

          <div class="pt-2">
            <button type="submit" :disabled="submitting" class="btn-primary w-full !py-3">
              {{ submitting ? 'Выполняется запрос...' : (mode === 'login' ? 'Авторизоваться и получить JWT →' : 'Создать аккаунт (Роль Free) →') }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const mode = ref('login')
const email = ref('pro@pulseprice.ru')
const password = ref('Premium123!')
const fullName = ref('Руслан Аналитик')
const submitting = ref(false)
const errorMsg = ref('')

const handleSubmit = async () => {
  errorMsg.value = ''
  submitting.value = true
  try {
    if (mode.value === 'login') {
      await auth.login(email.value, password.value)
    } else {
      await auth.register(email.value, fullName.value, password.value)
    }
    router.push('/app/dashboard')
  } catch (err) {
    const detail = err.response?.data?.detail
    if (Array.isArray(detail)) {
      errorMsg.value = detail.map((d) => d.msg).join('; ')
    } else {
      errorMsg.value = detail || 'Не удалось выполнить запрос'
    }
  } finally {
    submitting.value = false
  }
}

const quickLogin = async (demoEmail, demoPass) => {
  email.value = demoEmail
  password.value = demoPass
  mode.value = 'login'
  await handleSubmit()
}
</script>
