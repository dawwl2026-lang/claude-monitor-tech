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
  maxItems?: number
}

const props = withDefaults(defineProps<Props>(), {
  maxItems: 12,
})

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const chartData = computed(() => {
  const sorted = [...props.data]
    .sort((a, b) => b.opportunity_score - a.opportunity_score)
    .slice(0, props.maxItems)
  
  return {
    categories: sorted.map(d => d.name),
    values: sorted.map(d => d.opportunity_score),
    colors: sorted.map(d => {
      if (d.opportunity_score >= 60) return '#3fb950'
      if (d.opportunity_score >= 40) return '#e3b341'
      return '#f85149'
    }),
  }
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  
  return {
    backgroundColor: 'transparent',
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      top: '3%',
      containLabel: true,
    },
    xAxis: {
      type: 'value',
      max: 100,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: {
        lineStyle: { color: gridColor, type: 'dashed' },
      },
      axisLabel: { color: textColor },
    },
    yAxis: {
      type: 'category',
      data: chartData.value.categories,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: textColor },
    },
    series: [
      {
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
          formatter: '{c}分',
          color: textColor,
        },
      },
    ],
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      formatter: (params: any) => {
        const d = params[0]
        const item = props.data.find(x => x.name === d.name)
        if (!item) return d.name
        return `
          <div class="font-bold">${d.name}</div>
          <div>综合评分: ${d.value}</div>
          <div>TVL: $${item.tvl_b.toFixed(2)}B</div>
          <div>象限: ${item.quadrant}</div>
        `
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

function handleResize() {
  chart?.resize()
}

watch(option, (newOption) => {
  if (chart) {
    chart.setOption(newOption, true) // true = notMerge, 完全替换
  }
}, { deep: true })

watch(() => props.data, () => {
  if (chart) {
    chart.setOption(option.value, true)
  }
}, { deep: true })

watch(isDark, () => {
  chart?.setOption(option.value, true)
})

onMounted(() => {
  initChart()
  // 确保初始数据被渲染
  if (chart && props.data.length > 0) {
    chart.setOption(option.value, true)
  }
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
