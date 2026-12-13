<template>
  <div class="w-full">
    <div class="flex flex-wrap items-center justify-between gap-3 mb-3 text-xs text-slate-600 dark:text-slate-400">
      <div class="flex flex-wrap items-center gap-3">
        <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#C59626]/10 dark:bg-[#E5B94C]/10 border border-[#C59626]/25 dark:border-[#E5B94C]/25 text-[#9A7214] dark:text-[#E5B94C] font-medium">
          <span class="w-2 h-2 rounded-full bg-[#C59626] dark:bg-[#E5B94C] inline-block"></span> Динамика цены
        </span>
        <span v-if="medianPrice" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-200/70 dark:bg-slate-800/70">
          <span class="w-3 h-0.5 border-b border-dashed border-slate-400 inline-block"></span> Медиана ({{ formatRub(medianPrice) }})
        </span>
        <span v-if="targetPrice" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-400">
          <span class="w-2 h-2 rounded-full bg-emerald-500 inline-block"></span> Цель ({{ formatRub(targetPrice) }})
        </span>
        <span v-if="forecastPoints && forecastPoints.length" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/10 text-amber-700 dark:text-amber-300">
          <span class="w-3 h-0.5 bg-amber-500 inline-block rounded"></span> Прогноз (7 дней)
        </span>
      </div>
    </div>

    <div
      ref="chartBoxRef"
      @mouseleave="clearActivePoint"
      class="relative w-full h-72 bg-[#ECEEF2]/80 dark:bg-[#0F1318] border border-[#D5D9E0] dark:border-[#232A34] rounded-2xl p-4 select-none"
    >
      <svg
        v-if="allCount > 1"
        ref="svgRef"
        :viewBox="`0 0 ${width} ${height}`"
        @mousemove="handleSvgMouseMove"
        class="w-full h-full overflow-visible"
      >
        <defs>
          <linearGradient id="goldAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#E5B94C" stop-opacity="0.38" />
            <stop offset="100%" stop-color="#E5B94C" stop-opacity="0.0" />
          </linearGradient>
        </defs>
        <g v-for="(tick, idx) in yTicks" :key="'grid-' + idx">
          <line
            :x1="padLeft"
            :x2="width - padRight"
            :y1="tick.y"
            :y2="tick.y"
            class="stroke-[#D5D9E0] dark:stroke-[#1E242D]"
            stroke-width="1"
            stroke-dasharray="3 3"
          />
          <text
            :x="padLeft - 10"
            :y="tick.y + 4"
            text-anchor="end"
            class="fill-slate-400 dark:fill-slate-500 font-mono text-[10px]"
          >
            {{ formatShortRub(tick.val) }}
          </text>
        </g>

        <line
          v-if="medianY !== null"
          :x1="padLeft"
          :x2="width - padRight"
          :y1="medianY"
          :y2="medianY"
          stroke="#94A3B8"
          stroke-width="1.2"
          stroke-dasharray="4 4"
        />

        <line
          v-if="targetY !== null"
          :x1="padLeft"
          :x2="width - padRight"
          :y1="targetY"
          :y2="targetY"
          stroke="#10B981"
          stroke-width="1.5"
          stroke-dasharray="6 3"
        />

        <polygon
          v-if="forecastBandPolygon"
          :points="forecastBandPolygon"
          fill="rgba(245, 158, 11, 0.14)"
          stroke="rgba(245, 158, 11, 0.35)"
          stroke-width="1"
        />

        <polygon
          v-if="historyAreaPolygon"
          :points="historyAreaPolygon"
          fill="url(#goldAreaGrad)"
        />

        <polyline
          :points="historyPolyline"
          fill="none"
          stroke="#E5B94C"
          stroke-width="2.8"
          stroke-linejoin="round"
          stroke-linecap="round"
          style="filter: drop-shadow(0 0 6px rgba(229, 185, 76, 0.45));"
        />

        <polyline
          v-if="forecastPolyline"
          :points="forecastPolyline"
          fill="none"
          stroke="#F59E0B"
          stroke-width="2.4"
          stroke-dasharray="5 3"
        />

        <line
          v-if="activePoint"
          :x1="activePoint.x"
          :x2="activePoint.x"
          :y1="padTop"
          :y2="height - padBottom"
          class="stroke-slate-400/60 dark:stroke-slate-500/60"
          stroke-width="1"
          stroke-dasharray="3 3"
        />

        <circle
          v-if="activePoint"
          :cx="activePoint.x"
          :cy="activePoint.y"
          r="7"
          :fill="activePoint.isForecast ? 'rgba(245, 158, 11, 0.25)' : 'rgba(99, 102, 241, 0.22)'"
        />

        <g v-for="(pt, i) in plottedHistory" :key="'hpt-' + i">
          <circle
            :cx="pt.x"
            :cy="pt.y"
            :r="activePoint === pt ? 4.8 : 3.2"
            class="fill-white dark:fill-slate-900 stroke-indigo-600 dark:stroke-indigo-400 stroke-[2] cursor-pointer transition-all"
          />
          <circle
            :cx="pt.x"
            :cy="pt.y"
            r="14"
            fill="transparent"
            class="cursor-pointer"
            @mouseenter="selectPoint(pt)"
            @click="selectPoint(pt)"
          />
        </g>

        <g v-for="(fpt, j) in plottedForecast" :key="'fpt-' + j">
          <circle
            :cx="fpt.x"
            :cy="fpt.y"
            :r="activePoint === fpt ? 5 : 3.5"
            class="fill-amber-500 stroke-white dark:stroke-slate-900 stroke-[1.5] cursor-pointer transition-all"
          />
          <circle
            :cx="fpt.x"
            :cy="fpt.y"
            r="14"
            fill="transparent"
            class="cursor-pointer"
            @mouseenter="selectPoint(fpt)"
            @click="selectPoint(fpt)"
          />
        </g>
      </svg>

      <div
        v-else
        class="h-full flex items-center justify-center text-sm text-slate-400 dark:text-slate-500"
      >
        Недостаточно данных для отображения графика
      </div>

      <div
        v-if="activePoint && tooltipPos"
        :style="tooltipPos.bubbleStyle"
        class="pointer-events-none absolute z-20 px-3 py-2 rounded-xl bg-slate-900/95 dark:bg-slate-800/95 text-white border border-slate-700/80 shadow-xl text-xs whitespace-nowrap"
      >
        <div class="text-[11px] text-slate-300 leading-tight">{{ activePoint.label }}</div>
        <div class="font-bold text-sm mt-0.5 text-white">{{ formatRub(activePoint.price) }}</div>
        <div v-if="activePoint.bounds" class="text-[10px] text-amber-300 mt-0.5">
          Коридор: {{ formatRub(activePoint.bounds[0]) }} — {{ formatRub(activePoint.bounds[1]) }}
        </div>
        <span
          :style="tooltipPos.arrowStyle"
          class="absolute w-2.5 h-2.5 bg-slate-900/95 dark:bg-slate-800/95 rotate-45 border-slate-700/80"
          :class="tooltipPos.placeBelow ? '-top-1.5 border-l border-t' : '-bottom-1.5 border-r border-b'"
        ></span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useCurrency } from '../composables/useCurrency'

