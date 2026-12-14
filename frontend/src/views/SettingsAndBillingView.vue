<template>
  <div class="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
    <div>
      <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 dark:text-white tracking-tight">
        Настройки профиля и интеграций
      </h1>
      <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
        Управляйте параметрами аккаунта, безопасностью, пунктом выдачи и уведомлениями в Telegram
      </p>
    </div>

    <div class="saas-card p-6">
      <h2 class="text-lg font-semibold text-slate-900 dark:text-white mb-4">Личные данные</h2>
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 min-w-0">
          <div class="text-xs text-slate-500 dark:text-slate-400">Электронная почта</div>
          <div class="mt-1 font-semibold text-slate-900 dark:text-white truncate" :title="auth.user?.email">{{ auth.user?.email }}</div>
          <div class="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600 dark:text-emerald-400">
            <svg class="w-3.5 h-3.5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.5">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
            </svg>
            Почта подтверждена
          </div>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 min-w-0">
          <div class="text-xs text-slate-500 dark:text-slate-400">Имя пользователя</div>
          <div class="mt-1 font-semibold text-slate-900 dark:text-white truncate">{{ auth.user?.full_name || 'Не указано' }}</div>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 min-w-0">
          <div class="text-xs text-slate-500 dark:text-slate-400">Текущий тариф</div>
          <div class="mt-1 font-semibold text-indigo-600 dark:text-indigo-400">
            {{ auth.isAdmin ? 'Администратор' : (auth.user?.role?.name || 'Базовый (Free)') }}
          </div>
          <div v-if="auth.isAdmin" class="mt-1 text-xs text-emerald-600 dark:text-emerald-400 font-medium">
            Полный доступ ко всем функциям
          </div>
          <router-link v-else to="/app/billing" class="mt-1 inline-block text-xs text-slate-500 hover:text-indigo-600 dark:hover:text-indigo-400 underline">
            Управление подпиской →
          </router-link>
        </div>

        <div class="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
          <div class="text-xs text-slate-500 dark:text-slate-400">Тема оформления</div>
          <div class="mt-2 flex items-center gap-2">
            <button
              @click="auth.toggleTheme()"
              class="btn-secondary text-xs py-1.5 px-3 w-full justify-center"
            >
              {{ auth.theme === 'dark' ? '🌙 Тёмная тема' : '☀️ Светлая тема' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="saas-card p-6 space-y-5">
      <div>
        <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Безопасность и учётные данные</h2>
        <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Смена пароля и адреса электронной почты с подтверждением через текущую почту
        </p>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form @submit.prevent="submitPasswordChange" novalidate class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800 space-y-4">
          <div class="text-sm font-semibold text-slate-900 dark:text-white">Смена пароля</div>

          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Текущий пароль</label>
            <PasswordInput
              v-model="pwdForm.currentPassword"
              @input="onPwdFieldInput('currentPassword')"
              :maxlength="128"
              placeholder="Введите текущий пароль"
              input-class="!py-2 !text-xs"
            />
            <p v-if="pwdErrors.currentPassword" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ pwdErrors.currentPassword }}
            </p>
          </div>

          <div>
            <div class="flex items-center justify-between mb-1">
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Новый пароль</label>
              <span
                class="text-[11px] font-mono"
                :class="pwdForm.newPassword.length > FIELD_LIMITS.password.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
              >
                {{ pwdForm.newPassword.length }} / {{ FIELD_LIMITS.password.max }}
              </span>
            </div>
            <PasswordInput
              v-model="pwdForm.newPassword"
              @input="onPwdFieldInput('newPassword')"
              :maxlength="128"
              placeholder="Минимум 8 символов, латинские буквы и цифры"
              input-class="!py-2 !text-xs"
            />
            <p v-if="pwdErrors.newPassword" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ pwdErrors.newPassword }}
            </p>
          </div>

          <div class="p-3 rounded-xl bg-white dark:bg-slate-900/70 border border-slate-200/80 dark:border-slate-800 space-y-2">
            <div class="flex items-center justify-between text-xs">
              <span class="text-slate-500 dark:text-slate-400">Надёжность нового пароля:</span>
              <span :class="newPwdStrengthMeta.textColor" class="font-semibold">{{ newPwdStrengthMeta.label }}</span>
            </div>

            <div class="grid grid-cols-4 gap-1.5">
              <div
                v-for="n in 4"
                :key="n"
                class="h-1.5 rounded-full transition-colors duration-200"
                :class="n <= newPwdScore ? newPwdStrengthMeta.barColor : 'bg-slate-200 dark:bg-slate-700'"
              ></div>
            </div>

            <ul class="grid grid-cols-2 gap-1.5 text-[11px] pt-1">
              <li :class="newPwdLengthClass" class="flex items-center gap-1">
                <span>{{ newPwdChecks.length ? '✓' : '•' }}</span> 8–64 символа
              </li>
              <li :class="newPwdChecks.letters ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
                <span>{{ newPwdChecks.letters ? '✓' : '•' }}</span> Заглавные и строчные
              </li>
              <li :class="newPwdChecks.digits ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
                <span>{{ newPwdChecks.digits ? '✓' : '•' }}</span> Минимум одна цифра
              </li>
              <li :class="newPwdChecks.special ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-400 dark:text-slate-500'" class="flex items-center gap-1">
                <span>{{ newPwdChecks.special ? '✓' : '•' }}</span> Спецсимвол (!@#$%)
              </li>
            </ul>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Подтверждение нового пароля</label>
            <PasswordInput
              v-model="pwdForm.confirmPassword"
              @input="onPwdFieldInput('confirmPassword')"
              :maxlength="128"
              placeholder="Повторите новый пароль"
              input-class="!py-2 !text-xs"
            />
            <p v-if="pwdErrors.confirmPassword" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
              {{ pwdErrors.confirmPassword }}
            </p>
          </div>

          <button type="submit" :disabled="savingPwd" class="btn-primary text-xs py-2 px-4">
            {{ savingPwd ? 'Сохранение...' : 'Обновить пароль' }}
          </button>
        </form>

        <div class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-sm font-semibold text-slate-900 dark:text-white">Смена электронной почты</div>
            <span class="text-[11px] text-slate-500 dark:text-slate-400 truncate max-w-[220px]">
              Текущая: <strong class="text-slate-700 dark:text-slate-200">{{ auth.user?.email }}</strong>
            </span>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span
              class="px-2 py-0.5 rounded-full font-medium"
              :class="emailStep === 'request'
                ? 'bg-indigo-600 text-white'
                : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'"
            >
              1. Почта
            </span>
            <span class="text-slate-400">→</span>
            <span
              class="px-2 py-0.5 rounded-full font-medium"
              :class="emailStep === 'verify_old' ? 'bg-indigo-600 text-white' : emailStep === 'verify_new' ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : 'bg-slate-200 dark:bg-slate-800 text-slate-500'"
            >
              2. Старая почта
            </span>
            <span class="text-slate-400">→</span>
            <span
              class="px-2 py-0.5 rounded-full font-medium"
              :class="emailStep === 'verify_new'
                ? 'bg-indigo-600 text-white'
                : 'bg-slate-200 dark:bg-slate-800 text-slate-500'"
            >
              3. Новая почта
            </span>
          </div>

          <form v-if="emailStep === 'request'" @submit.prevent="requestEmailChange" novalidate class="space-y-4">
            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Новая электронная почта</label>
                <span
                  v-if="emailForm.newEmail.length > 200"
                  class="text-[11px] font-mono"
                  :class="emailForm.newEmail.length > FIELD_LIMITS.email.max ? 'text-rose-600 dark:text-rose-400 font-semibold' : 'text-slate-400'"
                >
                  {{ emailForm.newEmail.length }} / {{ FIELD_LIMITS.email.max }}
                </span>
              </div>
              <input
                v-model="emailForm.newEmail"
                @input="emailErrors.newEmail = ''"
                type="email"
                maxlength="300"
                placeholder="new-email@example.com"
                class="input-field !py-2 !text-xs"
              />
              <p v-if="emailErrors.newEmail" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ emailErrors.newEmail }}
              </p>
            </div>

            <div>
              <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Текущий пароль</label>
              <PasswordInput
                v-model="emailForm.currentPassword"
                @input="onEmailPwdInput"
                :maxlength="128"
                placeholder="Для подтверждения личности"
                input-class="!py-2 !text-xs"
              />
              <p v-if="emailErrors.currentPassword" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ emailErrors.currentPassword }}
              </p>
            </div>

            <button type="submit" :disabled="requestingEmail" class="btn-primary text-xs py-2 px-4">
              {{ requestingEmail ? 'Отправка кода...' : 'Отправить код на старую почту' }}
            </button>
          </form>

          <form v-else-if="emailStep === 'verify_old'" @submit.prevent="verifyOldEmailCode" novalidate class="space-y-4">
            <div class="p-3 rounded-xl bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200/70 dark:border-indigo-800/60 text-xs text-slate-700 dark:text-slate-200 space-y-1">
              <div>
                <strong>Шаг 1:</strong> Мы отправили 6-значный код на вашу текущую (старую) почту
                <strong>{{ pendingOldEmail }}</strong>.
              </div>
              <div class="text-slate-500 dark:text-slate-400">
                После подтверждения старой почты мы отправим код на новый адрес <strong class="text-slate-900 dark:text-white">{{ pendingNewEmail }}</strong>.
              </div>
            </div>

            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Код со старой почты</label>
                <span class="text-[11px] font-mono text-slate-400">{{ emailCode.length }} / 6</span>
              </div>
              <input
                v-model="emailCode"
                @input="emailErrors.code = ''"
                type="text"
                inputmode="numeric"
                maxlength="6"
                placeholder="123456"
                class="input-field !py-2 text-center font-mono text-base tracking-[0.35em]"
              />
              <p v-if="emailErrors.code" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ emailErrors.code }}
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button type="submit" :disabled="verifyingOldEmail" class="btn-primary text-xs py-2 px-4">
                {{ verifyingOldEmail ? 'Проверка...' : 'Подтвердить старую почту' }}
              </button>
              <button type="button" @click="requestEmailChange" :disabled="requestingEmail" class="btn-secondary text-xs py-2 px-3">
                {{ requestingEmail ? 'Отправка...' : 'Отправить повторно' }}
              </button>
              <button type="button" @click="cancelEmailChangeStep" class="text-xs text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 px-2 py-1">
                Отмена
              </button>
            </div>
          </form>

          <form v-else @submit.prevent="confirmEmailChange" novalidate class="space-y-4">
            <div class="p-3 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200/70 dark:border-emerald-800/60 text-xs text-slate-700 dark:text-slate-200 space-y-1">
              <div class="font-semibold text-emerald-700 dark:text-emerald-300">
                ✓ Старая почта подтверждена!
              </div>
              <div>
                <strong>Шаг 2:</strong> Введите 6-значный код, отправленный на вашу новую почту
                <strong>{{ pendingNewEmail }}</strong>, чтобы завершить смену адреса.
              </div>
            </div>

            <div>
              <div class="flex items-center justify-between mb-1">
                <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">Код с новой почты</label>
                <span class="text-[11px] font-mono text-slate-400">{{ newEmailCode.length }} / 6</span>
              </div>
              <input
                v-model="newEmailCode"
                @input="emailErrors.newCode = ''"
                type="text"
                inputmode="numeric"
                maxlength="6"
                placeholder="123456"
                class="input-field !py-2 text-center font-mono text-base tracking-[0.35em]"
              />
              <p v-if="emailErrors.newCode" class="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                {{ emailErrors.newCode }}
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <button type="submit" :disabled="confirmingEmail" class="btn-primary text-xs py-2 px-4">
                {{ confirmingEmail ? 'Подтверждение...' : 'Подтвердить новую почту' }}
              </button>
              <button type="button" @click="resendNewEmailCode" :disabled="resendingNewEmail" class="btn-secondary text-xs py-2 px-3">
                {{ resendingNewEmail ? 'Отправка...' : 'Отправить повторно' }}
              </button>
              <button type="button" @click="cancelEmailChangeStep" class="text-xs text-slate-500 hover:text-slate-700 dark:hover:text-slate-300 px-2 py-1">
                Отмена
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <div class="saas-card p-6 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Пункт выдачи заказов (ПВЗ) Wildberries</h2>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Настройте свой город и конкретный адрес ПВЗ Wildberries — этот адрес используется для точного расчёта цен при добавлении новых товаров.
          </p>
        </div>
        <button
          type="button"
          @click="savePvzSettings"
          :disabled="savingPvz"
          class="btn-primary text-xs py-2 px-4 shrink-0"
        >
          {{ savingPvz ? 'Сохранение...' : 'Сохранить ПВЗ' }}
        </button>
      </div>

      <div class="grid grid-cols-1 gap-6">
        <div
          v-for="mp in ['wb']"
          :key="mp"
          class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800 space-y-4"
        >
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span
                class="px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wide bg-purple-500/15 text-purple-700 dark:text-purple-300 border border-purple-500/25"
              >
                Wildberries
              </span>
              <span class="text-xs text-slate-500 dark:text-slate-400">
                ПВЗ по умолчанию
              </span>
            </div>
            <button
              v-if="pvzForms[mp].pvz_address"
              type="button"
              @click="clearPvz(mp)"
              class="text-xs text-slate-400 hover:text-rose-500 font-medium"
              title="Сбросить до стандартного ПВЗ города"
            >
              Сбросить ✕
            </button>
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
              Страна и город
            </label>
            <select
              v-model="pvzForms[mp].region_code"
              @change="onPvzRegionChange(mp)"
              class="input-field !py-2 !text-xs"
            >
              <option v-for="reg in regionsList" :key="reg.code" :value="reg.code">
                {{ reg.country }} — {{ reg.city }}
              </option>
            </select>
          </div>

          <div class="space-y-2">
            <label class="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Поиск конкретного адреса ПВЗ
            </label>
            <div class="flex gap-2">
              <input
                v-model="pvzSearch[mp].query"
                @keydown.enter.prevent="searchPvzFor(mp)"
                type="text"
                maxlength="120"
                placeholder="Улица или номер дома (напр. Притыцкого)..."
                class="input-field !py-2 !text-xs flex-1"
              />
              <button
                type="button"
                @click="searchPvzFor(mp)"
                :disabled="pvzSearch[mp].loading"
                class="btn-secondary !py-2 !px-3.5 !text-xs shrink-0"
              >
                {{ pvzSearch[mp].loading ? 'Поиск...' : 'Найти' }}
              </button>
            </div>
          </div>

          <div
            v-if="pvzSearch[mp].searched"
            class="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 overflow-hidden"
          >
            <div class="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700 flex items-center justify-between text-[11px] text-slate-500">
              <span>Найдено: {{ pvzSearch[mp].results.length }}</span>
              <button type="button" @click="pvzSearch[mp].searched = false" class="hover:text-slate-800 dark:hover:text-white">
                Скрыть ✕
              </button>
            </div>
            <div v-if="pvzSearch[mp].results.length === 0" class="p-3 text-xs text-slate-500 text-center">
              Ничего не найдено. Попробуйте другую улицу.
            </div>
            <div v-else class="max-h-44 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
              <button
                v-for="pt in pvzSearch[mp].results"
                :key="pt.id"
                type="button"
                @click="selectPvzFor(mp, pt)"
                class="w-full px-3 py-2 text-left text-xs hover:bg-indigo-50 dark:hover:bg-indigo-950/40 flex items-center justify-between gap-2 transition-colors"
                :class="pvzForms[mp].pvz_address === pt.address ? 'bg-indigo-50 dark:bg-indigo-950/50 font-semibold' : ''"
              >
                <span class="truncate text-slate-800 dark:text-slate-100">📍 {{ pt.address }}</span>
                <span v-if="pt.rating" class="text-[11px] text-amber-500 shrink-0">★ {{ pt.rating }}</span>
              </button>
            </div>
          </div>

          <div class="px-3 py-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-xs">
            <span class="text-slate-400 mr-1">Текущий ПВЗ:</span>
            <span class="font-medium text-slate-900 dark:text-white">
              📍 {{ pvzForms[mp].pvz_address || `Стандартный ПВЗ (${regionLabel(pvzForms[mp].region_code)})` }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <div class="saas-card p-6 space-y-5 overflow-hidden">
      <div class="flex flex-col md:flex-row md:items-start justify-between gap-4">
        <div class="flex items-start gap-3.5 min-w-0 flex-1">
          <div class="w-11 h-11 rounded-2xl bg-sky-500/10 text-sky-600 dark:text-sky-400 flex items-center justify-center shrink-0">
            <svg class="w-6 h-6" fill="currentColor" viewBox="0 0 24 24">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69a.2.2 0 00-.05-.18c-.06-.05-.14-.03-.21-.02-.09.02-1.49.95-4.22 2.79-.4.27-.76.41-1.08.4-.36-.01-1.04-.2-1.55-.37-.63-.2-1.12-.31-1.08-.66.02-.18.27-.36.74-.55 2.92-1.27 4.86-2.11 5.83-2.51 2.78-1.16 3.35-1.36 3.73-1.36.08 0 .27.02.39.12.1.08.13.19.14.27-.01.06.01.24 0 .38z"/>
            </svg>
          </div>
          <div class="min-w-0">
            <h2 class="text-lg font-semibold text-slate-900 dark:text-white">Уведомления в Telegram</h2>
            <p class="text-sm text-slate-500 dark:text-slate-400">
              Получайте мгновенные сообщения в мессенджер, как только цена выбранного товара достигнет вашей цели.
            </p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2 shrink-0 md:justify-end max-w-full">
          <span
            class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold max-w-full"
            :class="auth.user?.telegram_linked
              ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60'
              : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400'"
          >
            <span class="w-2 h-2 rounded-full shrink-0" :class="auth.user?.telegram_linked ? 'bg-emerald-500' : 'bg-slate-400'"></span>
            <span class="truncate">{{ auth.user?.telegram_linked ? 'Telegram подключён' : 'Не подключен' }}</span>
          </span>

          <button
            v-if="auth.user?.telegram_linked"
            @click="unlinkTelegram"
            :disabled="unlinkingTg"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-medium text-rose-600 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-900/60 hover:bg-rose-100 dark:hover:bg-rose-900/80 transition-colors shrink-0 whitespace-nowrap"
          >
            {{ unlinkingTg ? 'Отвязка...' : 'Отвязать' }}
          </button>
        </div>
      </div>

      <div class="p-5 rounded-2xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/70 dark:border-slate-800 space-y-4">
        <div class="text-sm font-semibold text-slate-900 dark:text-white">
          Привязка через Telegram-бота
        </div>
        <p class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
          Сгенерируйте персональный код привязки. Команда автоматически скопируется в буфер обмена — отправьте её нашему Telegram-боту:
        </p>
        <div class="flex flex-wrap items-center gap-3">
          <button @click="generateToken" :disabled="loadingToken" class="btn-primary text-xs py-2 px-4">
            {{ loadingToken ? 'Создание кода...' : 'Получить код привязки' }}
          </button>
        </div>

        <div v-if="tgTokenData" class="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-indigo-200 dark:border-indigo-800/60 space-y-2.5">
          <div class="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>Отправьте боту команду:</span>
            <span v-if="copySuccess" class="text-emerald-600 dark:text-emerald-400 font-semibold flex items-center gap-1 text-[11px]">
              <Check class="w-3.5 h-3.5" />
              Скопировано в буфер!
            </span>
          </div>

          <div
            @click="copyCommand(tgTokenData.command_to_send)"
            title="Нажмите, чтобы скопировать в буфер"
            class="group cursor-pointer p-2.5 rounded-lg bg-indigo-50/60 dark:bg-indigo-950/40 border border-indigo-100 dark:border-indigo-900/60 flex items-center justify-between gap-2 hover:bg-indigo-100/60 dark:hover:bg-indigo-900/40 transition-colors"
          >
            <code class="font-mono text-xs font-bold text-indigo-600 dark:text-indigo-400 select-all break-all">
              {{ tgTokenData.command_to_send }}
            </code>
            <button
              type="button"
              @click.stop="copyCommand(tgTokenData.command_to_send)"
              class="shrink-0 text-indigo-600 dark:text-indigo-400 text-xs flex items-center gap-1 font-medium hover:underline"
            >
              <Copy class="w-3.5 h-3.5" />
              <span>{{ copySuccess ? 'Скопировано' : 'Копировать' }}</span>
            </button>
          </div>

          <div class="pt-0.5">
            <a
              v-if="tgTokenData.deep_link_url"
              :href="tgTokenData.deep_link_url"
              target="_blank"
              rel="noopener"
              class="inline-flex items-center gap-1.5 text-xs text-indigo-600 dark:text-indigo-400 font-semibold hover:underline"
            >
              Открыть бота сразу в Telegram →
            </a>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { Copy, Check } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import PasswordInput from '../components/PasswordInput.vue'
import {
  FIELD_LIMITS,
  NON_LATIN_PASSWORD_ERROR,
  hasNonLatinPasswordChars,
  validatePassword,
  validateLoginPassword,
  validateEmail,
  validateCode,
  validatePvzQuery,
  extractApiError,
} from '../utils/validation'
import api from '../api/client'

const auth = useAuthStore()
const toast = useToast()

const tgTokenData = ref(null)
const loadingToken = ref(false)
const copySuccess = ref(false)
const unlinkingTg = ref(false)

const pwdForm = reactive({
  currentPassword: '',
  newPassword: '',
  confirmPassword: '',
})
const pwdErrors = reactive({
  currentPassword: '',
  newPassword: '',
  confirmPassword: '',
})
const savingPwd = ref(false)

function onPwdFieldInput(field) {
  if (hasNonLatinPasswordChars(pwdForm[field])) {
    pwdErrors[field] = NON_LATIN_PASSWORD_ERROR
  } else {
    pwdErrors[field] = ''
  }
}

function onEmailPwdInput() {
  if (hasNonLatinPasswordChars(emailForm.currentPassword)) {
    emailErrors.currentPassword = NON_LATIN_PASSWORD_ERROR
  } else {
    emailErrors.currentPassword = ''
  }
}

const newPwdChecks = computed(() => {
  const p = pwdForm.newPassword || ''
  const validChars = !hasNonLatinPasswordChars(p)
  return {
    length: validChars && p.length >= FIELD_LIMITS.password.min && p.length <= FIELD_LIMITS.password.max,
    letters: validChars && /[a-z]/.test(p) && /[A-Z]/.test(p),
    digits: validChars && /\d/.test(p),
    special: validChars && /[^A-Za-z0-9]/.test(p),
  }
})

const newPwdLengthClass = computed(() => {
  if (newPwdChecks.value.length) return 'text-emerald-600 dark:text-emerald-400'
  if (pwdForm.newPassword.length > FIELD_LIMITS.password.max) return 'text-rose-600 dark:text-rose-400'
  return 'text-slate-400 dark:text-slate-500'
})

const newPwdScore = computed(() => {
  const p = pwdForm.newPassword || ''
  if (!p || hasNonLatinPasswordChars(p)) return 0
  let s = 0
  if (newPwdChecks.value.length) s++
  if (/[A-Za-z]/.test(p) && newPwdChecks.value.digits) s++
  if (newPwdChecks.value.letters) s++
  if (newPwdChecks.value.special || p.length >= 12) s++
  return s
})

const newPwdStrengthMeta = computed(() => {
  const s = newPwdScore.value
  if (s <= 1) return { label: 'Слабый', barColor: 'bg-rose-500', textColor: 'text-rose-500' }
  if (s === 2) return { label: 'Средний', barColor: 'bg-amber-500', textColor: 'text-amber-500' }
  if (s === 3) return { label: 'Хороший', barColor: 'bg-emerald-500', textColor: 'text-emerald-500' }
  return { label: 'Надежный', barColor: 'bg-emerald-600', textColor: 'text-emerald-600 dark:text-emerald-400' }
})

const emailStep = ref('request')
const emailForm = reactive({
  newEmail: '',
  currentPassword: '',
})
const emailCode = ref('')
const newEmailCode = ref('')
const pendingOldEmail = ref('')
const pendingNewEmail = ref('')
const emailErrors = reactive({
  newEmail: '',
  currentPassword: '',
  code: '',
  newCode: '',
})
const requestingEmail = ref(false)
const verifyingOldEmail = ref(false)
const resendingNewEmail = ref(false)
const confirmingEmail = ref(false)

async function submitPasswordChange() {
  pwdErrors.currentPassword = validateLoginPassword(pwdForm.currentPassword)
  pwdErrors.newPassword = validatePassword(pwdForm.newPassword, { label: 'Новый пароль' })
  if (!pwdErrors.newPassword && pwdForm.newPassword === pwdForm.currentPassword) {
    pwdErrors.newPassword = 'Новый пароль не должен совпадать с текущим'
  }
  pwdErrors.confirmPassword = ''
  if (!pwdForm.confirmPassword) {
    pwdErrors.confirmPassword = 'Повторите новый пароль'
  } else if (pwdForm.confirmPassword !== pwdForm.newPassword) {
    pwdErrors.confirmPassword = 'Пароли не совпадают'
  }

  if (pwdErrors.currentPassword || pwdErrors.newPassword || pwdErrors.confirmPassword) {
    return
  }

  savingPwd.value = true
  try {
    const { data } = await api.post('/auth/change-password', {
      current_password: pwdForm.currentPassword,
      new_password: pwdForm.newPassword,
    })
    toast.success(data.message || 'Пароль успешно изменён')
    pwdForm.currentPassword = ''
    pwdForm.newPassword = ''
    pwdForm.confirmPassword = ''
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось изменить пароль'))
  } finally {
    savingPwd.value = false
  }
}

async function requestEmailChange() {
  emailErrors.newEmail = validateEmail(emailForm.newEmail, 'Новая электронная почта')
  if (!emailErrors.newEmail && emailForm.newEmail.trim().toLowerCase() === String(auth.user?.email || '').toLowerCase()) {
    emailErrors.newEmail = 'Новая почта совпадает с текущей'
  }
  emailErrors.currentPassword = validateLoginPassword(emailForm.currentPassword)

  if (emailErrors.newEmail || emailErrors.currentPassword) {
    return
  }

  requestingEmail.value = true
  try {
    const { data } = await api.post('/auth/change-email/request', {
      new_email: emailForm.newEmail.trim(),
      current_password: emailForm.currentPassword,
    })
    pendingOldEmail.value = data.old_email || auth.user?.email || ''
    pendingNewEmail.value = data.new_email || emailForm.newEmail.trim()
    emailCode.value = ''
    newEmailCode.value = ''
    emailErrors.code = ''
    emailErrors.newCode = ''
    emailStep.value = 'verify_old'
    toast.success(data.message || 'Код подтверждения отправлен на текущую почту')
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось отправить код подтверждения'))
  } finally {
    requestingEmail.value = false
  }
}

async function verifyOldEmailCode() {
  emailErrors.code = validateCode(emailCode.value)
  if (emailErrors.code) return

  verifyingOldEmail.value = true
  try {
    const { data } = await api.post('/auth/change-email/verify-old', {
      code: emailCode.value.trim(),
    })
    newEmailCode.value = ''
    emailErrors.newCode = ''
    emailStep.value = 'verify_new'
    toast.success(data.message || 'Старая почта подтверждена! Введите код с новой почты.')
  } catch (e) {
    toast.error(extractApiError(e, 'Неверный код со старой почты'))
  } finally {
    verifyingOldEmail.value = false
  }
}

async function resendNewEmailCode() {
  resendingNewEmail.value = true
  try {
    const { data } = await api.post('/auth/change-email/resend-new')
    toast.success(data.message || 'Новый код отправлен на новую почту')
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось отправить код повторно'))
  } finally {
    resendingNewEmail.value = false
  }
}

async function confirmEmailChange() {
  emailErrors.newCode = validateCode(newEmailCode.value)
  if (emailErrors.newCode) return

  confirmingEmail.value = true
  try {
    const { data } = await api.post('/auth/change-email/confirm', {
      code: newEmailCode.value.trim(),
    })
    await auth.fetchMe()
    toast.success(data.message || 'Новая электронная почта подтверждена и сохранена')
    emailStep.value = 'request'
    emailForm.newEmail = ''
    emailForm.currentPassword = ''
    emailCode.value = ''
    newEmailCode.value = ''
    pendingOldEmail.value = ''
    pendingNewEmail.value = ''
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось подтвердить новую почту'))
  } finally {
    confirmingEmail.value = false
  }
}

function cancelEmailChangeStep() {
  emailStep.value = 'request'
  emailCode.value = ''
  newEmailCode.value = ''
  emailErrors.code = ''
  emailErrors.newCode = ''
}

async function copyCommand(cmd) {
  if (!cmd) return
  try {
    await navigator.clipboard.writeText(cmd)
    copySuccess.value = true
    setTimeout(() => {
      copySuccess.value = false
    }, 3000)
  } catch (e) {
    console.error('Clipboard copy error:', e)
  }
}

async function unlinkTelegram() {
  if (!auth.user?.telegram_linked) return
  if (!confirm('Вы уверены, что хотите отвязать Telegram? Уведомления перестанут поступать.')) return
  unlinkingTg.value = true
  try {
    const { data } = await api.post('/auth/telegram/unlink-me')
    await auth.fetchMe()
    tgTokenData.value = null
    toast.success(data.message || 'Telegram успешно отвязан от вашего аккаунта!')
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось отвязать Telegram'))
  } finally {
    unlinkingTg.value = false
  }
}

const regionsList = ref([
  { code: 'by_minsk', country: 'Беларусь', city: 'Минск' },
  { code: 'by_brest', country: 'Беларусь', city: 'Брест' },
  { code: 'by_grodno', country: 'Беларусь', city: 'Гродно' },
  { code: 'by_gomel', country: 'Беларусь', city: 'Гомель' },
  { code: 'by_vitebsk', country: 'Беларусь', city: 'Витебск' },
  { code: 'by_mogilev', country: 'Беларусь', city: 'Могилёв' },
  { code: 'ru_moscow', country: 'Россия', city: 'Москва' },
  { code: 'ru_spb', country: 'Россия', city: 'Санкт-Петербург' },
  { code: 'ru_kazan', country: 'Россия', city: 'Казань' },
  { code: 'ru_ekb', country: 'Россия', city: 'Екатеринбург' },
  { code: 'ru_novosibirsk', country: 'Россия', city: 'Новосибирск' },
  { code: 'ru_krasnodar', country: 'Россия', city: 'Краснодар' },
  { code: 'kz_almaty', country: 'Казахстан', city: 'Алматы' },
  { code: 'kz_astana', country: 'Казахстан', city: 'Астана' },
])

const pvzForms = reactive({
  wb: { region_code: 'by_minsk', custom_dest: null, pvz_address: '' },
})
const pvzSearch = reactive({
  wb: { query: '', results: [], loading: false, searched: false },
})
const savingPvz = ref(false)

function regionLabel(code) {
  const r = regionsList.value.find((x) => x.code === code)
  return r ? `${r.country}, ${r.city}` : 'Минск'
}

function hydratePvzFromUser() {
  const saved = auth.user?.pvz_settings || {}
  for (const mp of ['wb']) {
    const s = saved[mp]
    if (s && s.region_code) {
      pvzForms[mp].region_code = s.region_code
      pvzForms[mp].custom_dest = s.custom_dest ?? null
      pvzForms[mp].pvz_address = s.pvz_address || ''
    } else {
      pvzForms[mp].region_code = 'by_minsk'
      pvzForms[mp].custom_dest = null
      pvzForms[mp].pvz_address = ''
    }
  }
}

async function searchPvzFor(mp) {
  const q = pvzSearch[mp].query.trim()
  const errText = validatePvzQuery(q)
  if (errText) {
    toast.error(errText)
    return
  }
  pvzSearch[mp].loading = true
  try {
    const { data } = await api.get('/products/pvz', {
      params: { region_code: pvzForms[mp].region_code, q, limit: 40 },
    })
    pvzSearch[mp].results = Array.isArray(data) ? data : []
    pvzSearch[mp].searched = true
  } catch (e) {
    pvzSearch[mp].results = []
    pvzSearch[mp].searched = true
    toast.error(extractApiError(e, 'Не удалось выполнить поиск ПВЗ'))
  } finally {
    pvzSearch[mp].loading = false
  }
}

function selectPvzFor(mp, pt) {
  pvzForms[mp].custom_dest = pt.dest
  pvzForms[mp].pvz_address = pt.address
  pvzSearch[mp].searched = false
}

function clearPvz(mp) {
  pvzForms[mp].custom_dest = null
  pvzForms[mp].pvz_address = ''
}

function onPvzRegionChange(mp) {
  pvzSearch[mp].query = ''
  pvzSearch[mp].results = []
  pvzSearch[mp].searched = false
  clearPvz(mp)
}

async function savePvzSettings() {
  savingPvz.value = true
  try {
    await api.put('/auth/pvz-settings', {
      wb: { ...pvzForms.wb },
    })
    await auth.fetchMe()
    toast.success('Настройки ПВЗ для Wildberries успешно сохранены!')
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось сохранить настройки ПВЗ'))
  } finally {
    savingPvz.value = false
  }
}

async function generateToken() {
  loadingToken.value = true
  try {
    const { data } = await api.post('/auth/telegram/bind-token')
    tgTokenData.value = data
    await copyCommand(data.command_to_send)
    toast.success('Код привязки создан и скопирован в буфер обмена')
  } catch (e) {
    toast.error(extractApiError(e, 'Не удалось создать код привязки'))
  } finally {
    loadingToken.value = false
  }
}

onMounted(async () => {
  await auth.fetchMe()
  hydratePvzFromUser()
  try {
    const { data } = await api.get('/products/regions')
    if (Array.isArray(data) && data.length > 0) {
      regionsList.value = data
    }
  } catch (_) {}
})
</script>
