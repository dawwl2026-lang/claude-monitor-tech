<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 加载状态 -->
    <div v-if="loading" class="flex items-center justify-center py-20">
      <el-icon class="is-loading" :size="32" :class="isDark ? 'text-gray-400' : 'text-slate-400'">
        <Loading />
      </el-icon>
      <span class="ml-3" :class="isDark ? 'text-gray-400' : 'text-slate-500'">加载数据中...</span>
    </div>
    
    <!-- 错误状态 -->
    <div v-else-if="error" class="p-6 rounded-xl border text-center"
         :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
      <el-icon :size="48" class="text-accent-red mb-4"><CircleClose /></el-icon>
      <p :class="isDark ? 'text-gray-300' : 'text-slate-600'">{{ error }}</p>
      <el-button type="primary" class="mt-4" @click="loadSignals">重试</el-button>
    </div>
    
    <!-- 正常内容 -->
    <template v-else>
      <!-- KPI 卡片行 -->
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard title="BTC 价格" :value="btcPrice" prefix="$" :change="btcChange" 
                 icon="Money" color="gold" />
        <KPICard title="周期进度" :value="cycleProgress" unit="%" 
                 icon="Timer" color="blue" />
        <KPICard title="监控链数" :value="chainCount" 
                 icon="Connection" color="green" />
        <KPICard title="月活开发者" :value="devCount" 
                 icon="User" color="purple" :change="devChange" />
      </div>
      
      <!-- 数据时间戳 -->
      <div class="text-sm text-right" :class="isDark ? 'text-gray-500' : 'text-slate-400'">
        数据更新时间: {{ lastUpdated?.toLocaleString() || '未知' }}
      </div>

      <!-- 变化追踪摘要 -->
      <div v-if="changeTracking" class="p-3 rounded-lg border-l-4 text-sm"
           :class="isDark
             ? 'bg-dark-surface border-accent-blue text-gray-300'
             : 'bg-blue-50 border-accent-blue text-slate-600'">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span class="opacity-60">vs {{ changeTracking.previous_update }}</span>
          <span v-if="changeTracking.total_tvl_change"
                :class="changeTracking.total_tvl_change > 0 ? 'text-accent-green' : 'text-accent-red'"
                class="font-semibold">
            TVL {{ changeTracking.total_tvl_change > 0 ? '↑' : '↓' }}
          </span>
          <span v-for="m in changeTracking.quadrant_migrations" :key="m.name" class="text-accent-blue font-semibold">
            🔄 {{ m.name }}: {{ m.from }} → {{ m.to }}
          </span>
          <span v-for="s in changeTracking.score_changes.slice(0, 3)" :key="s.name"
                :class="s.delta > 0 ? 'text-accent-green' : 'text-accent-red'">
            {{ s.name }} {{ s.delta > 0 ? '↑' : '↓' }}{{ Math.abs(s.delta).toFixed(1) }}
          </span>
        </div>
      </div>
      <div v-else class="p-3 rounded-lg border-l-4 text-sm opacity-60"
           :class="isDark
             ? 'bg-dark-surface border-gray-600 text-gray-400'
             : 'bg-gray-50 border-gray-300 text-slate-400'">
        首次生成快照，下次更新后将显示变化追踪
      </div>

      <!-- 主要内容区 -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <!-- 链评分排行 -->
        <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
              🎯 综合评分排行
            </h3>
            <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">
              {{ chainScores.length }} 条链
            </el-tag>
          </div>
          <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
               :class="isDark ? 'text-gray-500' : 'text-slate-400'">
            暂无数据
          </div>
          <ScoreBarChart v-else :data="chainScores" :max-items="12" />
        </div>
        
        <!-- 象限分布 -->
        <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
              🔲 四象限分布
            </h3>
            <el-tooltip content="横轴: TVL变化率, 纵轴: 开发活跃度">
              <el-icon :class="isDark ? 'text-gray-400' : 'text-slate-400'"><InfoFilled /></el-icon>
            </el-tooltip>
          </div>
          <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
               :class="isDark ? 'text-gray-500' : 'text-slate-400'">
            暂无数据
          </div>
          <QuadrantChart v-else :data="chainScores" />
        </div>
      </div>
      
      <!-- 第二行图表 -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <!-- GitHub 提交量 -->
        <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
              🔧 协议近4周提交量
            </h3>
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
          </div>
          <div v-if="chainScores.length === 0" class="h-[300px] flex items-center justify-center"
               :class="isDark ? 'text-gray-500' : 'text-slate-400'">
            暂无数据
          </div>
          <TVLBarChart v-else :data="chainScores" />
        </div>
      </div>
      
      <!-- 象限统计 -->
      <div v-if="chainScores.length > 0" class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div v-for="(chains, quadrant) in chainsByQuadrant" :key="quadrant"
             class="p-4 rounded-xl border transition-all hover:scale-[1.02] cursor-pointer"
             :class="getQuadrantCardClass(quadrant)"
             @click="$router.push('/chains')">
          <div class="text-sm font-medium opacity-70">{{ quadrant }}</div>
          <div class="text-2xl font-bold mt-1">{{ chains.length }}</div>
          <div class="text-xs opacity-50 mt-1">{{ getTopChains(chains) }}</div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import KPICard from '@/components/charts/KPICard.vue'
import ScoreBarChart from '@/components/charts/ScoreBarChart.vue'
import QuadrantChart from '@/components/charts/QuadrantChart.vue'
import GitHubCommitsChart from '@/components/charts/GitHubCommitsChart.vue'
import TVLBarChart from '@/components/charts/TVLBarChart.vue'
import { InfoFilled, Loading, CircleClose } from '@element-plus/icons-vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { chainScores, btcCycle, devEcosystem, changeTracking, chainsByQuadrant, loading, error, lastUpdated } = storeToRefs(signalsStore)
const { loadSignals } = signalsStore

const btcPrice = computed(() => btcCycle.value?.btc_latest_price || 0)
const btcChange = computed(() => btcCycle.value?.btc_return_from_halving_pct || 0)
const cycleProgress = computed(() => btcCycle.value?.progress_pct || 0)
const chainCount = computed(() => chainScores.value.length)
const devCount = computed(() => devEcosystem.value?.monthly_active_devs || 0)
const devChange = computed(() => devEcosystem.value?.mom_change_pct || 0)

function getQuadrantCardClass(quadrant: string): string {
  const baseClasses = isDark.value 
    ? 'border-dark-border bg-dark-surface' 
    : 'border-light-border bg-light-surface'
  
  if (quadrant.includes('强势')) return baseClasses + ' border-l-4 border-l-accent-green'
  if (quadrant.includes('价值')) return baseClasses + ' border-l-4 border-l-accent-blue'
  if (quadrant.includes('资本')) return baseClasses + ' border-l-4 border-l-accent-gold'
  return baseClasses + ' border-l-4 border-l-accent-red'
}

function getTopChains(chains: any[]): string {
  return chains
    .slice(0, 3)
    .map(c => c.name)
    .join(', ') + (chains.length > 3 ? '...' : '')
}
</script>
