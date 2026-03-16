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

const chartData = computed(() => {
  const sorted = [...props.data]
    .filter(d => d.tvl_b > 0)
    .sort((a, b) => a.tvl_b - b.tvl_b)
  
  return {
    categories: sorted.map(d => d.name),
    values: sorted.map(d => d.tvl_b),
    changes: sorted.map(d => d.tvl_change_1d_pct || d.tvl_change_7d_pct),
    colors: sorted.map(d => (d.tvl_change_1d_pct || d.tvl_change_7d_pct) >= 0 ? '#3fb950' : '#f85149'),
  }
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  
  return {
    backgroundColor: 'transparent',
    grid: { 
      left: '3%', 
      right: '25%', 
      bottom: '3%', 
      top: '3%', 
      containLabel: true 
    },
    xAxis: {
      type: 'value',
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
      axisLabel: { color: textColor, formatter: '${value}B' },
    },
    yAxis: {
      type: 'category',
      data: chartData.value.categories,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { 
        color: textColor,
        width: 80,
        overflow: 'truncate'
      },
    },
    series: [{
      type: 'bar',
      data: chartData.value.values.map((v, i) => ({
        value: v,
        itemStyle: {
          color: chartData.value.colors[i],
          borderRadius: [0, 4, 4, 0],
        },
      })),
      barWidth: '50%',
      label: {
        show: true,
        position: 'right',
        formatter: (params: any) => {
          const change = chartData.value.changes[params.dataIndex]
          const sign = change >= 0 ? '+' : ''
          return `${params.value.toFixed(1)}B (${sign}${change.toFixed(1)}%)`
        },
        color: textColor,
        fontSize: 10,
      },
    }],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      formatter: (params: any) => {
        const d = params[0]
        const item = props.data.find(x => x.name === d.name)
        if (!item) return d.name
        const change7d = item.tvl_change_7d_pct
        const sign7d = change7d >= 0 ? '+' : ''
        return `<b>${d.name}</b><br/>TVL: $${d.value.toFixed(2)}B<br/>7d: ${sign7d}${change7d.toFixed(1)}%`
      },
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
  if (chart) chart.setOption(newOption, true)
}, { deep: true })

watch(() => props.data, () => {
  if (chart) chart.setOption(option.value, true)
}, { deep: true, immediate: true })

watch(isDark, () => { 
  if (chart) chart.setOption(option.value, true)
})

onMounted(() => {
  initChart()
  if (chart && props.data.length > 0) {
    chart.setOption(option.value, true)
  }
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
