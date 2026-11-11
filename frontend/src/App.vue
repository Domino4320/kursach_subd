<template>
  <div class="min-h-screen flex flex-col">
    <NavbarTerminal />
    <main class="flex-1">
      <router-view />
    </main>
    <footer class="border-t border-ink bg-paper-card py-4 px-4 mt-12 font-mono text-[11px] text-ink-muted">
      <div class="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
        <span>PULSE//PRICE v2.0 — Курсовой проект по СУБД (PostgreSQL 16 + FastAPI + Redis + Celery + Vue 3)</span>
        <span>Все 27 Use Cases (UC-01..UC-27) реализованы</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import NavbarTerminal from './components/NavbarTerminal.vue'
</script>
