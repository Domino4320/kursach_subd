import { ref } from 'vue'

export const CURRENCIES = {
  RUB: { code: 'RUB', symbol: '₽', rate: 1, label: '₽ RUB' },
  BYN: { code: 'BYN', symbol: 'Br', rate: 0.0365, label: 'Br BYN' },
  USD: { code: 'USD', symbol: '$', rate: 0.0121, label: '$ USD' },
  EUR: { code: 'EUR', symbol: '€', rate: 0.0110, label: '€ EUR' },
}

const saved = typeof window !== 'undefined' ? localStorage.getItem('pp_currency') : null
const currency = ref(saved && CURRENCIES[saved] ? saved : 'RUB')

export function useCurrency() {
  const setCurrency = (code) => {
    if (!CURRENCIES[code]) return
    currency.value = code
    if (typeof window !== 'undefined') {
      localStorage.setItem('pp_currency', code)
    }
  }

  const formatPrice = (v) => {
    if (v === null || v === undefined || v === '') return '—'
    const num = Number(v)
    if (Number.isNaN(num)) return '—'
    const cfg = CURRENCIES[currency.value] || CURRENCIES.RUB
    const converted = num * cfg.rate
    const maxDigits = cfg.code === 'RUB' ? 0 : 2
    return `${converted.toLocaleString('ru-RU', { maximumFractionDigits: maxDigits })} ${cfg.symbol}`
  }

  return {
    currency,
    CURRENCIES,
    setCurrency,
    formatPrice,
  }
}
