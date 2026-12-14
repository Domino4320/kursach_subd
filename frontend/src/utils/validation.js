export const FIELD_LIMITS = {
  fullName: { min: 2, max: 100 },
  email: { min: 5, max: 255 },
  password: { min: 8, max: 64, maxBytes: 72 },
  code: { exact: 6 },
  customNote: { max: 255 },
  article: { min: 4, max: 20 },
  url: { min: 10, max: 500 },
  pvzQuery: { min: 2, max: 120 },
  search: { max: 120 },
  targetPrice: { min: 0.01, max: 100000000 },
  adminReason: { max: 500 },
  adminDurationDays: { min: 1, max: 365 },
}

const utf8Encoder = new TextEncoder()

export function utf8ByteLength(str) {
  return utf8Encoder.encode(String(str || '')).length
}

export function validateEmail(val, label = 'Электронная почта') {
  const s = String(val || '').trim()
  if (!s) return `Введите ${label.toLowerCase()}`
  if (s.length < FIELD_LIMITS.email.min) {
    return `${label} должна содержать минимум ${FIELD_LIMITS.email.min} символов`
  }
  if (s.length > FIELD_LIMITS.email.max) {
    return `${label} не должна превышать ${FIELD_LIMITS.email.max} символов`
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s)) {
    return 'Введите корректный адрес электронной почты (например: name@example.com)'
  }
  return ''
}

export function validateFullName(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите имя пользователя'
  if (s.length < FIELD_LIMITS.fullName.min) {
    return `Имя должно содержать минимум ${FIELD_LIMITS.fullName.min} символа`
  }
  if (s.length > FIELD_LIMITS.fullName.max) {
    return `Имя не должно превышать ${FIELD_LIMITS.fullName.max} символов`
  }
  return ''
}

export const NON_LATIN_PASSWORD_ERROR =
  'Пароль может содержать только латинские буквы, цифры и спецсимволы (без кириллицы и пробелов)'

export function hasNonLatinPasswordChars(val) {
  const s = String(val || '')
  return s.length > 0 && !/^[\x21-\x7E]+$/.test(s)
}

export function validatePassword(val, { requireStrength = true, label = 'Пароль' } = {}) {
  const s = String(val || '')
  if (!s) return `Введите ${label.toLowerCase()}`
  if (hasNonLatinPasswordChars(s)) {
    return NON_LATIN_PASSWORD_ERROR
  }
  if (s.length < FIELD_LIMITS.password.min) {
    return `${label} должен содержать минимум ${FIELD_LIMITS.password.min} символов`
  }
  if (s.length > FIELD_LIMITS.password.max) {
    return `${label} не должен превышать ${FIELD_LIMITS.password.max} символа`
  }
  if (requireStrength) {
    if (!/[A-Za-z]/.test(s) || !/\d/.test(s)) {
      return `${label} должен содержать хотя бы одну латинскую букву и одну цифру`
    }
  }
  return ''
}

export function validateLoginPassword(val) {
  const s = String(val || '')
  if (!s) return 'Введите пароль'
  if (hasNonLatinPasswordChars(s)) {
    return NON_LATIN_PASSWORD_ERROR
  }
  if (s.length > FIELD_LIMITS.password.max) {
    return `Пароль не должен превышать ${FIELD_LIMITS.password.max} символа`
  }
  return ''
}

export function validateCode(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите 6-значный код подтверждения'
  if (!/^\d{6}$/.test(s)) {
    return 'Код подтверждения должен состоять ровно из 6 цифр'
  }
  return ''
}

export function validateCustomNote(val) {
  const s = String(val || '')
  if (s.length > FIELD_LIMITS.customNote.max) {
    return `Заметка не должна превышать ${FIELD_LIMITS.customNote.max} символов (сейчас ${s.length})`
  }
  return ''
}

export function validateArticle(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите артикул товара Wildberries'
  if (!/^\d+$/.test(s)) {
    return 'Артикул Wildberries должен состоять только из цифр'
  }
  if (s.length < FIELD_LIMITS.article.min || s.length > FIELD_LIMITS.article.max) {
    return `Артикул должен содержать от ${FIELD_LIMITS.article.min} до ${FIELD_LIMITS.article.max} цифр`
  }
  return ''
}

export function validateWbUrl(val) {
  const s = String(val || '').trim()
  if (!s) return 'Вставьте ссылку на товар Wildberries'
  if (s.length < FIELD_LIMITS.url.min) {
    return 'Ссылка слишком короткая'
  }
  if (s.length > FIELD_LIMITS.url.max) {
    return `Ссылка не должна превышать ${FIELD_LIMITS.url.max} символов`
  }
  if (!/wildberries|wb\.ru|wb\.by/i.test(s) && !/^\d+$/.test(s)) {
    return 'Укажите корректную ссылку на товар Wildberries'
  }
  return ''
}

export function validateTargetPrice(val, { required = false } = {}) {
  if (val === null || val === undefined || val === '') {
    return required ? 'Укажите желаемую цену' : ''
  }
  const num = Number(val)
  if (Number.isNaN(num) || !Number.isFinite(num)) {
    return 'Укажите корректную числовую цену'
  }
  if (num < FIELD_LIMITS.targetPrice.min) {
    return 'Желаемая цена должна быть больше 0'
  }
  if (num > FIELD_LIMITS.targetPrice.max) {
    return 'Желаемая цена слишком велика (максимум 100 000 000)'
  }
  return ''
}

export function validatePvzQuery(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите улицу или номер дома для поиска ПВЗ'
  if (s.length < FIELD_LIMITS.pvzQuery.min) {
    return `Введите минимум ${FIELD_LIMITS.pvzQuery.min} символа для поиска ПВЗ`
  }
  if (s.length > FIELD_LIMITS.pvzQuery.max) {
    return `Запрос поиска ПВЗ не должен превышать ${FIELD_LIMITS.pvzQuery.max} символов`
  }
  return ''
}

export function validateCardNumber(val) {
  const digits = String(val || '').replace(/\s+/g, '')
  if (!digits) return 'Введите номер карты'
  if (!/^\d{16}$/.test(digits)) {
    return 'Номер карты должен содержать ровно 16 цифр'
  }
  return ''
}

export function validateCardExpiry(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите срок действия карты'
  const match = /^(\d{2})\/(\d{2})$/.exec(s)
  if (!match) {
    return 'Укажите срок действия в формате ММ/ГГ'
  }
  const month = Number(match[1])
  if (month < 1 || month > 12) {
    return 'Некорректный месяц срока действия карты (01–12)'
  }
  return ''
}

export function validateCardCvv(val) {
  const s = String(val || '').trim()
  if (!s) return 'Введите CVV / CVC код'
  if (!/^\d{3}$/.test(s)) {
    return 'CVV / CVC код должен состоять из 3 цифр'
  }
  return ''
}

export function extractApiError(err, fallback = 'Произошла ошибка. Попробуйте позже.') {
  if (!err) return fallback
  if (err.code === 'ECONNABORTED') {
    return 'Превышено время ожидания ответа от сервера'
  }
  if (!err.response) {
    return 'Не удалось связаться с сервером. Проверьте подключение.'
  }
  const detail = err.response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d) => {
        const m = String(d?.msg || '')
        return m.replace(/^Value error,\s*/i, '').trim()
      })
      .filter(Boolean)
      .join('; ') || fallback
  }
  return fallback
}
