<template>
  <div class="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors duration-200">
    <NavbarTerminal v-if="auth.isAuthenticated" />
    <main class="flex-1">
      <router-view />
    </main>
    <footer class="border-t border-slate-200/80 dark:border-slate-800/80 bg-white dark:bg-slate-900 py-5 px-6 text-xs text-slate-500 dark:text-slate-400">
      <div class="max-w-7xl mx-auto flex flex-col sm:flex-row justify-between items-center gap-2">
        <div class="flex items-center gap-2 font-medium text-slate-700 dark:text-slate-300">
          <span class="w-2 h-2 rounded-full bg-indigo-600"></span>
          <span>PulsePrice — Сервис мониторинга цен и аналитики маркетплейсов</span>
        </div>
        <div>© {{ new Date().getFullYear() }} PulsePrice. Все права защищены.</div>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useAuthStore } from './stores/auth'
import NavbarTerminal from './components/NavbarTerminal.vue'

const auth = useAuthStore()

onMounted(() => {
  auth.initTheme()
})
</script>
