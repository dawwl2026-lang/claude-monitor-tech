<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 第一行：TVL 历史趋势 - 全宽 -->
    <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <div class="flex items-center justify-between mb-4">
        <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          📈 各链 TVL 历史趋势
        </h3>
        <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">变化指数，初始=100</el-tag>
      </div>
      <TVLHistoryChart :data="chainScores" />
    </div>
    
    <!-- 第二行：开发活跃度历史趋势 - 全宽 -->
    <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <div class="flex items-center justify-between mb-4">
        <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          🔧 协议开发活跃度历史趋势
        </h3>
        <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">对数轴</el-tag>
      </div>
      <DevHistoryChart :data="chainScores" />
    </div>
    
    <!-- 第三行：变化率图表 - 左右排列 -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <!-- TVL 周度变化率 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            📊 TVL 周度变化率
          </h3>
        </div>
        <ChangeRateChart :data="chainScores" type="tvl" />
      </div>
      
      <!-- 开发活跃度周度变化 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            📉 开发活跃度周度绝对变化量
          </h3>
        </div>
        <ChangeRateChart :data="chainScores" type="dev" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import TVLHistoryChart from '@/components/charts/TVLHistoryChart.vue'
import DevHistoryChart from '@/components/charts/DevHistoryChart.vue'
import ChangeRateChart from '@/components/charts/ChangeRateChart.vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { chainScores } = storeToRefs(signalsStore)
</script>
