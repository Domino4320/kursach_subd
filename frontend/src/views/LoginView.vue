<template>
  <div class="min-h-[calc(100vh-5rem)] flex items-center justify-center px-4 py-12">
    <div class="w-full max-w-md saas-card p-8">
      <!-- Шапка -->
      <div class="text-center mb-8">
        <div class="w-12 h-12 rounded-2xl bg-indigo-600 text-white font-bold text-lg flex items-center justify-center mx-auto mb-3 shadow-md shadow-indigo-500/20">
          PP
        </div>
        <h1 class="text-2xl font-bold text-slate-900 dark:text-white">
          {{ step === 'verify' ? 'Подтверждение почты' : (mode === 'login' ? 'Вход в аккаунт' : 'Создание аккаунта') }}
        </h1>
        <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
          {{
            step === 'verify'
              ? `Мы отправили 6-значный код на ${email}`
              : 'Сервис отслеживания цен и аналитики маркетплейсов'
          }}
        </p>
      </div>

      <!-- Переключатель Вход / Регистрация -->
      <div v-if="step === 'form'" class="grid grid-cols-2 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl mb-6 text-sm font-medium">
        <button
          type="button"
          @click="mode = 'login'; errorMsg = ''"
          :class="mode === 'login' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
          class="py-2 rounded-lg transition-all"
        >
          Вход
        </button>
        <button
          type="button"
          @click="mode = 'register'; errorMsg = ''"
          :class="mode === 'register' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
          class="py-2 rounded-lg transition-all"
        >
          Регистрация
        </button>
      </div>

      <!-- Сообщение об ошибке -->
      <div
        v-if="errorMsg"
        class="mb-5 p-3.5 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800/70 text-rose-600 dark:text-rose-300 text-xs leading-relaxed"
      >
        {{ errorMsg }}
      </div>

      <!-- ШАГ 1: Форма входа или регистрации -->
      <form v-if="step === 'form'" @submit.prevent="handleSubmit" class="space-y-4">
        <div v-if="mode === 'register'">
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Ваше имя</label>
          <input
            v-model="fullName"
            type="text"
            required
            placeholder="Александр Иванов"
            class="input-field"
          />
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Электронная почта</label>
          <input
            v-model="email"
            type="email"
            required
            placeholder="name@example.com"
            class="input-field"
          />
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">Пароль</label>
          <input
            v-model="password"
            type="password"
            required
            placeholder="••••••••"
            class="input-field"
          />
        </div>

        <!-- Индикатор сложности пароля при регистрации -->
        <div v-if="mode === 'register'" class="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-800 space-y-2.5">
          <div class="flex items-center justify-between text-xs">
            <span class="text-slate-500 dark:text-slate-400">Надежность пароля:</span>
            <span :class="strengthMeta.textColor" class="font-semibold">{{ strengthMeta.label }}</span>
          </div>

          <div class="grid grid-cols-4 gap-1.5">
            <div
              v-for="n in 4"
              :key="n"
              class="h-1.5 rounded-full transition-colors duration-200"
              :class="n <= passwordScore ? strengthMeta.barColor : 'bg-slate-200 dark:bg-slate-700'"
            ></div>
          </div>

          <ul class="grid grid-cols-2 gap-1.5 text-[11px] pt-1">
            <li :class="checks.length ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
              <span>{{ checks.length ? '✓' : '•' }}</span> Минимум 8 символов
            </li>
            <li :class="checks.letters ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
              <span>{{ checks.letters ? '✓' : '•' }}</span> Заглавные и строчные
            </li>
            <li :class="checks.digits ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
              <span>{{ checks.digits ? '✓' : '•' }}</span> Минимум одна цифра
            </li>
            <li :class="checks.special ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
              <span>{{ checks.special ? '✓' : '•' }}</span> Спецсимвол (!@#$%)
            </li>
          </ul>
        </div>

        <button
          type="submit"
          :disabled="submitting || (mode === 'register' && passwordScore < 2)"
          class="btn-primary w-full !py-3 mt-2"
        >
          {{ submitting ? 'Подождите...' : (mode === 'login' ? 'Войти в систему' : 'Продолжить и подтвердить почту') }}
        </button>
      </form>

      <!-- ШАГ 2: Подтверждение почты по 6-значному коду -->
      <form v-else @submit.prevent="handleVerifyCode" class="space-y-4">
        <div
          v-if="emailSent"
          class="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/80 text-xs text-emerald-900 dark:text-emerald-200"
        >
          <div class="font-semibold mb-1">✓ Письмо успешно отправлено на {{ email }}</div>
          <div>Проверьте папку «Входящие» (или «Спам») и введите 6-значный код из письма.</div>
        </div>

        <div
          v-else
          class="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800/80 text-xs text-amber-900 dark:text-amber-200 space-y-3"
        >
          <div class="font-semibold text-amber-800 dark:text-amber-300">
            Настройка SMTP для отправки реального письма на {{ email }}
          </div>
          <p class="text-[11px] leading-relaxed">
            {{ smtpError || 'Для отправки реальных писем укажите почту отправителя и пароль приложения (App Password от Gmail, Яндекс или Mail.ru).' }}
          </p>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
            <input
              v-model="smtpForm.host"
              type="text"
              placeholder="smtp.gmail.com"
              class="input-field !py-1.5 !text-xs sm:col-span-2"
            />
            <input
              v-model.number="smtpForm.port"
              type="number"
              placeholder="465"
              class="input-field !py-1.5 !text-xs"
            />
          </div>
          <div class="grid grid-cols-1 gap-2">
            <input
              v-model="smtpForm.user"
              type="email"
              placeholder="Почта отправителя (например, your@gmail.com)"
              class="input-field !py-1.5 !text-xs"
            />
            <input
              v-model="smtpForm.password"
              type="password"
              placeholder="Пароль приложения (16 символов для Gmail / Yandex)"
              class="input-field !py-1.5 !text-xs"
            />
          </div>
          <button
            type="button"
            @click="saveSmtpAndResend"
            :disabled="savingSmtp"
            class="btn-secondary w-full !py-2 !text-xs font-semibold"
          >
            {{ savingSmtp ? 'Подключение к SMTP и отправка...' : 'Сохранить SMTP и отправить письмо с кодом' }}
          </button>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
            6-значный код из письма
          </label>
          <input
            v-model="verificationCode"
            type="text"
            maxlength="6"
            required
            placeholder="123456"
            class="input-field text-center font-mono text-lg tracking-[0.4em]"
          />
        </div>

        <button type="submit" :disabled="submitting || verificationCode.length < 6" class="btn-primary w-full !py-3">
          {{ submitting ? 'Проверка...' : 'Подтвердить и войти' }}
        </button>

        <div class="flex items-center justify-between text-xs pt-2">
          <button type="button" @click="step = 'form'" class="text-slate-500 hover:text-slate-700 dark:hover:text-slate-300">
            ← Изменить почту
          </button>
          <button type="button" @click="handleResend" class="text-indigo-600 dark:text-indigo-400 font-medium hover:underline">
            Отправить код повторно
          </button>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const mode = ref('login')
const step = ref('form')
const email = ref('')
const password = ref('')
const fullName = ref('')
const verificationCode = ref('')
const emailSent = ref(false)
const smtpError = ref('')
const savingSmtp = ref(false)
const smtpForm = reactive({
  host: 'smtp.gmail.com',
  port: 465,
  user: '',
  password: '',
})
const submitting = ref(false)
const errorMsg = ref('')

const checks = computed(() => {
  const p = password.value || ''
  return {
    length: p.length >= 8,
    letters: /[a-zа-я]/.test(p) && /[A-ZА-Я]/.test(p),
    digits: /\d/.test(p),
    special: /[^A-Za-zА-Яа-я0-9]/.test(p),
  }
})

const passwordScore = computed(() => {
  if (!password.value) return 0
  let s = 0
  if (checks.value.length) s++
  if (/[A-Za-zА-Яа-я]/.test(password.value) && checks.value.digits) s++
  if (checks.value.letters) s++
  if (checks.value.special || password.value.length >= 12) s++
  return s
})

const strengthMeta = computed(() => {
  const s = passwordScore.value
  if (s <= 1) return { label: 'Слабый', barColor: 'bg-rose-500', textColor: 'text-rose-500' }
  if (s === 2) return { label: 'Средний', barColor: 'bg-amber-500', textColor: 'text-amber-500' }
  if (s === 3) return { label: 'Хороший', barColor: 'bg-emerald-500', textColor: 'text-emerald-500' }
  return { label: 'Надежный', barColor: 'bg-emerald-600', textColor: 'text-emerald-600 dark:text-emerald-400' }
})

const handleSubmit = async () => {
  errorMsg.value = ''
  submitting.value = true
  try {
    if (mode.value === 'login') {
      await auth.login(email.value, password.value)
      router.push('/app/dashboard')
    } else {
      const res = await auth.register(email.value, fullName.value, password.value)
      emailSent.value = !!res.email_sent
      smtpError.value = res.smtp_error || ''
      if (!smtpForm.user) smtpForm.user = email.value
      verificationCode.value = ''
      step.value = 'verify'
    }
  } catch (err) {
    const detail = err.response?.data?.detail
    if (typeof detail === 'string' && detail.startsWith('EMAIL_NOT_VERIFIED:')) {
      const parts = detail.split(':')
      const statusFlag = parts[1] || ''
      emailSent.value = statusFlag === 'SENT'
      smtpError.value = statusFlag === 'SENT' ? '' : parts.slice(2).join(':')
      if (!smtpForm.user) smtpForm.user = email.value
      verificationCode.value = ''
      step.value = 'verify'
      errorMsg.value = statusFlag === 'SENT' ? parts.slice(2).join(':') : ''
    } else if (Array.isArray(detail)) {
      errorMsg.value = detail.map((d) => d.msg).join('; ')
    } else {
      errorMsg.value = detail || 'Не удалось выполнить запрос'
    }
  } finally {
    submitting.value = false
  }
}

const handleVerifyCode = async () => {
  errorMsg.value = ''
  submitting.value = true
  try {
    await auth.verifyEmail(email.value, verificationCode.value)
    router.push('/app/dashboard')
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Неверный код подтверждения'
  } finally {
    submitting.value = false
  }
}

const handleResend = async () => {
  errorMsg.value = ''
  try {
    const res = await auth.resendVerification(email.value)
    emailSent.value = !!res.email_sent
    smtpError.value = res.smtp_error || ''
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Не удалось отправить код повторно'
  }
}

const saveSmtpAndResend = async () => {
  errorMsg.value = ''
  smtpError.value = ''
  savingSmtp.value = true
  try {
    await api.post('/auth/smtp-config', {
      host: smtpForm.host,
      port: smtpForm.port,
      user: smtpForm.user,
      password: smtpForm.password,
      from_name: 'PulsePrice',
    })
    const res = await auth.resendVerification(email.value)
    emailSent.value = !!res.email_sent
    smtpError.value = res.smtp_error || ''
  } catch (err) {
    smtpError.value = err.response?.data?.detail || 'Ошибка сохранения настроек SMTP'
  } finally {
    savingSmtp.value = false
  }
}
</script>
