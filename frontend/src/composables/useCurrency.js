import { computed, reactive, ref } from 'vue'
import api from '../api/client'

export const CURRENCIES = reactive({
  RUB: { code: 'RUB', symbol: '₽', rate: 1, label: '₽ RUB', digits: 0 },
  BYN: { code: 'BYN', symbol: 'Br', rate: 0.036329, label: 'Br BYN', digits: 2 },
  USD: { code: 'USD', symbol: '$', rate: 0.012119, label: '$ USD', digits: 2 },
  EUR: { code: 'EUR', symbol: '€', rate: 0.010966, label: '€ EUR', digits: 2 },
  KZT: { code: 'KZT', symbol: '₸', rate: 5.384164, label: '₸ KZT', digits: 0 },
})

const saved = typeof window !== 'undefined' ? localStorage.getItem('pp_currency') : null
const currency = ref(saved && CURRENCIES[saved] ? saved : 'RUB')
let ratesInitialized = false

export function useCurrency() {
  const initLiveRates = async () => {
    if (ratesInitialized) return
    ratesInitialized = true
    try {
      const res = await api.get('/products/currency-rates')
      const liveRates = res.data?.rates
      if (liveRates && typeof liveRates === 'object') {
        Object.keys(liveRates).forEach((code) => {
          if (CURRENCIES[code] && Number(liveRates[code]) > 0) {
            CURRENCIES[code].rate = Number(liveRates[code])
          }
        })
      }
    } catch {
      // используем актуальные стартовые коэффициенты маркетплейса
    }
  }

  const setCurrency = (code) => {
    if (!CURRENCIES[code]) return
    currency.value = code
    if (typeof window !== 'undefined') {
      localStorage.setItem('pp_currency', code)
    }
  }

  /**
   * Форматирует цену в выбранной валюте:
   * 1) Если передан объект товара или словарь currency_prices с прямой котировкой маркетплейса (curr=byn/usd/kzt/rub),
   *    возвращает точную копейка-в-копейку цену самого маркетплейса без погрешности округления.
   * 2) Для расчетных метрик (медиана, прогноз, порог) использует синхронизированный курс маркетплейса.
   */
  const formatPrice = (v, itemOrCurrencyMap = null, priceField = 'current') => {
    if (v === null || v === undefined || v === '') return '—'
    const num = Number(v)
    if (Number.isNaN(num)) return '—'

    const code = currency.value
    const cfg = CURRENCIES[code] || CURRENCIES.RUB
    const maxDigits = cfg.digits ?? (cfg.code === 'RUB' || cfg.code === 'KZT' ? 0 : 2)

    if (itemOrCurrencyMap && typeof itemOrCurrencyMap === 'object') {
      const curMap = itemOrCurrencyMap.currency_prices || itemOrCurrencyMap.specs_json?.currency_prices || itemOrCurrencyMap
      const exactEntry = curMap?.[code]
      if (exactEntry && typeof exactEntry === 'object') {
        const exactVal = exactEntry[priceField]
        if (exactVal !== null && exactVal !== undefined && Number(exactVal) > 0) {
          return `${Number(exactVal).toLocaleString('ru-RU', {
            minimumFractionDigits: maxDigits === 2 ? 2 : 0,
            maximumFractionDigits: maxDigits,
          })} ${cfg.symbol}`
        }
      }
    }

    const converted = num * cfg.rate
    return `${converted.toLocaleString('ru-RU', {
      minimumFractionDigits: maxDigits === 2 && cfg.code !== 'RUB' ? 2 : 0,
      maximumFractionDigits: maxDigits,
    })} ${cfg.symbol}`
  }

  const currencySymbol = computed(() => (CURRENCIES[currency.value] || CURRENCIES.RUB).symbol)

  const fromRub = (rubValue) => {
    if (rubValue === null || rubValue === undefined || rubValue === '') return null
    const num = Number(rubValue)
    if (Number.isNaN(num)) return null
    const cfg = CURRENCIES[currency.value] || CURRENCIES.RUB
    const digits = cfg.digits ?? (cfg.code === 'RUB' || cfg.code === 'KZT' ? 0 : 2)
    return Number((num * cfg.rate).toFixed(digits))
  }

  const toRub = (localValue) => {
    if (localValue === null || localValue === undefined || localValue === '') return null
    const num = Number(localValue)
    if (Number.isNaN(num) || num <= 0) return null
    const cfg = CURRENCIES[currency.value] || CURRENCIES.RUB
    if (!cfg.rate || cfg.code === 'RUB') return Number(num.toFixed(2))
    return Number((num / cfg.rate).toFixed(2))
  }

  return {
    currency,
    currencySymbol,
    CURRENCIES,
    setCurrency,
    formatPrice,
    fromRub,
    toRub,
    initLiveRates,
  }
}
