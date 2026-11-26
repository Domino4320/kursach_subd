<template>
  <div class="space-y-6 max-w-4xl">
    <!-- Шапка справочника -->
    <div class="saas-card p-6 sm:p-8 relative overflow-hidden">
      <div class="flex items-start gap-4">
        <div class="w-11 h-11 rounded-2xl bg-gradient-to-br from-[#D4A73A] to-[#B0841D] dark:from-[#E5B94C] dark:to-[#C59626] text-white dark:text-[#0B0E11] flex items-center justify-center shrink-0 shadow-sm">
          <BookOpen class="w-5 h-5 stroke-[2]" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="text-[11px] font-semibold uppercase tracking-widest text-[#B0841D] dark:text-[#E5B94C]">
            Руководство пользователя
          </div>
          <h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white mt-0.5">
            Что значат показатели в PulsePrice
          </h1>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1.5 leading-relaxed max-w-2xl">
            Короткая и понятная расшифровка всех индексов, графиков и подсказок — чтобы быстро понимать, когда цена действительно удачная, а когда лучше подождать.
          </p>
        </div>
      </div>

      <!-- Навигация по разделам -->
      <div class="flex flex-wrap gap-2 mt-6 pt-5 border-t border-slate-200/80 dark:border-slate-800">
        <button
          v-for="sec in sections"
          :key="sec.id"
          @click="scrollTo(sec.id)"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium bg-slate-50 dark:bg-[#141920] border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 hover:border-[#C59626] dark:hover:border-[#E5B94C] hover:text-[#B0841D] dark:hover:text-[#E5B94C] transition-colors"
        >
          <component :is="sec.icon" class="w-3.5 h-3.5 stroke-[1.9]" />
          <span>{{ sec.label }}</span>
        </button>
      </div>
    </div>

    <!-- 1. Индекс выгоды аналогов -->
    <section id="benefit-index" class="saas-card p-6 sm:p-7 space-y-5 scroll-mt-6">
      <div class="flex items-start gap-3.5">
        <div class="w-10 h-10 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400 border border-emerald-200/70 dark:border-emerald-800/50 flex items-center justify-center shrink-0">
          <Scale class="w-5 h-5 stroke-[1.8]" />
        </div>
        <div>
          <h2 class="text-base sm:text-lg font-bold text-slate-900 dark:text-white">Индекс выгоды аналогов</h2>
          <p class="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
            Общая оценка похожего товара от <strong>0 до 100</strong> по сравнению с тем, который вы сейчас смотрите.
            Чем выше число — тем удачнее замена. Учитываются три вещи: насколько аналог дешевле, какой у него рейтинг и много ли отзывов.
          </p>
        </div>
      </div>

      <!-- Визуальная шкала 0-100 -->
      <div class="space-y-2 pt-1">
        <div class="h-2.5 w-full rounded-full overflow-hidden flex bg-slate-100 dark:bg-slate-800">
          <div class="w-[40%] bg-rose-400/80 dark:bg-rose-500/70" title="0–39: Невыгодно"></div>
          <div class="w-[15%] bg-slate-300 dark:bg-slate-600" title="40–54: Сопоставимо"></div>
          <div class="w-[15%] bg-teal-400 dark:bg-teal-500" title="55–69: Выгоднее"></div>
          <div class="w-[30%] bg-emerald-500 dark:bg-emerald-400" title="70–100: Отличная выгода"></div>
        </div>
        <div class="flex justify-between text-[11px] font-mono text-slate-400">
          <span>0</span>
          <span>40</span>
          <span>55</span>
          <span>70</span>
          <span>100</span>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="flex items-center justify-between gap-2">
            <span class="inline-flex items-center gap-2 font-bold text-slate-900 dark:text-white">
              <span class="w-2.5 h-2.5 rounded-full bg-emerald-500"></span>
              70 – 100
            </span>
            <span class="px-2 py-0.5 rounded-md font-semibold bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300">
              Отличная выгода
            </span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Заметно дешевле текущего товара при хорошем рейтинге и проверенных отзывах. Лучший вариант для экономии.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="flex items-center justify-between gap-2">
            <span class="inline-flex items-center gap-2 font-bold text-slate-900 dark:text-white">
              <span class="w-2.5 h-2.5 rounded-full bg-teal-500"></span>
              55 – 69
            </span>
            <span class="px-2 py-0.5 rounded-md font-semibold bg-teal-50 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300">
              Выгоднее
            </span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Немного дешевле текущего либо стоит примерно столько же, но оценки покупателей лучше.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="flex items-center justify-between gap-2">
            <span class="inline-flex items-center gap-2 font-bold text-slate-900 dark:text-white">
              <span class="w-2.5 h-2.5 rounded-full bg-slate-400"></span>
              40 – 54
            </span>
            <span class="px-2 py-0.5 rounded-md font-semibold bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              Сопоставимо
            </span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Примерно та же цена и качество — удобно как запасной вариант, если нет нужного цвета или размера.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="flex items-center justify-between gap-2">
            <span class="inline-flex items-center gap-2 font-bold text-slate-900 dark:text-white">
              <span class="w-2.5 h-2.5 rounded-full bg-rose-500"></span>
              Ниже 40
            </span>
            <span class="px-2 py-0.5 rounded-md font-semibold bg-rose-50 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300">
              Невыгодно
            </span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Аналог заметно дороже текущего или имеет слабый рейтинг. Такие варианты автоматически скрываются из подборки.
          </p>
        </div>
      </div>
    </section>

    <!-- 2. Честность скидки и история цен -->
    <section id="price-stats" class="saas-card p-6 sm:p-7 space-y-4 scroll-mt-6">
      <div class="flex items-start gap-3.5">
        <div class="w-10 h-10 rounded-xl bg-amber-50 dark:bg-amber-950/50 text-[#B0841D] dark:text-[#E5B94C] border border-amber-200/70 dark:border-amber-800/50 flex items-center justify-center shrink-0">
          <BadgePercent class="w-5 h-5 stroke-[1.8]" />
        </div>
        <div>
          <h2 class="text-base sm:text-lg font-bold text-slate-900 dark:text-white">Честность скидки и график цен</h2>
          <p class="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
            Продавцы иногда специально завышают зачеркнутую цену, чтобы скидка казалась больше. Мы сверяем ее с реальной историей продаж и показываем, можно ли доверять ценнику.
          </p>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div class="p-4 rounded-xl border border-emerald-200/70 dark:border-emerald-900/50 bg-emerald-50/40 dark:bg-emerald-950/15 space-y-1.5">
          <div class="inline-flex items-center gap-1.5 font-bold text-emerald-700 dark:text-emerald-300">
            <CheckCircle2 class="w-4 h-4 stroke-[2]" />
            <span>Честная цена</span>
          </div>
          <p class="text-slate-600 dark:text-slate-300 leading-relaxed">
            Товар продается по обычной или действительно сниженной цене — зачеркнутый ценник не накручен.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-amber-200/70 dark:border-amber-900/50 bg-amber-50/40 dark:bg-amber-950/15 space-y-1.5">
          <div class="inline-flex items-center gap-1.5 font-bold text-amber-800 dark:text-amber-300">
            <AlertTriangle class="w-4 h-4 stroke-[2]" />
            <span>Завышенная старая цена</span>
          </div>
          <p class="text-slate-600 dark:text-slate-300 leading-relaxed">
            Зачеркнутая цена намного выше той, по которой товар реально продавался последние два месяца. Лучше смотреть на график, а не на процент скидки.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1">
          <div class="font-bold text-slate-900 dark:text-white">Медианная (обычная) цена</div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Типичная стоимость товара за выбранный период. Если сейчас цена ниже — момент для покупки удачный.
          </p>
        </div>

        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1">
          <div class="font-bold text-slate-900 dark:text-white">Разброс цены (волатильность)</div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Показывает, как сильно меняется цена. Маленький разброс — цена стабильна; большой — товар часто попадает на акции, есть смысл подождать скидку.
          </p>
        </div>
      </div>
    </section>

    <!-- 3. Прогноз на 7 дней -->
    <section id="forecast" class="saas-card p-6 sm:p-7 space-y-4 scroll-mt-6">
      <div class="flex items-start gap-3.5">
        <div class="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 text-indigo-600 dark:text-indigo-400 border border-indigo-200/70 dark:border-indigo-800/50 flex items-center justify-center shrink-0">
          <TrendingUp class="w-5 h-5 stroke-[1.8]" />
        </div>
        <div>
          <h2 class="text-base sm:text-lg font-bold text-slate-900 dark:text-white">Прогноз цены на 7 дней</h2>
          <p class="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
            Показывает, куда двигалась цена в последнее время и чего примерно ожидать на ближайшей неделе.
          </p>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1">
          <div class="font-bold text-slate-900 dark:text-white">Рекомендация</div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Короткий совет: покупать сейчас (если цена у минимума или растет) либо немного подождать снижения.
          </p>
        </div>
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1">
          <div class="font-bold text-slate-900 dark:text-white">Тренд за день</div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            В какую сторону в среднем сдвигается цена каждый день — вверх (+) или вниз (−).
          </p>
        </div>
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1">
          <div class="font-bold text-slate-900 dark:text-white">Диапазон «от – до»</div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Примерные границы, в которых может оказаться цена в конкретный день с учетом ее обычных колебаний.
          </p>
        </div>
      </div>
    </section>

    <!-- 4. ИИ-анализ отзывов -->
    <section id="ai-reviews" class="saas-card p-6 sm:p-7 space-y-4 scroll-mt-6">
      <div class="flex items-start gap-3.5">
        <div class="w-10 h-10 rounded-xl bg-purple-50 dark:bg-purple-950/50 text-purple-600 dark:text-purple-400 border border-purple-200/70 dark:border-purple-800/50 flex items-center justify-center shrink-0">
          <MessageSquareText class="w-5 h-5 stroke-[1.8]" />
        </div>
        <div>
          <h2 class="text-base sm:text-lg font-bold text-slate-900 dark:text-white">ИИ-выжимка отзывов и Индекс одобрения</h2>
          <p class="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
            Чтобы не читать десятки комментариев вручную, система просматривает реальные отзывы покупателей и собирает главное в короткую сводку.
          </p>
        </div>
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="inline-flex items-center gap-1.5 font-bold text-emerald-600 dark:text-emerald-400">
            <ThumbsUp class="w-3.5 h-3.5 stroke-[2]" />
            <span>Достоинства</span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            То, что покупатели хвалят чаще всего: качество, удобство, соответствие фото.
          </p>
        </div>
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="inline-flex items-center gap-1.5 font-bold text-rose-600 dark:text-rose-400">
            <ShieldAlert class="w-3.5 h-3.5 stroke-[2]" />
            <span>На что обратить внимание</span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Повторяющиеся жалобы, недостатки или особенности, о которых стоит знать до заказа.
          </p>
        </div>
        <div class="p-4 rounded-xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/50 dark:bg-[#0F1318]/60 space-y-1.5">
          <div class="inline-flex items-center gap-1.5 font-bold text-indigo-600 dark:text-indigo-400">
            <Sparkles class="w-3.5 h-3.5 stroke-[2]" />
            <span>Индекс одобрения (0–100)</span>
          </div>
          <p class="text-slate-600 dark:text-slate-400 leading-relaxed">
            Общее впечатление покупателей: 80+ — отлично, 60–79 — есть нюансы, ниже 60 — много жалоб.
          </p>
        </div>
      </div>
    </section>

    <!-- 5. ПВЗ и валюты + 6. Уведомления (компактная двухколоночная сетка) -->
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <section id="pvz-currency" class="saas-card p-6 space-y-3 scroll-mt-6">
        <div class="flex items-center gap-3">
          <div class="w-9 h-9 rounded-xl bg-sky-50 dark:bg-sky-950/50 text-sky-600 dark:text-sky-400 border border-sky-200/70 dark:border-sky-800/50 flex items-center justify-center shrink-0">
            <MapPin class="w-4 h-4 stroke-[2]" />
          </div>
          <h2 class="text-base font-bold text-slate-900 dark:text-white">Пункт выдачи и валюты</h2>
        </div>
        <ul class="space-y-2 text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
          <li>
            <strong class="text-slate-800 dark:text-slate-200">Адрес ПВЗ:</strong> на Wildberries цена одного и того же товара зависит от города доставки. Выберите свой ПВЗ — и мы покажем реальную цену именно для него и для всех аналогов.
          </li>
          <li>
            <strong class="text-slate-800 dark:text-slate-200">Валюта:</strong> переключатель в верхней панели переводит все цены, графики и разницу по аналогам в ₽, Br, $, € или ₸.
          </li>
          <li>
            <strong class="text-slate-800 dark:text-slate-200">WB Кошелек:</strong> показывается отдельно, если маркетплейс дает дополнительную скидку при оплате кошельком.
          </li>
        </ul>
      </section>

      <section id="alerts" class="saas-card p-6 space-y-3 scroll-mt-6">
        <div class="flex items-center gap-3">
          <div class="w-9 h-9 rounded-xl bg-rose-50 dark:bg-rose-950/50 text-rose-600 dark:text-rose-400 border border-rose-200/70 dark:border-rose-800/50 flex items-center justify-center shrink-0">
            <BellRing class="w-4 h-4 stroke-[2]" />
          </div>
          <h2 class="text-base font-bold text-slate-900 dark:text-white">Целевая цена и уведомления</h2>
        </div>
        <p class="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
          В списке отслеживаемых товаров укажите желаемую цену покупки в выбранной валюте.
        </p>
        <p class="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
          Как только товар подешевеет до заданного уровня или ниже, система сразу пришлет уведомление в раздел «Уведомления» — а при подключении в «Настройках» продублирует его в Telegram или на электронную почту.
        </p>
      </section>
    </div>
  </div>
</template>

<script setup>
import {
  AlertTriangle,
  BadgePercent,
  BellRing,
  BookOpen,
  CheckCircle2,
  MapPin,
  MessageSquareText,
  Scale,
  ShieldAlert,
  Sparkles,
  ThumbsUp,
  TrendingUp,
} from 'lucide-vue-next'

const sections = [
  { id: 'benefit-index', label: 'Индекс выгоды', icon: Scale },
  { id: 'price-stats', label: 'Честность скидки', icon: BadgePercent },
  { id: 'forecast', label: 'Прогноз цен', icon: TrendingUp },
  { id: 'ai-reviews', label: 'ИИ-отзывы', icon: MessageSquareText },
  { id: 'pvz-currency', label: 'ПВЗ и валюты', icon: MapPin },
  { id: 'alerts', label: 'Уведомления', icon: BellRing },
]

const scrollTo = (id) => {
  const el = document.getElementById(id)
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}
</script>
