<template>
  <header class="sticky top-0 z-40 bg-paper-card border-b-2 border-ink">
    <!-- Верхняя бегущая информационная строка в стиле швейцарского финансового терминала -->
    <div class="bg-ink text-paper-card px-4 py-1 flex flex-wrap items-center justify-between text-[11px] font-mono">
      <div class="flex items-center gap-4">
        <span class="text-signal-orange font-bold">● LIVE TERMINAL</span>
        <span>POSTGRESQL 16 // 15 TABLES • 5 TRIGGERS • 4 FUNCTIONS • 3 PROCEDURES • 4 VIEWS</span>
        <span class="hidden md:inline text-zinc-400">|</span>
        <span class="hidden md:inline text-emerald-400">ANTI-BOT SHIELD: ACTIVE (TLS + JITTER)</span>
      </div>
      <div v-if="auth.isAuthenticated" class="flex items-center gap-3">
        <span>ТАРИФ: <strong class="text-signal-orange uppercase">{{ auth.user?.role?.name }}</strong></span>
        <span>ЛИМИТ: {{ auth.user?.tracked_count || 0 }}/{{ auth.user?.role?.max_tracked_products }}</span>
      </div>
    </div>

    <!-- Основная панель навигации -->
    <div class="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between">
      <div class="flex items-center gap-6">
        <router-link to="/app/dashboard" class="flex items-center gap-2 group">
          <div class="w-8 h-8 bg-signal-orange border border-ink flex items-center justify-center font-mono font-bold text-white shadow-brutal-sm">
            P//P
          </div>
          <div>
            <div class="font-sans font-bold text-base tracking-tight leading-none">PULSE//PRICE</div>
            <div class="font-mono text-[10px] text-ink-muted uppercase">Marketplace Intelligence</div>
          </div>
        </router-link>

        <nav v-if="auth.isAuthenticated" class="hidden md:flex items-center gap-1 font-mono text-xs uppercase">
          <router-link
            to="/app/dashboard"
            class="px-3 py-1.5 border border-transparent hover:border-ink transition-all"
            active-class="bg-ink text-paper-card border-ink font-semibold"
          >
            [01] Радар цен
          </router-link>
          <router-link
            to="/app/settings"
            class="px-3 py-1.5 border border-transparent hover:border-ink transition-all"
            active-class="bg-ink text-paper-card border-ink font-semibold"
          >
            [02] Telegram & PRO
          </router-link>
          <router-link
            v-if="auth.isAdmin"
            to="/admin"
            class="px-3 py-1.5 border border-signal-orange text-signal-orange hover:bg-signal-orange hover:text-white transition-all font-bold ml-2"
            active-class="!bg-signal-orange !text-white"
          >
            [ROOT] Админ-терминал (UC-23..27)
          </router-link>
        </nav>
      </div>

      <div v-if="auth.isAuthenticated" class="flex items-center gap-3">
        <div class="hidden sm:block text-right font-mono text-xs">
          <div class="font-semibold">{{ auth.user?.full_name }}</div>
          <div class="text-[11px] text-ink-muted">{{ auth.user?.email }}</div>
        </div>
        <button @click="handleLogout" class="btn-secondary !px-3 !py-1.5">
          Выход
        </button>
      </div>
    </div>
  </header>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

const handleLogout = () => {
  auth.logout()
  router.push('/login')
}
</script>
