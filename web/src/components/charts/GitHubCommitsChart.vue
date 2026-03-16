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
    .filter(d => d.commits_4w > 0)
    .sort((a, b) => a.commits_4w - b.commits_4w)
  
  return {
    categories: sorted.map(d => d.name),
    values: sorted.map(d => d.commits_4w),
    colors: sorted.map(d => {
      if (d.commits_4w >= 100) return '#3fb950'
      if (d.commits_4w < 30) return '#f85149'
      return '#e3b341'
    }),
  }
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  
  return {
    backgroundColor: 'transparent',
    grid: { left: '3%', right: '15%', bottom: '3%', top: '10%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    yAxis: {
      type: 'category',
      data: chartData.value.categories,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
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
      barWidth: '60%',
      label: {
        show: true,
        position: 'right',
        formatter: '{c}',
        color: textColor,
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
        return `<b>${d.name}</b><br/>近4周提交: <b>${d.value}</b> 次<br/>${item && item.commits_4w >= 100 ? '高活跃' : '一般活跃'}`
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
