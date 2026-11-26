import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

import LoginView from '../views/LoginView.vue'
import DashboardView from '../views/DashboardView.vue'
import CatalogView from '../views/CatalogView.vue'
import AlertsView from '../views/AlertsView.vue'
import ProductDetailView from '../views/ProductDetailView.vue'
import BillingView from '../views/BillingView.vue'
import SettingsAndBillingView from '../views/SettingsAndBillingView.vue'
import CheckoutEmulatorView from '../views/CheckoutEmulatorView.vue'
import AdminConsoleView from '../views/AdminConsoleView.vue'
import GuideView from '../views/GuideView.vue'

const routes = [
  { path: '/', redirect: '/app/dashboard' },
  { path: '/login', name: 'Login', component: LoginView, meta: { guest: true } },
  { path: '/app/dashboard', name: 'Dashboard', component: DashboardView, meta: { requiresAuth: true } },
  { path: '/app/catalog', name: 'Catalog', component: CatalogView, meta: { requiresAuth: true } },
  { path: '/app/alerts', name: 'Alerts', component: AlertsView, meta: { requiresAuth: true } },
  { path: '/app/product/:id', name: 'ProductDetail', component: ProductDetailView, meta: { requiresAuth: true } },
  { path: '/app/products/:id', redirect: (to) => `/app/product/${to.params.id}` },
  { path: '/app/guide', name: 'Guide', component: GuideView, meta: { requiresAuth: true } },
  { path: '/app/billing', name: 'Billing', component: BillingView, meta: { requiresAuth: true } },
  { path: '/app/settings', name: 'Settings', component: SettingsAndBillingView, meta: { requiresAuth: true } },
  { path: '/app/checkout/:paymentId', name: 'CheckoutEmulator', component: CheckoutEmulatorView, meta: { requiresAuth: true } },
  { path: '/admin', name: 'AdminConsole', component: AdminConsoleView, meta: { requiresAuth: true, requiresAdmin: true } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to, from, next) => {
  const auth = useAuthStore()
  if (auth.accessToken && !auth.user) {
    await auth.fetchMe()
  }
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return next('/login')
  }
  if (to.meta.requiresAdmin && !auth.isAdmin) {
    return next('/app/dashboard')
  }
  if (to.meta.guest && auth.isAuthenticated) {
    return next('/app/dashboard')
  }
  next()
})

export default router
