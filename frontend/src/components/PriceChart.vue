<template>
  <div class="w-full">
    <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
      <div class="flex items-center gap-4 font-mono text-xs">
        <span class="inline-flex items-center gap-1.5">
          <span class="w-3 h-0.5 bg-ink inline-block"></span> Фактическая цена (RUB)
        </span>
        <span v-if="medianPrice" class="inline-flex items-center gap-1.5 text-ink-muted">
          <span class="w-3 h-0.5 border-b border-dashed border-ink-muted inline-block"></span> Истор. медиана ({{ formatRub(medianPrice) }})
        </span>
        <span v-if="targetPrice" class="inline-flex items-center gap-1.5 text-signal-green">
          <span class="w-3 h-0.5 border-b border-dashed border-signal-green inline-block"></span> Ваш порог ({{ formatRub(targetPrice) }})
        </span>
        <span v-if="forecastPoints && forecastPoints.length" class="inline-flex items-center gap-1.5 text-signal-orange">
          <span class="w-3 h-0.5 bg-signal-orange inline-block"></span> Прогноз 7 дн. + доверительный коридор
        </span>
      </div>
    </div>

    <div class="relative w-full h-72 bg-white border border-ink p-3 select-none">
      <svg
        v-if="allCount > 1"
        :viewBox="`0 0 ${width} ${height}`"
        class="w-full h-full overflow-visible"
      >
        <!-- Горизонтальная сетка -->
        <g v-for="(tick, idx) in yTicks" :key="'grid-' + idx">
          <line
            :x1="padLeft"
            :x2="width - padRight"
            :y1="tick.y"
            :y2="tick.y"
            stroke="#E5E0D5"
            stroke-width="1"
          />
          <text
            :x="padLeft - 8"
            :y="tick.y + 4"
            text-anchor="end"
            class="fill-ink-muted font-mono text-[10px]"
          >
            {{ formatShortRub(tick.val) }}
          </text>
        </g>

        <!-- Линия исторической медианы -->
        <line
          v-if="medianY !== null"
          :x1="padLeft"
          :x2="width - padRight"
          :y1="medianY"
          :y2="medianY"
          stroke="#52555E"
          stroke-width="1.2"
          stroke-dasharray="4 4"
        />

        <!-- Линия целевой цены пользователя -->
        <line
          v-if="targetY !== null"
          :x1="padLeft"
          :x2="width - padRight"
          :y1="targetY"
          :y2="targetY"
          stroke="#008A52"
          stroke-width="1.5"
          stroke-dasharray="6 3"
        />

        <!-- Доверительный коридор прогноза (UC-13) -->
        <polygon
          v-if="forecastBandPolygon"
          :points="forecastBandPolygon"
          fill="rgba(255, 79, 0, 0.14)"
          stroke="rgba(255, 79, 0, 0.35)"
          stroke-width="1"
        />

        <!-- Заливка под историческим графиком -->
        <polygon
          v-if="historyAreaPolygon"
          :points="historyAreaPolygon"
          fill="rgba(18, 19, 22, 0.05)"
        />

        <!-- Историческая кривая цен -->
        <polyline
          :points="historyPolyline"
          fill="none"
          stroke="#121316"
          stroke-width="2.2"
          stroke-linejoin="round"
        />

        <!-- Линия прогноза (UC-13) -->
        <polyline
          v-if="forecastPolyline"
          :points="forecastPolyline"
          fill="none"
          stroke="#FF4F00"
          stroke-width="2.4"
          stroke-dasharray="5 3"
        />

        <!-- Точки истории -->
        <circle
          v-for="(pt, i) in plottedHistory"
          :key="'hpt-' + i"
          :cx="pt.x"
          :cy="pt.y"
          r="3"
          class="fill-white stroke-ink stroke-[1.8] hover:r-5 cursor-pointer transition-all"
          @mouseenter="activePoint = pt"
        />

        <!-- Точки прогноза -->
        <circle
          v-for="(fpt, j) in plottedForecast"
          :key="'fpt-' + j"
          :cx="fpt.x"
          :cy="fpt.y"
          r="3.5"
          class="fill-signal-orange stroke-white stroke-[1.5] cursor-pointer"
          @mouseenter="activePoint = fpt"
        />
      </svg>

      <div
        v-else
        class="h-full flex items-center justify-center font-mono text-xs text-ink-muted"
      >
        Недостаточно точек для построения графика
      </div>

      <!-- Всплывающая плашка с координатами точки -->
      <div
        v-if="activePoint"
        class="absolute top-3 right-3 bg-ink text-paper-card px-3 py-1.5 font-mono text-xs border border-ink shadow-brutal-sm"
      >
        <div class="text-[10px] text-zinc-400 uppercase">{{ activePoint.label }}</div>
        <div class="font-bold text-sm">{{ formatRub(activePoint.price) }}</div>
        <div v-if="activePoint.bounds" class="text-[10px] text-signal-orange">
          Диапазон: {{ formatRub(activePoint.bounds[0]) }} — {{ formatRub(activePoint.bounds[1]) }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  historyPoints: { type: Array, default: () => [] },
  forecastPoints: { type: Array, default: () => [] },
  medianPrice: { type: Number, default: null },
  targetPrice: { type: Number, default: null },
})

