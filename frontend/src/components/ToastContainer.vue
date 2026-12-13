<template>
  <div
    class="fixed top-5 right-5 z-[100] flex flex-col gap-2.5 w-[calc(100vw-2rem)] max-w-sm pointer-events-none"
    aria-live="polite"
    aria-atomic="true"
  >
    <TransitionGroup name="toast">
      <div
        v-for="t in toasts"
        :key="t.id"
        role="alert"
        :class="cardClass(t.type)"
        class="pointer-events-auto relative flex items-start gap-3 p-3.5 pr-9 rounded-2xl border shadow-xl backdrop-blur-md text-xs sm:text-sm leading-snug"
      >
        <component :is="iconFor(t.type)" :class="iconClass(t.type)" class="w-5 h-5 shrink-0 mt-0.5" />
        <div class="flex-1 min-w-0 break-words [overflow-wrap:anywhere] font-medium">
          {{ t.message }}
        </div>
        <button
          type="button"
          @click="dismiss(t.id)"
          aria-label="Закрыть уведомление"
          class="absolute top-2.5 right-2.5 p-1 rounded-lg opacity-60 hover:opacity-100 hover:bg-black/5 dark:hover:bg-white/10 transition-all"
        >
          <X class="w-4 h-4" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<script setup>
import { CheckCircle2, AlertCircle, AlertTriangle, Info, X } from 'lucide-vue-next'
import { useToast } from '../composables/useToast'

const { toasts, dismiss } = useToast()

function iconFor(type) {
  if (type === 'success') return CheckCircle2
  if (type === 'error') return AlertCircle
  if (type === 'warning') return AlertTriangle
  return Info
}

function cardClass(type) {
  if (type === 'success') {
    return 'bg-white/95 dark:bg-[#141920]/95 border-emerald-300 dark:border-emerald-700/70 text-emerald-900 dark:text-emerald-200 border-l-4 border-l-emerald-500'
  }
  if (type === 'error') {
    return 'bg-white/95 dark:bg-[#141920]/95 border-rose-300 dark:border-rose-700/70 text-rose-900 dark:text-rose-200 border-l-4 border-l-rose-500'
  }
  if (type === 'warning') {
    return 'bg-white/95 dark:bg-[#141920]/95 border-amber-300 dark:border-amber-700/70 text-amber-900 dark:text-amber-200 border-l-4 border-l-amber-500'
  }
  return 'bg-white/95 dark:bg-[#141920]/95 border-indigo-300 dark:border-indigo-700/70 text-slate-900 dark:text-slate-100 border-l-4 border-l-indigo-500'
}

function iconClass(type) {
  if (type === 'success') return 'text-emerald-500 dark:text-emerald-400'
  if (type === 'error') return 'text-rose-500 dark:text-rose-400'
  if (type === 'warning') return 'text-amber-500 dark:text-amber-400'
  return 'text-indigo-500 dark:text-indigo-400'
}
</script>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.24s cubic-bezier(0.16, 1, 0.3, 1);
}
.toast-enter-from {
  opacity: 0;
  transform: translateX(24px) scale(0.97);
}
.toast-leave-to {
  opacity: 0;
  transform: translateX(24px) scale(0.97);
}
</style>
