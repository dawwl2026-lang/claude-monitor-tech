<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 总体置信度卡片 -->
    <div v-if="signalEvaluation" class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div class="p-6 rounded-xl border kpi-card relative overflow-hidden"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="absolute top-0 right-0 p-4 opacity-10">
          <el-icon :size="80"><TrendCharts /></el-icon>
        </div>
        <div class="text-sm opacity-70 mb-2">总体置信度</div>
        <div class="text-4xl font-bold" 
             :class="getConfidenceColor(signalEvaluation.overall_confidence)">
          {{ signalEvaluation.overall_confidence }}
        </div>
        <div class="text-sm mt-2 opacity-70">/ 100</div>
      </div>
      
      <div class="p-6 rounded-xl border kpi-card"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="text-sm opacity-70 mb-2">有效独立信号</div>
        <div class="text-4xl font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          {{ signalEvaluation.effective_independent_signals }}
        </div>
        <div class="text-sm mt-2" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
          基于 Spearman 相关分析
        </div>
      </div>
      
      <div class="p-6 rounded-xl border kpi-card"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="text-sm opacity-70 mb-2">当前阶段建议</div>
        <div class="text-sm leading-relaxed" :class="isDark ? 'text-gray-300' : 'text-slate-600'">
          {{ signalEvaluation.current_phase_note }}
        </div>
      </div>
    </div>
    
    <!-- 图表区域 -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <!-- 综合机会评分 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            🎯 综合机会评分
          </h3>
          <div class="flex gap-2">
            <el-tag size="small" type="success" effect="plain">≥60 优先</el-tag>
            <el-tag size="small" type="warning" effect="plain">40-59 次要</el-tag>
          </div>
        </div>
        <ScoreBarChart :data="chainScores" :max-items="12" />
      </div>
      
      <!-- 四象限分析 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            🔲 四象限分析：开发动量 vs TVL动量
          </h3>
        </div>
        <QuadrantChart :data="chainScores" />
      </div>
      
      <!-- 先导信号层级漏斗 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            ⚡ 先导信号层级
          </h3>
          <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">漏斗越宽=越早期信号</el-tag>
        </div>
        <SignalFunnelChart />
      </div>
      
      <!-- 分项评分拆解 -->
      <div class="chart-container" :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            📋 分项评分拆解（Top 6）
          </h3>
          <el-tag size="small" :type="isDark ? 'info' : 'info'" effect="plain">TVL 40% + Dev 30% + Eff 30%</el-tag>
        </div>
        <ScoreBreakdownChart :data="chainScores" />
      </div>
    </div>
    
    <!-- 逐信号评估表格 -->
    <div class="chart-container overflow-hidden"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold p-4 border-b" 
          :class="[isDark ? 'text-white border-dark-border' : 'text-slate-800 border-light-border']">
        逐信号质量评估
      </h3>
      <el-table :data="signalTableData" stripe style="width: 100%">
        <el-table-column label="信号" min-width="140">
          <template #default="{ row }">
            <span class="font-medium">{{ row.name }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="置信度" width="120">
          <template #default="{ row }">
            <div class="flex items-center gap-2">
              <el-progress :percentage="row.confidence" :color="getProgressColor" :show-text="false" class="w-16" />
              <span class="font-bold" :class="getConfidenceColor(row.confidence)">{{ row.confidence }}</span>
            </div>
          </template>
        </el-table-column>
        
        <el-table-column label="数据质量" width="100" align="center">
          <template #default="{ row }">
            <span class="text-sm">{{ row.data_quality }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="区分度" width="100" align="center">
          <template #default="{ row }">
            <span class="text-sm">{{ row.discrimination }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="阶段适用性" width="120" align="center">
          <template #default="{ row }">
            <span class="text-sm">{{ row.phase_relevance }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="时效性" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="getTemporalType(row.temporal)">
              {{ row.temporal }}
            </el-tag>
          </template>
        </el-table-column>
        
        <el-table-column label="说明" min-width="200">
          <template #default="{ row }">
            <span class="text-sm opacity-70">{{ row.note }}</span>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import { TrendCharts } from '@element-plus/icons-vue'
import ScoreBarChart from '@/components/charts/ScoreBarChart.vue'
import QuadrantChart from '@/components/charts/QuadrantChart.vue'
import SignalFunnelChart from '@/components/charts/SignalFunnelChart.vue'
import ScoreBreakdownChart from '@/components/charts/ScoreBreakdownChart.vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { chainScores, signalEvaluation } = storeToRefs(signalsStore)

const signalNames: Record<string, string> = {
  'dev_activity': '开发者活跃度',
  'capital_efficiency': '资本效率',
  'opportunity_score': '综合机会评分',
  'quadrant': '象限分类',
  'tvl_momentum': 'TVL 动量',
}

const signalTableData = computed(() => {
  if (!signalEvaluation.value) return []
  return Object.entries(signalEvaluation.value.per_signal).map(([key, val]) => ({
    name: signalNames[key] || key,
    ...val,
  }))
})

const getProgressColor = (percentage: number) => {
  if (percentage >= 80) return '#3fb950'
  if (percentage >= 60) return '#e3b341'
  return '#f85149'
}

function getConfidenceColor(score: number): string {
  if (score >= 80) return 'text-accent-green'
  if (score >= 60) return 'text-accent-gold'
  return 'text-accent-red'
}

function getTemporalType(temporal: string): string {
  if (temporal.includes('领先')) return 'success'
  if (temporal.includes('同步')) return 'warning'
  return 'info'
}
</script>
