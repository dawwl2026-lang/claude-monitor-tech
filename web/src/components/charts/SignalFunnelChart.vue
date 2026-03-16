<template>
  <div ref="chartRef" class="w-full h-full min-h-[350px]"></div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import * as echarts from 'echarts'

const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null
const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const funnelData = [
  { value: 100, name: '开发者活动（P4）', lead: '领先 6~12 周' },
  { value: 80, name: 'TVL变化（P4/P1）', lead: '领先 2~4 周' },
  { value: 65, name: '链上资金流（P1）', lead: '领先 1~2 周' },
  { value: 50, name: '衍生品定价（P2）', lead: '领先 0~1 周' },
  { value: 35, name: '搜索/情绪（P3）', lead: '同步/滞后' },
  { value: 20, name: '代币价格', lead: '结果' },
]

const colors = ['#3fb950', '#58a6ff', '#bc8cff', '#e3b341', '#f0883e', '#f85149']

const option = computed<echarts.EChartsOption>(() => {
  const textColor = isDark.value ? '#c9d1d9' : '#1e293b'
  
  return {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'item',
      backgroundColor: isDark.value ? '#161b22' : '#ffffff',
      borderColor: isDark.value ? '#30363d' : '#e2e8f0',
      textStyle: { color: textColor },
      formatter: (params: any) => {
        const data = funnelData[params.dataIndex]
        return `<b>${data.name}</b><br/>权重: ${data.value}%<br/>${data.lead}`
      },
    },
    series: [
      {
        type: 'funnel',
        left: '10%',
        top: '10%',
        bottom: '10%',
        width: '80%',
        min: 0,
        max: 100,
        minSize: '0%',
        maxSize: '100%',
        sort: 'descending',
        gap: 2,
        label: {
          show: true,
          position: 'inside',
          formatter: (p: any) => {
            const data = funnelData[p.dataIndex]
            return `{name|${data.name}}\n{weight|权重 ${data.value}%}  {lead|${data.lead}}`
          },
          rich: {
            name: { fontSize: 12, fontWeight: 'bold', color: '#fff' },
            weight: { fontSize: 11, color: '#fff' },
            lead: { fontSize: 10, color: 'rgba(255,255,255,0.8)' },
          },
        },
        labelLine: {
          length: 10,
          lineStyle: {
            width: 1,
            type: 'solid',
          },
        },
        itemStyle: {
          borderColor: isDark.value ? '#30363d' : '#e2e8f0',
          borderWidth: 1,
        },
        emphasis: {
          label: {
            fontSize: 14,
          },
        },
        data: funnelData.map((d, i) => ({
          value: d.value,
          name: d.name,
          itemStyle: { color: colors[i] },
        })),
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
  // 确保初始数据被渲染
  if (chart) {
    chart.setOption(option.value, true)
  }
})
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  chart?.dispose()
})
</script>
