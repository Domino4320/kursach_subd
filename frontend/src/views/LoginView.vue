<template>
  <div class="min-h-[calc(100vh-5rem)] flex items-center justify-center px-4 py-12">
    <div class="w-full max-w-md saas-card p-8">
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

      <div v-if="step === 'form'" class="grid grid-cols-2 p-1 bg-slate-100 dark:bg-slate-800 rounded-xl mb-6 text-sm font-medium">
        <button
          type="button"
          @click="switchMode('login')"
          :class="mode === 'login' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
          class="py-2 rounded-lg transition-all"
        >
          Вход
        </button>
        <button
          type="button"
          @click="switchMode('register')"
          :class="mode === 'register' ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm' : 'text-slate-500 dark:text-slate-400'"
          class="py-2 rounded-lg transition-all"
        >
          Регистрация
        </button>
      </div>

      <form v-if="step === 'form'" @submit.prevent="handleSubmit" novalidate class="space-y-4">
        <div v-if="mode === 'register'">
          <div class="flex items-center justify-between mb-1.5">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Ваше имя</label>
            <span
              class="text-[11px] font-mono"
              :class="fullName.length > FIELD_LIMITS.fullName.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
            >
              {{ fullName.length }} / {{ FIELD_LIMITS.fullName.max }}
            </span>
          </div>
          <input
            v-model="fullName"
            @input="fieldErrors.fullName = ''"
            type="text"
            maxlength="150"
            placeholder="Александр Иванов"
            class="input-field"
          />
          <p v-if="fieldErrors.fullName" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
            {{ fieldErrors.fullName }}
          </p>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Электронная почта</label>
            <span
              v-if="email.length > 200"
              class="text-[11px] font-mono"
              :class="email.length > FIELD_LIMITS.email.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
            >
              {{ email.length }} / {{ FIELD_LIMITS.email.max }}
            </span>
          </div>
          <input
            v-model="email"
            @input="fieldErrors.email = ''"
            type="email"
            maxlength="300"
            placeholder="name@example.com"
            class="input-field"
          />
          <p v-if="fieldErrors.email" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
            {{ fieldErrors.email }}
          </p>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">Пароль</label>
            <span
              v-if="mode === 'register' || password.length > 48"
              class="text-[11px] font-mono"
              :class="password.length > FIELD_LIMITS.password.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
            >
              {{ password.length }} / {{ FIELD_LIMITS.password.max }}
            </span>
          </div>
          <PasswordInput
            v-model="password"
            @input="onPasswordInput"
            :maxlength="128"
            placeholder="••••••••"
          />
          <p v-if="fieldErrors.password" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
            {{ fieldErrors.password }}
          </p>
        </div>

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
            <li :class="checks.length ? 'text-emerald-600 dark:text-emerald-400' : (password.length > FIELD_LIMITS.password.max ? 'text-rose-600 dark:text-rose-400' : 'text-slate-400 dark:text-slate-500')" class="flex items-center gap-1">
              <span>{{ checks.length ? '✓' : '•' }}</span> 8–64 символа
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
          :disabled="submitting"
          class="btn-primary w-full !py-3 mt-2"
        >
          {{ submitting ? 'Подождите...' : (mode === 'login' ? 'Войти в систему' : 'Продолжить и подтвердить почту') }}
        </button>
      </form>

      <form v-else @submit.prevent="handleVerifyCode" novalidate class="space-y-4">
        <div
          v-if="emailSent"
          class="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800/80 text-xs text-emerald-900 dark:text-emerald-200"
        >
          <div class="font-semibold mb-1">✓ Письмо успешно отправлено на {{ email }}</div>
          <div>Проверьте папку «Входящие» (или «Спам») и введите 6-значный код из письма.</div>
        </div>

        <div
          v-else
          class="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300"
        >
          Введите 6-значный код подтверждения, отправленный на <span class="font-semibold text-slate-900 dark:text-white">{{ email }}</span>.
        </div>

        <div>
          <div class="flex items-center justify-between mb-1.5">
            <label class="block text-xs font-medium text-slate-700 dark:text-slate-300">
              6-значный код из письма
            </label>
            <span class="text-[11px] font-mono text-slate-400">{{ verificationCode.length }} / 6</span>
          </div>
          <input
            v-model="verificationCode"
            @input="fieldErrors.code = ''"
            type="text"
            inputmode="numeric"
            maxlength="6"
            placeholder="123456"
            class="input-field text-center font-mono text-lg tracking-[0.4em]"
          />
          <p v-if="fieldErrors.code" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
            {{ fieldErrors.code }}
          </p>
        </div>

        <button type="submit" :disabled="submitting" class="btn-primary w-full !py-3">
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
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import PasswordInput from '../components/PasswordInput.vue'
import {
  FIELD_LIMITS,
  NON_LATIN_PASSWORD_ERROR,
  hasNonLatinPasswordChars,
  validateEmail,
  validateFullName,
  validatePassword,
  validateLoginPassword,
  validateCode,
  extractApiError,
} from '../utils/validation'

