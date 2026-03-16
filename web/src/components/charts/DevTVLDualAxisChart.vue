<template>
  <div ref="chartRef" class="w-full h-full min-h-[300px]"></div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import type { BTCCycle, DevEcosystem } from '@/types/signals'
import * as echarts from 'echarts'

interface Props {
  cycle: BTCCycle | null
  devEcosystem?: DevEcosystem | null
}

const props = defineProps<Props>()
const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const chartData = computed(() => {
  const devHistory = props.devEcosystem?.dev_monthly_history || []
  const tvlHistory = props.devEcosystem?.tvl_monthly_history || []

  if (devHistory.length === 0 && tvlHistory.length === 0) {
    return { dates: [], devData: [], tvlData: [] }
  }

  // 合并月份集合
  const allMonths = new Set([
    ...devHistory.map(d => d.month),
    ...tvlHistory.map(d => d.month),
  ])
  const dates = [...allMonths].sort()

  const devMap = Object.fromEntries(devHistory.map(d => [d.month, d.devs]))
  const tvlMap = Object.fromEntries(tvlHistory.map(d => [d.month, d.tvl_b]))

  return {
    dates,
    devData: dates.map(m => devMap[m] ?? null),
    tvlData: dates.map(m => tvlMap[m] ?? null),
  }
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const { dates, devData, tvlData } = chartData.value

  return {
    backgroundColor: 'transparent',
    legend: {
      data: ['月活开发者', 'DeFi TVL ($B)'],
      textStyle: { color: textColor },
      top: 0,
    },
    grid: { left: '3%', right: '4%', bottom: '3%', top: '15%', containLabel: true },
    xAxis: {
      type: 'category',
      data: dates,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
    },
    yAxis: [
      {
        type: 'value',
        name: '月活开发者数',
        nameTextStyle: { color: '#58a6ff' },
        axisLine: { lineStyle: { color: '#58a6ff' } },
        axisLabel: { color: '#58a6ff', formatter: (v: number) => (v / 1000).toFixed(0) + 'K' },
        splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
      },
      {
        type: 'value',
        name: 'DeFi TVL ($B)',
        nameTextStyle: { color: '#3fb950' },
        axisLine: { lineStyle: { color: '#3fb950' } },
        axisLabel: { color: '#3fb950', formatter: '${value}B' },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: '月活开发者',
        type: 'line',
        data: devData,
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2, color: '#58a6ff' },
        itemStyle: { color: '#58a6ff' },
        yAxisIndex: 0,
        connectNulls: true,
      },
      {
        name: 'DeFi TVL ($B)',
        type: 'line',
        data: tvlData,
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2, color: '#3fb950' },
        itemStyle: { color: '#3fb950' },
        yAxisIndex: 1,
        connectNulls: true,
      },
    ],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
    },
  }
})

function initChart() {
  if (!chartRef.value) return
  chart = echarts.init(chartRef.value)
  chart.setOption(option.value)
  window.addEventListener('resize', handleResize)
}

function handleResize() { chart?.resize() }

watch(option, (newOption) => {
  if (chart) {
    chart.setOption(newOption, true)
  }
}, { deep: true })

watch(isDark, () => {
  if (chart) {
    chart.setOption(option.value, true)
  }
})

onMounted(() => {
  initChart()
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
