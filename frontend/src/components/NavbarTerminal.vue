<template>
  <header class="sticky top-0 z-40 bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border-b border-slate-200 dark:border-slate-800">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
      <div class="flex items-center gap-6">
        <router-link to="/app/dashboard" class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-indigo-600 flex items-center justify-center text-white font-bold shadow-sm">
            PP
          </div>
          <div>
            <span class="font-bold text-lg tracking-tight text-slate-900 dark:text-white">PulsePrice</span>
            <span class="hidden sm:inline-block ml-2 px-2 py-0.5 text-[11px] font-medium rounded-full bg-indigo-50 text-indigo-600 dark:bg-indigo-950/80 dark:text-indigo-400">
              Аналитика цен
            </span>
          </div>
        </router-link>

        <nav v-if="auth.isAuthenticated" class="hidden lg:flex items-center gap-1 text-sm font-medium">
          <router-link
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            class="px-3 py-2 rounded-xl text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800/70 transition-all"
            active-class="!bg-indigo-50 !text-indigo-600 dark:!bg-indigo-950/70 dark:!text-indigo-400 font-semibold"
          >
            {{ item.label }}
          </router-link>

          <router-link
            v-if="auth.isAdmin"
            to="/admin"
            class="ml-2 px-3 py-2 rounded-xl text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/50 font-semibold transition-all"
            active-class="!bg-amber-100 dark:!bg-amber-950 !text-amber-700 dark:!text-amber-300"
          >
            Панель управления
          </router-link>
        </nav>
      </div>

      <div class="flex items-center gap-3">
        <!-- Переключатель темы (Светлая / Темная) -->
        <button
          @click="auth.toggleTheme()"
          type="button"
          class="p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700 transition-all"
          :title="auth.theme === 'dark' ? 'Переключить на светлую тему' : 'Переключить на темную тему'"
        >
          <svg v-if="auth.theme === 'dark'" class="w-4 h-4 text-amber-400" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
          </svg>
          <svg v-else class="w-4 h-4 text-slate-700" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
          </svg>
        </button>

        <template v-if="auth.isAuthenticated">
          <div class="hidden sm:flex items-center gap-2.5 pl-2 border-l border-slate-200 dark:border-slate-800">
            <div class="text-right">
              <div class="text-xs font-semibold text-slate-900 dark:text-slate-100 flex items-center justify-end gap-1.5">
                <span>{{ auth.user?.full_name }}</span>
                <span
                  :class="auth.isPremium ? 'bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300' : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'"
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

          <button @click="handleLogout" class="btn-secondary !px-3 !py-2 !text-xs">
            Выйти
          </button>
        </template>
      </div>
    </div>

    <!-- Мобильная навигация по вкладкам -->
    <div v-if="auth.isAuthenticated" class="lg:hidden border-t border-slate-200 dark:border-slate-800 px-4 py-2 flex items-center gap-1.5 overflow-x-auto text-xs font-medium">
      <router-link
        v-for="item in navItems"
        :key="'mob-' + item.to"
        :to="item.to"
        class="px-3 py-1.5 rounded-lg whitespace-nowrap text-slate-600 dark:text-slate-300"
        active-class="bg-indigo-50 text-indigo-600 dark:bg-indigo-950 dark:text-indigo-400 font-semibold"
      >
        {{ item.label }}
      </router-link>
      <router-link
        v-if="auth.isAdmin"
        to="/admin"
        class="px-3 py-1.5 rounded-lg whitespace-nowrap text-amber-600 dark:text-amber-400 font-semibold"
      >
        Админ-панель
      </router-link>
    </div>
  </header>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const navItems = [
  { to: '/app/dashboard', label: 'Мои товары' },
  { to: '/app/catalog', label: 'Каталог' },
  { to: '/app/alerts', label: 'Уведомления' },
  { to: '/app/billing', label: 'Тарифы и оплата' },
  { to: '/app/settings', label: 'Настройки и Telegram' },
]

const handleLogout = () => {
  auth.logout()
  router.push('/login')
}
</script>
