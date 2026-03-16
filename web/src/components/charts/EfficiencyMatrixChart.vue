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
  return props.data
    .filter(d => d.commits_4w > 0)
    .map(d => ({
      name: d.name,
      value: [
        d.contributors_total || 0,
        d.commits_4w
      ],
      tvl: d.tvl_b,
      itemStyle: {
        color: d.commits_4w >= 200 ? '#3fb950' : d.commits_4w >= 100 ? '#e3b341' : '#58a6ff',
      },
      symbolSize: Math.max(15, Math.min(40, (d.contributors_total || 100) / 20)),
    }))
})

const medianX = computed(() => {
  const values = scatterData.value.map(d => d.value[0]).sort((a, b) => a - b)
  const mid = Math.floor(values.length / 2)
  return values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2
})

const medianY = computed(() => {
  const values = scatterData.value.map(d => d.value[1]).sort((a, b) => a - b)
  const mid = Math.floor(values.length / 2)
  return values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2
})

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  const gridColor = isDark.value ? '#30363d' : '#e2e8f0'
  const mx = medianX.value
  const my = medianY.value
  
  return {
    backgroundColor: 'transparent',
    grid: { left: '10%', right: '10%', bottom: '15%', top: '15%' },
    xAxis: {
      type: 'value',
      name: '历史贡献者总数',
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
      // 象限背景色块
      {
        type: 'scatter',
        data: [],
        markArea: {
          silent: true,
          itemStyle: { opacity: 0.06 },
          data: [
            // 左上：价值洼地
            [{ xAxis: 0, yAxis: my }, { xAxis: mx, yAxis: 500 }],
            // 右上：高活跃
            [{ xAxis: mx, yAxis: my }, { xAxis: 1500, yAxis: 500 }],
            // 左下：观望
            [{ xAxis: 0, yAxis: 0 }, { xAxis: mx, yAxis: my }],
            // 右下：资本驱动
            [{ xAxis: mx, yAxis: 0 }, { xAxis: 1500, yAxis: my }],
          ],
        },
      },
      // 中位线
      {
        type: 'scatter',
        data: [],
        markLine: {
          silent: true,
          lineStyle: { type: 'dashed', color: '#555', width: 1.5 },
          data: [
            { xAxis: mx },
            { yAxis: my },
          ],
        },
      },
      // 散点数据
      {
        type: 'scatter',
        data: scatterData.value,
        label: {
          show: true,
          formatter: '{b}',
          position: 'top',
          color: textColor,
          fontSize: 10,
        },
        emphasis: {
          focus: 'self',
          label: { show: true, fontSize: 12, fontWeight: 'bold' },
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
        return `<b>${d.name}</b><br/>贡献者: ${d.value[0]}<br/>近4周提交: ${d.value[1]}<br/>TVL: $${d.tvl?.toFixed(2) || 0}B`
      },
    },
    graphic: [
      { type: 'text', left: '15%', top: '18%', style: { text: '🔵 价值洼地', fill: '#58a6ff', fontSize: 11, opacity: 0.7 } },
      { type: 'text', right: '15%', top: '18%', style: { text: '🟢 高活跃', fill: '#3fb950', fontSize: 11, opacity: 0.7 } },
      { type: 'text', left: '15%', bottom: '18%', style: { text: '🔴 观望', fill: '#f85149', fontSize: 11, opacity: 0.7 } },
      { type: 'text', right: '15%', bottom: '18%', style: { text: '🟡 资本驱动', fill: '#e3b341', fontSize: 11, opacity: 0.7 } },
    ],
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