const { currency, CURRENCIES, formatPrice: formatRub } = useCurrency()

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

const chartBoxRef = ref(null)
const svgRef = ref(null)
const activePoint = ref(null)
const tooltipPos = ref(null)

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
  const pad = Math.max((maxVal - minVal) * 0.14, 100)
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
    isForecast: false,
    label: new Date(p.recorded_at).toLocaleDateString('ru-RU'),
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
    isForecast: true,
    label: `Прогноз (+${f.day_offset} дн.): ${f.forecast_date}`,
  }))
})

const allPlottedPoints = computed(() => [...plottedHistory.value, ...plottedForecast.value])

function updateTooltipPosition(pt) {
  const svgEl = svgRef.value
  const boxEl = chartBoxRef.value
  if (!pt || !svgEl || !boxEl) {
    tooltipPos.value = null
    return
  }

  const ctm = svgEl.getScreenCTM()
  const boxRect = boxEl.getBoundingClientRect()
  if (!ctm || !boxRect.width) return

  const svgPt = svgEl.createSVGPoint()
  svgPt.x = pt.x
  svgPt.y = pt.y
  const screenPt = svgPt.matrixTransform(ctm)

  const px = screenPt.x - boxRect.left
  const py = screenPt.y - boxRect.top

  const edgePad = 88
  const clampedX = Math.max(edgePad, Math.min(boxRect.width - edgePad, px))
  const placeBelow = py < 82
  const arrowOffset = Math.max(-54, Math.min(54, px - clampedX))

  tooltipPos.value = {
    placeBelow,
    bubbleStyle: {
      left: `${clampedX}px`,
      top: `${placeBelow ? py + 14 : py - 14}px`,
      transform: placeBelow ? 'translate(-50%, 0)' : 'translate(-50%, -100%)',
    },
    arrowStyle: {
      left: `calc(50% + ${arrowOffset}px - 5px)`,
    },
  }
}

function selectPoint(pt) {
  activePoint.value = pt
  updateTooltipPosition(pt)
}

function clearActivePoint() {
  activePoint.value = null
  tooltipPos.value = null
}

function handleSvgMouseMove(e) {
  const svgEl = svgRef.value
  const pts = allPlottedPoints.value
  if (!svgEl || !pts.length) return
  const ctm = svgEl.getScreenCTM()
  if (!ctm) return

  const cursorPt = svgEl.createSVGPoint()
  cursorPt.x = e.clientX
  cursorPt.y = e.clientY
  const localPt = cursorPt.matrixTransform(ctm.inverse())

  let nearest = null
  let bestDist = Infinity
  for (const pt of pts) {
    const dx = Math.abs(pt.x - localPt.x)
    if (dx < bestDist) {
      bestDist = dx
      nearest = pt
    }
  }

  if (nearest && bestDist <= 45) {
    selectPoint(nearest)
  } else {
    clearActivePoint()
  }
}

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

const formatShortRub = (v) => {
  const cfg = CURRENCIES[currency.value] || CURRENCIES.RUB
  const converted = Number(v) * cfg.rate
  if (converted >= 1000) return `${(converted / 1000).toFixed(1)}k ${cfg.symbol}`
  return `${cfg.code === 'RUB' ? Math.round(converted) : converted.toFixed(1)} ${cfg.symbol}`
}
</script>
