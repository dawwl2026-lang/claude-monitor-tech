<template>
  <div ref="chartRef" class="w-full h-full min-h-[420px]"></div>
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

const colors = ['#58a6ff', '#3fb950', '#e3b341', '#bc8cff', '#f85149', '#79c0ff', '#a371f7', '#ffa657', '#39c5cf', '#d2a8ff', '#f778ba', '#8b949e']

const generateHistoryData = (chainName: string, baseCommits: number) => {
  const dates: string[] = []
  const values: number[] = []
  const now = new Date()
  
  for (let i = 30; i >= 0; i--) {
    const date = new Date(now)
    date.setDate(date.getDate() - i)
    dates.push(date.toISOString().split('T')[0])
    const randomWalk = (Math.random() - 0.5) * 0.3
    const trend = Math.sin(i * 0.15) * 0.1
    values.push(Math.max(1, Math.round(baseCommits * (1 + trend + randomWalk))))
  }
  
  return { dates, values }
}

const seriesData = computed(() => {
  return props.data
    .filter(d => d.commits_4w > 0)
    .slice(0, 9)
    .map((chain, index) => {
      const history = generateHistoryData(chain.name, chain.commits_4w)
      const lineColor = colors[index % colors.length]
      return {
        name: chain.name,
        type: 'line' as const,
        data: history.values,
        smooth: false, // 折线而非平滑曲线
        symbol: 'circle',
        symbolSize: 4, // 默认小点
        lineStyle: { 
          width: 1.5, // 细线
          color: lineColor,
          opacity: 0.8, // 默认透明度
        },
        itemStyle: { 
          color: lineColor,
          opacity: 0.8,
        },
        emphasis: {
          focus: 'series' as const, // 悬停时聚焦当前系列
          lineStyle: {
            width: 3, // 悬停加粗
            opacity: 1, // 悬停不透明
          },
          itemStyle: {
            opacity: 1,
            borderWidth: 2,
            borderColor: '#fff',
          },
          symbolSize: 8, // 悬停点变大
        },
        blur: {
        lineStyle: {
          opacity: 0.2, // 非悬停线条变透明
        },
        itemStyle: {
          opacity: 0.2,
        },
      },
      }
    })
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  
  return {
    backgroundColor: 'transparent',
    grid: { 
      left: '3%', 
      right: '4%', 
      bottom: '15%', 
      top: '15%', 
      containLabel: true 
    },
    legend: {
      data: seriesData.value.map(s => s.name),
      textStyle: { color: textColor, fontSize: 10 },
      top: 0,
      type: 'scroll',
      pageIconColor: textColor,
      pageTextStyle: { color: textColor },
    },
    xAxis: {
      type: 'category',
      data: generateHistoryData('', 100).dates,
      axisLine: { lineStyle: { color: gridColor } },
      axisLabel: { 
        color: textColor, 
        formatter: (v: string) => v.slice(5),
        rotate: 0,
        interval: 4
      },
    },
    yAxis: {
      type: 'log',
      name: 'Commits',
      nameLocation: 'end',
      nameTextStyle: { color: textColor, fontSize: 11 },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: textColor },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    },
    series: seriesData.value,
    tooltip: {
      trigger: 'axis',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
    },
    // 全局 emphasis 配置
    emphasis: {
      focus: 'series',
      blurScope: 'coordinateSystem',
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
