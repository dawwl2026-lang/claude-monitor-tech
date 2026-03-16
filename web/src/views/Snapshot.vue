<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 搜索和筛选 -->
    <div class="flex flex-wrap gap-4 items-center">
      <el-input v-model="searchQuery" placeholder="搜索链/协议..." clearable
                class="w-64" />
      <el-select v-model="filterQuadrant" placeholder="筛选象限" clearable class="w-40">
        <el-option label="强势增长" value="强势" />
        <el-option label="价值洼地" value="价值" />
        <el-option label="资本驱动" value="资本" />
        <el-option label="观望区间" value="观望" />
      </el-select>
    </div>
    
    <!-- 图表区域 -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <!-- GitHub 提交量 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            🔧 协议近4周提交量
          </h3>
          <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">绿色≥100次为高活跃</el-tag>
        </div>
        <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
             :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          暂无数据
        </div>
        <GitHubCommitsChart v-else :data="chainScores" />
      </div>
      
      <!-- 各链 TVL -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            💰 各链 TVL
          </h3>
          <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">绿=上涨 红=下跌</el-tag>
        </div>
        <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
             :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          暂无数据
        </div>
        <TVLBarChart v-else :data="chainScores" />
      </div>
      
      <!-- 效率矩阵 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            📊 开发活跃度 vs 贡献者规模（效率矩阵）
          </h3>
        </div>
        <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
             :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          暂无数据
        </div>
        <EfficiencyMatrixChart v-else :data="chainScores" />
      </div>
      
      <!-- Top 链 TVL 排名 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            🏆 各链 TVL 排名
          </h3>
          <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">Top 15</el-tag>
        </div>
        <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
             :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          暂无数据
        </div>
        <TopChainsChart v-else :data="chainScores" :max-items="15" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import GitHubCommitsChart from '@/components/charts/GitHubCommitsChart.vue'
import TVLBarChart from '@/components/charts/TVLBarChart.vue'
import EfficiencyMatrixChart from '@/components/charts/EfficiencyMatrixChart.vue'
import TopChainsChart from '@/components/charts/TopChainsChart.vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { chainScores } = storeToRefs(signalsStore)

const searchQuery = ref('')
const filterQuadrant = ref('')
</script>