const auth = useAuthStore()
const router = useRouter()
const toast = useToast()

const mode = ref('login')
const step = ref('form')
const email = ref('')
const password = ref('')
const fullName = ref('')
const verificationCode = ref('')
const emailSent = ref(false)
const submitting = ref(false)

const fieldErrors = reactive({
  fullName: '',
  email: '',
  password: '',
  code: '',
})

function clearErrors() {
  fieldErrors.fullName = ''
  fieldErrors.email = ''
  fieldErrors.password = ''
  fieldErrors.code = ''
}

function switchMode(nextMode) {
  mode.value = nextMode
  clearErrors()
}

function onPasswordInput() {
  if (hasNonLatinPasswordChars(password.value)) {
    fieldErrors.password = NON_LATIN_PASSWORD_ERROR
  } else {
    fieldErrors.password = ''
  }
}

const checks = computed(() => {
  const p = password.value || ''
  const validChars = !hasNonLatinPasswordChars(p)
  return {
    length: validChars && p.length >= FIELD_LIMITS.password.min && p.length <= FIELD_LIMITS.password.max,
    letters: validChars && /[a-z]/.test(p) && /[A-Z]/.test(p),
    digits: validChars && /\d/.test(p),
    special: validChars && /[^A-Za-z0-9]/.test(p),
  }
})

const passwordScore = computed(() => {
  if (!password.value || hasNonLatinPasswordChars(password.value)) return 0
  let s = 0
  if (checks.value.length) s++
  if (/[A-Za-z]/.test(password.value) && checks.value.digits) s++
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
  clearErrors()
  fieldErrors.email = validateEmail(email.value)
  if (mode.value === 'login') {
    fieldErrors.password = validateLoginPassword(password.value)
  } else {
    fieldErrors.fullName = validateFullName(fullName.value)
    fieldErrors.password = validatePassword(password.value, { label: 'Пароль' })
  }

  if (fieldErrors.fullName || fieldErrors.email || fieldErrors.password) {
    return
  }

  submitting.value = true
  try {
    if (mode.value === 'login') {
      await auth.login(email.value.trim(), password.value)
      router.push('/app/dashboard')
    } else {
      const res = await auth.register(email.value.trim(), fullName.value.trim(), password.value)
      emailSent.value = !!res.email_sent
      verificationCode.value = ''
      step.value = 'verify'
      if (res.email_sent) {
        toast.success(`Код подтверждения отправлен на ${email.value.trim()}`)
      }
    }
  } catch (err) {
    const detail = err.response?.data?.detail
    if (typeof detail === 'string' && detail.startsWith('EMAIL_NOT_VERIFIED:')) {
      const parts = detail.split(':')
      const statusFlag = parts[1] || ''
      emailSent.value = statusFlag === 'SENT'
      verificationCode.value = ''
      step.value = 'verify'
      const msg = parts.slice(2).join(':')
      if (msg) toast.info(msg)
    } else {
      toast.error(extractApiError(err, 'Не удалось выполнить запрос'))
    }
  } finally {
    submitting.value = false
  }
}

const handleVerifyCode = async () => {
  fieldErrors.code = validateCode(verificationCode.value)
  if (fieldErrors.code) return

  submitting.value = true
  try {
    await auth.verifyEmail(email.value.trim(), verificationCode.value.trim())
    toast.success('Почта подтверждена! Добро пожаловать.')
    router.push('/app/dashboard')
  } catch (err) {
    toast.error(extractApiError(err, 'Неверный код подтверждения'))
  } finally {
    submitting.value = false
  }
}

const handleResend = async () => {
  try {
    const res = await auth.resendVerification(email.value.trim())
    emailSent.value = !!res.email_sent
    if (res.email_sent) {
      toast.success('Новый код подтверждения отправлен на вашу почту')
    } else {
      toast.warning(res.message || 'Не удалось отправить письмо')
    }
  } catch (err) {
    toast.error(extractApiError(err, 'Не удалось отправить код повторно'))
  }
}
</script>
