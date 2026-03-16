<template>
  <div ref="chartRef" class="w-full h-full min-h-[250px]"></div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import type { ChainScore } from '@/types/signals'
import * as echarts from 'echarts'

interface Props {
  data: ChainScore[]
  type: 'tvl' | 'dev'
}

const props = defineProps<Props>()
const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const chartData = computed(() => {
  const sorted = [...props.data]
    .filter(d => props.type === 'tvl' ? d.tvl_b > 0 : d.commits_4w > 0)
    .sort((a, b) => {
      const valA = props.type === 'tvl' ? a.tvl_change_7d_pct : a.commits_4w
      const valB = props.type === 'tvl' ? b.tvl_change_7d_pct : b.commits_4w
      return valB - valA
    })
  
  return {
    categories: sorted.map(d => d.name),
    values: sorted.map(d => props.type === 'tvl' ? d.tvl_change_7d_pct : d.commits_4w),
    colors: sorted.map(d => {
      const val = props.type === 'tvl' ? d.tvl_change_7d_pct : d.commits_4w
      return val >= 0 ? '#3fb950' : '#f85149'
    }),
  }
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const isTvl = props.type === 'tvl'
  
  return {
    backgroundColor: 'transparent',
    grid: { left: '3%', right: '10%', bottom: '3%', top: '15%', containLabel: true },
    xAxis: {
      type: 'category',
      data: chartData.value.categories,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor, rotate: 45 },
    },
    yAxis: {
      type: 'value',
      name: isTvl ? '周度变化率(%)' : '提交量变化',
      nameTextStyle: { color: textColor },
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor, formatter: (v: number) => isTvl ? `${v}%` : v },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    series: [{
      type: 'bar',
      data: chartData.value.values.map((v, i) => ({
        value: v,
        itemStyle: {
          color: chartData.value.colors[i],
          borderRadius: [4, 4, 0, 0],
        },
      })),
      barWidth: '50%',
      label: {
        show: true,
        position: 'top',
        formatter: (p: any) => isTvl ? `${p.value >= 0 ? '+' : ''}${p.value.toFixed(2)}%` : `${p.value >= 0 ? '+' : ''}${p.value}`,
        color: textColor,
        fontSize: 10,
      },
    }],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
    },
    markLine: {
      silent: true,
      data: [{ yAxis: 0 }],
      lineStyle: { type: 'dashed', color: '#444' },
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
