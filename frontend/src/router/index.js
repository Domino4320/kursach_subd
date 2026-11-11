import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

import LoginView from '../views/LoginView.vue'
import DashboardView from '../views/DashboardView.vue'
import ProductDetailView from '../views/ProductDetailView.vue'
import SettingsAndBillingView from '../views/SettingsAndBillingView.vue'
import CheckoutEmulatorView from '../views/CheckoutEmulatorView.vue'
import AdminConsoleView from '../views/AdminConsoleView.vue'

const routes = [
  {
    path: '/',
    redirect: '/app/dashboard',
  },
  {
    path: '/login',
    name: 'login',
    component: LoginView,
    meta: { guestOnly: true },
  },
  {
    path: '/app/dashboard',
    name: 'dashboard',
    component: DashboardView,
    meta: { requiresAuth: true },
  },
  {
    path: '/app/product/:id',
    name: 'product-detail',
    component: ProductDetailView,
    meta: { requiresAuth: true },
  },
  {
    path: '/app/settings',
    name: 'settings',
    component: SettingsAndBillingView,
    meta: { requiresAuth: true },
  },
  {
    path: '/checkout/:paymentId',
    name: 'checkout-emulator',
    component: CheckoutEmulatorView,
    meta: { requiresAuth: true },
  },
  {
    path: '/admin',
    name: 'admin-console',
    component: AdminConsoleView,
    meta: { requiresAuth: true, requiresAdmin: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'login' }
  }
  if (to.meta.guestOnly && auth.isAuthenticated) {
    return { name: 'dashboard' }
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return { name: 'dashboard' }
  }
  return true
})

export default router