const width = 860
const height = 250
const padLeft = 68
const padRight = 20
const padTop = 18
const padBottom = 24

const activePoint = ref(null)

const allCount = computed(() => props.historyPoints.length + props.forecastPoints.length)

const minMax = computed(() => {
  const vals = []
  props.historyPoints.forEach((p) => vals.push(Number(p.price)))
  props.forecastPoints.forEach((f) => {
    vals.push(Number(f.predicted_price))
    if (f.lower_bound) vals.push(Number(f.lower_bound))
    if (f.upper_bound) vals.push(Number(f.upper_bound))
  })
  if (props.medianPrice) vals.push(Number(props.medianPrice))
  if (props.targetPrice) vals.push(Number(props.targetPrice))

  if (!vals.length) return { min: 0, max: 1000 }
  const minVal = Math.min(...vals)
  const maxVal = Math.max(...vals)
  const pad = Math.max((maxVal - minVal) * 0.12, 150)
  return { min: Math.max(0, minVal - pad), max: maxVal + pad }
})

const toY = (val) => {
  const { min, max } = minMax.value
  if (max === min) return height / 2
  const ratio = (val - min) / (max - min)
  return height - padBottom - ratio * (height - padTop - padBottom)
}

const toX = (idx) => {
  const total = Math.max(allCount.value - 1, 1)
  return padLeft + (idx / total) * (width - padLeft - padRight)
}

const plottedHistory = computed(() =>
  props.historyPoints.map((p, idx) => ({
    x: toX(idx),
    y: toY(Number(p.price)),
    price: Number(p.price),
    label: `История: ${String(p.recorded_at).slice(0, 10)}`,
  }))
)

const plottedForecast = computed(() => {
  const offset = props.historyPoints.length
  return props.forecastPoints.map((f, idx) => ({
    x: toX(offset + idx),
    y: toY(Number(f.predicted_price)),
    yLow: toY(Number(f.lower_bound)),
    yHigh: toY(Number(f.upper_bound)),
    price: Number(f.predicted_price),
    bounds: [Number(f.lower_bound), Number(f.upper_bound)],
    label: `Прогноз (+${f.day_offset} дн.): ${f.forecast_date}`,
  }))
})

const historyPolyline = computed(() =>
  plottedHistory.value.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
)

const historyAreaPolygon = computed(() => {
  if (!plottedHistory.value.length) return ''
  const first = plottedHistory.value[0]
  const last = plottedHistory.value[plottedHistory.value.length - 1]
  const base = height - padBottom
  return `${first.x.toFixed(1)},${base} ${historyPolyline.value} ${last.x.toFixed(1)},${base}`
})

const forecastPolyline = computed(() => {
  if (!plottedForecast.value.length || !plottedHistory.value.length) return ''
  const lastHist = plottedHistory.value[plottedHistory.value.length - 1]
  const pts = [lastHist, ...plottedForecast.value]
  return pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
})

const forecastBandPolygon = computed(() => {
  if (!plottedForecast.value.length || !plottedHistory.value.length) return ''
  const lastHist = plottedHistory.value[plottedHistory.value.length - 1]
  const upper = [
    `${lastHist.x.toFixed(1)},${lastHist.y.toFixed(1)}`,
    ...plottedForecast.value.map((p) => `${p.x.toFixed(1)},${p.yHigh.toFixed(1)}`),
  ]
  const lower = [...plottedForecast.value]
    .reverse()
    .map((p) => `${p.x.toFixed(1)},${p.yLow.toFixed(1)}`)
  return [...upper, ...lower].join(' ')
})

const medianY = computed(() => (props.medianPrice ? toY(Number(props.medianPrice)) : null))
const targetY = computed(() => (props.targetPrice ? toY(Number(props.targetPrice)) : null))

const yTicks = computed(() => {
  const { min, max } = minMax.value
  const steps = 4
  const arr = []
  for (let i = 0; i <= steps; i++) {
    const val = min + ((max - min) / steps) * i
    arr.push({ val, y: toY(val) })
  }
  return arr
})

const formatRub = (v) =>
  new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(v || 0)

const formatShortRub = (v) => {
  if (v >= 1000) return `${(v / 1000).toFixed(1)}k ₽`
  return `${Math.round(v)} ₽`
}
</script>
