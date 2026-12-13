import { ref } from 'vue'

const toasts = ref([])
let nextToastId = 1
const timers = new Map()
let lastMessageKey = ''
let lastMessageAt = 0

function dismiss(id) {
  const timer = timers.get(id)
  if (timer) {
    clearTimeout(timer)
    timers.delete(id)
  }
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

function addToast(type, message, options = {}) {
  const text = String(message || '').trim()
  if (!text) return null

  const now = Date.now()
  const key = `${type}:${text}`
  if (key === lastMessageKey && now - lastMessageAt < 500) {
    return null
  }
  lastMessageKey = key
  lastMessageAt = now

  const defaultDuration = type === 'error' || type === 'warning' ? 6500 : 4500
  const duration = options.duration ?? defaultDuration
  const id = nextToastId++

  if (toasts.value.length >= 5) {
    const oldest = toasts.value[0]
    if (oldest) dismiss(oldest.id)
  }

  toasts.value.push({
    id,
    type,
    message: text,
  })

  if (duration > 0) {
    const timer = setTimeout(() => {
      dismiss(id)
    }, duration)
    timers.set(id, timer)
  }

  return id
}

export function useToast() {
  return {
    toasts,
    addToast,
    success: (message, options) => addToast('success', message, options),
    error: (message, options) => addToast('error', message, options),
    warning: (message, options) => addToast('warning', message, options),
    info: (message, options) => addToast('info', message, options),
    dismiss,
  }
}
