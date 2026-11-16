<template>
  <!-- Десктопный левый сайдбар (в стиле референса) -->
  <aside class="hidden lg:flex flex-col items-center justify-between w-[92px] shrink-0 sticky top-0 h-screen py-5 px-2.5 bg-[#F2F4F7] dark:bg-[#0F1318] border-r border-[#D5D9E0] dark:border-[#1E242D] z-40">
    <div class="flex flex-col items-center w-full gap-5">
      <!-- Логотип -->
      <router-link
        to="/app/dashboard"
        class="w-11 h-11 rounded-2xl bg-gradient-to-br from-[#D4A73A] to-[#B0841D] dark:from-[#E5B94C] dark:to-[#C59626] flex items-center justify-center text-white dark:text-[#0B0E11] font-bold text-base shadow-md shadow-[#C59626]/20 hover:scale-105 transition-transform"
        title="PulsePrice"
      >
        PP
      </router-link>

      <!-- Навигация -->
      <nav class="flex flex-col items-center w-full gap-2">
        <router-link
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="w-full py-2.5 px-1.5 rounded-2xl flex flex-col items-center justify-center gap-1 text-[11px] font-medium text-slate-500 dark:text-slate-400 hover:text-[#151922] dark:hover:text-white hover:bg-[#E4E7EC] dark:hover:bg-[#171D26] border border-transparent transition-all"
          active-class="!text-[#B0841D] dark:!text-[#E5B94C] !bg-[#C59626]/10 dark:!bg-[#E5B94C]/10 !border-[#C59626]/50 dark:!border-[#E5B94C]/45 shadow-sm"
        >
          <component :is="item.icon" class="w-5 h-5 stroke-[1.75]" />
          <span class="text-center leading-tight">{{ item.shortLabel }}</span>
        </router-link>

        <router-link
          v-if="auth.isAdmin"
          to="/admin"
          class="w-full mt-1 py-2.5 px-1.5 rounded-2xl flex flex-col items-center justify-center gap-1 text-[11px] font-semibold text-amber-700 dark:text-[#E5B94C] hover:bg-amber-500/10 border border-transparent transition-all"
          active-class="!bg-amber-500/15 !border-amber-500/50 dark:!border-[#E5B94C]/60"
        >
          <ShieldCheck class="w-5 h-5 stroke-[1.75]" />
          <span class="text-center leading-tight">Админ</span>
        </router-link>
      </nav>
    </div>

    <!-- Нижний декоративный акцент -->
    <div class="flex flex-col items-center gap-2 pt-3 border-t border-[#D5D9E0] dark:border-[#1E242D] w-full">
      <div class="w-9 h-9 rounded-full bg-[#C59626]/10 dark:bg-[#E5B94C]/10 border border-[#C59626]/30 dark:border-[#E5B94C]/30 flex items-center justify-center text-[#B0841D] dark:text-[#E5B94C]">
        <Sparkles class="w-4 h-4" />
      </div>
    </div>
  </aside>

  <!-- Мобильная плавающая нижняя панель (как на референсе) -->
  <nav
    v-if="auth.isAuthenticated"
    class="lg:hidden fixed bottom-3 left-3 right-3 z-50 bg-[#F6F7F9]/95 dark:bg-[#141920]/95 backdrop-blur-md border border-[#D5D9E0] dark:border-[#262E3A] rounded-2xl px-2 py-1.5 shadow-xl flex items-center justify-around gap-1"
  >
    <router-link
      v-for="item in navItems"
      :key="'mob-' + item.to"
      :to="item.to"
      class="flex flex-col items-center justify-center gap-0.5 px-2 py-1.5 rounded-xl text-[10px] font-medium text-slate-500 dark:text-slate-400"
      active-class="!text-[#B0841D] dark:!text-[#E5B94C] !bg-[#C59626]/10 dark:!bg-[#E5B94C]/10 font-semibold"
    >
      <component :is="item.icon" class="w-4 h-4 stroke-[1.8]" />
      <span>{{ item.shortLabel }}</span>
    </router-link>

    <router-link
      v-if="auth.isAdmin"
      to="/admin"
      class="flex flex-col items-center justify-center gap-0.5 px-2 py-1.5 rounded-xl text-[10px] font-semibold text-amber-700 dark:text-[#E5B94C]"
      active-class="!bg-amber-500/15"
    >
      <ShieldCheck class="w-4 h-4 stroke-[1.8]" />
      <span>Админ</span>
    </router-link>
  </nav>
</template>

<script setup>
import {
  Package,
  LayoutGrid,
  Bell,
  CreditCard,
  SlidersHorizontal,
  ShieldCheck,
  Sparkles,
} from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const navItems = [
  { to: '/app/dashboard', shortLabel: 'Товары', icon: Package },
  { to: '/app/catalog', shortLabel: 'Каталог', icon: LayoutGrid },
  { to: '/app/alerts', shortLabel: 'Алерты', icon: Bell },
  { to: '/app/billing', shortLabel: 'Тариф', icon: CreditCard },
  { to: '/app/settings', shortLabel: 'Настройки', icon: SlidersHorizontal },
]
</script>
