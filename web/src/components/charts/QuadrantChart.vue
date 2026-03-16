<template>
  <div ref="chartRef" class="w-full h-full min-h-[350px]"></div>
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

const scatterData = computed(() => {
  return props.data.map(d => ({
    name: d.name,
    value: [d.tvl_change_7d_pct, d.commits_4w],
    score: d.opportunity_score,
    quadrant: d.quadrant,
    tvl: d.tvl_b,
    itemStyle: {
      color: getQuadrantColor(d.quadrant),
    },
  }))
})

function getQuadrantColor(quadrant: string): string {
  if (quadrant.includes('强势')) return '#3fb950'
  if (quadrant.includes('价值')) return '#58a6ff'
  if (quadrant.includes('资本')) return '#e3b341'
  return '#f85149'
}

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const bgColor = isDark.value ? '#0d1117' : '#f8fafc'
  
  return {
    backgroundColor: 'transparent',
    grid: {
      left: '8%',
      right: '8%',
      bottom: '10%',
      top: '10%',
    },
    xAxis: {
      type: 'value',
      name: 'TVL 7日变化率 (%)',
      nameLocation: 'middle',
      nameGap: 30,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    yAxis: {
      type: 'value',
      name: '近4周提交次数',
      nameLocation: 'middle',
      nameGap: 40,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { color: textColor },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    series: [
      {
        type: 'scatter',
        data: scatterData.value,
        symbolSize: (data: any) => Math.max(15, Math.min(40, data.score / 3)),
        label: {
          show: true,
          formatter: '{b}',
          position: 'top',
          color: textColor,
          fontSize: 11,
        },
        emphasis: {
          focus: 'self',
          label: { show: true, fontSize: 13, fontWeight: 'bold' },
        },
      },
    ],
    tooltip: {
      trigger: 'item',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      formatter: (params: any) => {
        const d = params.data
        return `
          <div class="font-bold">${d.name}</div>
          <div>评分: ${d.score}</div>
          <div>象限: ${d.quadrant}</div>
          <div>TVL变化: ${d.value[0].toFixed(2)}%</div>
          <div>提交数: ${d.value[1]}</div>
        `
      },
    },
    graphic: [
      // 象限标签
      {
        type: 'text',
        left: '15%',
        top: '15%',
        style: {
          text: '🔵 价值洼地',
          fill: '#58a6ff',
          fontSize: 12,
          opacity: 0.7,
        },
      },
      {
        type: 'text',
        right: '15%',
        top: '15%',
        style: {
          text: '🟢 强势增长',
          fill: '#3fb950',
          fontSize: 12,
          opacity: 0.7,
        },
      },
      {
        type: 'text',
        left: '15%',
        bottom: '15%',
        style: {
          text: '🔴 观望区间',
          fill: '#f85149',
          fontSize: 12,
          opacity: 0.7,
        },
      },
      {
        type: 'text',
        right: '15%',
        bottom: '15%',
        style: {
          text: '🟡 资本驱动',
          fill: '#e3b341',
          fontSize: 12,
          opacity: 0.7,
        },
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
  chart?.setOption(newOption, true)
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
  if (chart && props.data.length > 0) {
    chart.setOption(option.value, true)
  }
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
