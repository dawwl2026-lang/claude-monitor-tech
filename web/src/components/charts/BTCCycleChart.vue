<template>
  <div ref="chartRef" class="w-full h-full min-h-[400px]"></div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import type { BTCCycle } from '@/types/signals'
import * as echarts from 'echarts'

interface Props {
  cycle: BTCCycle | null
}

const props = defineProps<Props>()

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

// 模拟历史价格数据（实际应从 API 获取）
const priceData = computed(() => {
  const phases = props.cycle?.phase_timeline || []
  const basePrice = props.cycle?.btc_latest_price || 70000
  
  // 生成模拟数据点
  const data: [number, number][] = []
  const now = Date.now()
  const startTime = now - 365 * 24 * 60 * 60 * 1000 // 1年前
  
  for (let i = 0; i < 100; i++) {
    const time = startTime + (i / 99) * (now - startTime)
    const randomWalk = Math.sin(i * 0.1) * 0.3 + Math.random() * 0.2
    const price = basePrice * (0.7 + (i / 99) * 0.6 + randomWalk * 0.3)
    data.push([time, price])
  }
  
  return data
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const cycle = props.cycle
  
  return {
    backgroundColor: 'transparent',
    grid: {
      left: '5%',
      right: '5%',
      bottom: '15%',
      top: '10%',
    },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor, formatter: '{yyyy}-{MM}' },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'log',
      name: 'BTC 价格 (USD)',
      nameTextStyle: { color: textColor },
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { 
        color: textColor,
        formatter: (value: number) => {
          if (value >= 1000) return '$' + (value / 1000).toFixed(0) + 'K'
          return '$' + value
        }
      },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    series: [
      {
        type: 'line',
        data: priceData.value,
        smooth: true,
        symbol: 'none',
        lineStyle: {
          color: '#f7931a',
          width: 2,
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(247, 147, 26, 0.3)' },
            { offset: 1, color: 'rgba(247, 147, 26, 0.05)' },
          ]),
        },
      },
    ],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      formatter: (params: any) => {
        const p = params[0]
        const date = new Date(p.value[0])
        return `
          <div>${date.toLocaleDateString('zh-CN')}</div>
          <div class="font-bold text-[#f7931a]">$${p.value[1].toLocaleString()}</div>
        `
      },
    },
    dataZoom: [
      {
        type: 'inside',
        start: 0,
        end: 100,
      },
      {
        type: 'slider',
        bottom: '5%',
        height: 20,
        borderColor: 'transparent',
        backgroundColor: isDark.value ? '#21262d' : '#f1f5f9',
        fillerColor: isDark.value ? 'rgba(88, 166, 255, 0.2)' : 'rgba(59, 130, 246, 0.2)',
        handleStyle: {
          color: isDark.value ? '#58a6ff' : '#3b82f6',
        },
        textStyle: { color: textColor },
      },
    ],
  }
})

function initChart() {
  if (!chartRef.value) return
  chart = echarts.init(chartRef.value)
  chart.setOption(option.value)
  window.addEventListener('resize', handleResize)
}

function handleResize() {
  chart?.resize()
}

watch(option, (newOption) => {
  if (chart) {
    chart.setOption(newOption, true)
  }
}, { deep: true })

watch(() => props.cycle, () => {
  if (chart) {
    chart.setOption(option.value, true)
  }
}, { deep: true, immediate: true })

watch(isDark, () => {
  if (chart) {
    chart.setOption(option.value, true)
  }
})

onMounted(() => {
  initChart()
  // 确保初始数据被渲染
  if (chart && props.cycle) {
    chart.setOption(option.value, true)
  }
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
