<template>
  <div class="min-h-screen flex bg-[#EAECEF] dark:bg-[#0B0E11] text-[#151922] dark:text-[#F3F4F6] transition-colors duration-200">
    <NavbarTerminal v-if="auth.isAuthenticated" />

    <div class="flex-1 flex flex-col min-w-0">
      <!-- Компактный верхний бар -->
      <header
        v-if="auth.isAuthenticated"
        class="sticky top-0 z-30 h-16 px-4 sm:px-8 flex items-center justify-between gap-4 bg-[#EAECEF]/85 dark:bg-[#0B0E11]/85 backdrop-blur-md border-b border-[#D5D9E0] dark:border-[#1E242D]"
      >
        <div class="flex items-center gap-3 min-w-0">
          <router-link to="/app/dashboard" class="lg:hidden w-8 h-8 rounded-xl bg-gradient-to-br from-[#D4A73A] to-[#B0841D] dark:from-[#E5B94C] dark:to-[#C59626] flex items-center justify-center text-white dark:text-[#0B0E11] font-bold text-xs shrink-0">
            PP
          </router-link>
          <div class="hidden sm:flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 truncate">
            <span>С возвращением,</span>
            <span class="font-semibold text-[#151922] dark:text-white truncate">{{ auth.user?.full_name }}</span>
            <Crown v-if="auth.isPremium || auth.isAdmin" class="w-3.5 h-3.5 text-[#C59626] dark:text-[#E5B94C] shrink-0" />
          </div>
        </div>

        <div class="flex items-center gap-2.5 shrink-0">
          <!-- Выбор валюты -->
          <select
            :value="currency"
            @change="setCurrency($event.target.value)"
            class="px-3 py-2 rounded-full border border-[#D0D5DD] dark:border-[#262E3A] bg-[#F6F7F9] dark:bg-[#141920] text-xs font-semibold text-[#151922] dark:text-[#E5B94C] focus:outline-none focus:border-[#C59626] dark:focus:border-[#E5B94C] cursor-pointer transition-all"
            title="Валюта отображения"
          >
            <option v-for="c in CURRENCIES" :key="c.code" :value="c.code">{{ c.label }}</option>
          </select>

          <!-- Быстрый переход к уведомлениям -->
          <router-link
            to="/app/alerts"
            class="p-2.5 rounded-full border border-[#D0D5DD] dark:border-[#262E3A] bg-[#F6F7F9] dark:bg-[#141920] text-slate-600 dark:text-slate-300 hover:border-[#C59626] dark:hover:border-[#E5B94C] transition-all"
            title="Уведомления"
          >
            <Bell class="w-4 h-4" />
          </router-link>

          <!-- Переключатель темы -->
          <button
            @click="auth.toggleTheme()"
            type="button"
            class="p-2.5 rounded-full border border-[#D0D5DD] dark:border-[#262E3A] bg-[#F6F7F9] dark:bg-[#141920] text-slate-600 dark:text-slate-300 hover:border-[#C59626] dark:hover:border-[#E5B94C] transition-all"
            :title="auth.theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'"
          >
            <Sun v-if="auth.theme === 'dark'" class="w-4 h-4 text-[#E5B94C]" />
            <Moon v-else class="w-4 h-4 text-slate-700" />
          </button>

          <!-- Профиль и лимит -->
          <div class="hidden md:flex items-center gap-2.5 pl-3 border-l border-[#D5D9E0] dark:border-[#232A34]">
            <div class="text-right">
              <div class="text-xs font-semibold text-[#151922] dark:text-slate-100 flex items-center justify-end gap-1.5">
                <span class="truncate max-w-[130px]">{{ auth.user?.full_name }}</span>
                <span
                  :class="auth.isPremium || auth.isAdmin
                    ? 'bg-[#C59626]/15 text-[#9A7214] dark:bg-[#E5B94C]/15 dark:text-[#E5B94C] border border-[#C59626]/30 dark:border-[#E5B94C]/30'
                    : 'bg-slate-200/80 text-slate-600 dark:bg-slate-800 dark:text-slate-400'"
                  class="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase"
                >
                  {{ auth.user?.role?.code === 'admin' ? 'Admin' : (auth.isPremium ? 'PRO' : 'Free') }}
                </span>
              </div>
              <div class="text-[11px] text-slate-500 dark:text-slate-400">
                Отслеживается: {{ auth.user?.tracked_count || 0 }} из {{ auth.user?.role?.max_tracked_products }}
              </div>
            </div>
          </div>

          <button
            @click="handleLogout"
            class="btn-secondary !px-3 !py-2 !text-xs !rounded-full"
            title="Выйти"
          >
            <LogOut class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">Выйти</span>
          </button>
        </div>
      </header>

      <main class="flex-1 pb-24 lg:pb-8">
        <router-view />
      </main>

      <footer class="border-t border-[#D5D9E0] dark:border-[#1E242D] bg-[#F2F4F7]/80 dark:bg-[#0F1318]/90 py-4 px-6 text-xs text-slate-500 dark:text-slate-400 mb-16 lg:mb-0">
        <div class="max-w-7xl mx-auto flex flex-col sm:flex-row justify-between items-center gap-2">
          <div class="flex items-center gap-2 font-medium text-slate-700 dark:text-slate-300">
            <span class="w-2 h-2 rounded-full bg-[#C59626] dark:bg-[#E5B94C]"></span>
            <span>PulsePrice — Сервис мониторинга цен и аналитики маркетплейсов</span>
          </div>
          <div>© {{ new Date().getFullYear() }} PulsePrice. Все права защищены.</div>
        </div>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Bell, Sun, Moon, LogOut, Crown } from 'lucide-vue-next'
import { useAuthStore } from './stores/auth'
import { useCurrency } from './composables/useCurrency'
import NavbarTerminal from './components/NavbarTerminal.vue'

const auth = useAuthStore()
const router = useRouter()
const { currency, CURRENCIES, setCurrency, initLiveRates } = useCurrency()

const handleLogout = () => {
  auth.logout()
  router.push('/login')
}

onMounted(() => {
  auth.initTheme()
  initLiveRates()
})
</script>
