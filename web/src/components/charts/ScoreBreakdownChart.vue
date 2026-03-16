<template>
  <div ref="chartRef" class="w-full h-full min-h-[300px]"></div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import type { ChainScore } from '@/types/signals'
import * as echarts from 'echarts'

interface Props {
  data: ChainScore[]
}

const props = defineProps<Props>()
const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const topChains = computed(() => [...props.data]
  .sort((a, b) => b.opportunity_score - a.opportunity_score)
  .slice(0, 6)
)

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const chains = topChains.value
  
  return {
    backgroundColor: 'transparent',
    legend: {
      data: ['TVL动量(40%)', '开发活跃度(30%)', '资本效率(30%)'],
      textStyle: { color: textColor },
      top: 0,
    },
    grid: { left: '3%', right: '4%', bottom: '3%', top: '15%', containLabel: true },
    xAxis: {
      type: 'category',
      data: chains.map(c => c.name),
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
    },
    yAxis: {
      type: 'value',
      name: '分项得分(0-100)',
      nameTextStyle: { color: textColor },
      max: 100,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    series: [
      {
        name: 'TVL动量(40%)',
        type: 'bar',
        data: chains.map(c => c.tvl_momentum),
        itemStyle: { color: '#3fb950' },
        barGap: 0,
      },
      {
        name: '开发活跃度(30%)',
        type: 'bar',
        data: chains.map(c => c.dev_score),
        itemStyle: { color: '#58a6ff' },
      },
      {
        name: '资本效率(30%)',
        type: 'bar',
        data: chains.map(c => c.efficiency_score),
        itemStyle: { color: '#bc8cff' },
      },
    ],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      axisPointer: { type: 'shadow' },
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

watch(() => props.data, () => {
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
  if (chart && props.data && props.data.length > 0) {
    chart.setOption(option.value, true)
  }
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
