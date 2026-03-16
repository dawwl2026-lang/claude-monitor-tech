<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 校验结论 -->
    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      <div v-for="item in qualityConclusions" :key="item.item"
           class="p-4 rounded-xl border transition-all hover:scale-[1.02]"
           :class="getConclusionCardClass(item.status)">
        <div class="flex items-start justify-between">
          <div>
            <div class="text-sm opacity-70 mb-1">{{ item.item }}</div>
            <div class="font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
              {{ item.status }}
            </div>
          </div>
          <el-icon :size="24" :class="getConclusionIconClass(item.status)">
            <CircleCheck v-if="item.status.includes('通过') || item.status.includes('可用')" />
            <CircleClose v-else-if="item.status.includes('失败')" />
            <Warning v-else />
          </el-icon>
        </div>
        <div class="text-xs mt-2 opacity-60">{{ item.detail }}</div>
      </div>
    </div>
    
    <!-- 数据质量详情 -->
    <div class="chart-container p-6"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-4" :class="isDark ? 'text-white' : 'text-slate-800'">
        数据质量保障机制
      </h3>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div v-for="(mechanism, index) in qualityMechanisms" :key="index"
             class="p-4 rounded-lg border"
             :class="isDark ? 'bg-dark-inset border-dark-border' : 'bg-light-inset border-light-border'">
          <div class="flex items-center gap-3 mb-2">
            <el-icon :size="20" class="text-accent-green"><CircleCheck /></el-icon>
            <span class="font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
              {{ mechanism.title }}
            </span>
          </div>
          <p class="text-sm opacity-70">{{ mechanism.description }}</p>
        </div>
      </div>
    </div>
    
    <!-- 数据来源 -->
    <div class="chart-container overflow-hidden"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold p-4 border-b" 
          :class="[isDark ? 'text-white border-dark-border' : 'text-slate-800 border-light-border']">
        数据来源与可靠性
      </h3>
      <el-table :data="dataSources" stripe style="width: 100%">
        <el-table-column label="数据类型" min-width="140">
          <template #default="{ row }">
            <span class="font-bold">{{ row.type }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="权威来源" min-width="160">
          <template #default="{ row }">
            <span class="text-accent-blue">{{ row.source }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="可靠性" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.reliability === '高' ? 'success' : 'warning'" effect="dark">
              {{ row.reliability }}
            </el-tag>
          </template>
        </el-table-column>
        
        <el-table-column label="选择原因" min-width="250">
          <template #default="{ row }">
            <span class="text-sm opacity-70">{{ row.reason }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="备选来源" min-width="120">
          <template #default="{ row }">
            <span class="text-sm">{{ row.alternative || '无' }}</span>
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
import { CircleCheck, CircleClose, Warning } from '@element-plus/icons-vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { dataQuality } = storeToRefs(signalsStore)

const qualityConclusions = computed(() => 
  dataQuality.value?.conclusions || []
)

const qualityMechanisms = [
  {
    title: 'Binance 自动校准',
    description: '每次生成 Dashboard 时，自动调用 Binance 月K线 API 校准近 24 个月的 BTC 价格。硬编码仅作兜底。',
  },
  {
    title: 'DeFiLlama 自动校准',
    description: '每次生成 Dashboard 时，自动调用 DeFiLlama 历史 API 校准近 24 个月的 TVL 数据。',
  },
  {
    title: '实时双源交叉验证',
    description: 'BTC 实时价格同时从 Binance 和 CoinGecko 获取，计算源间偏差。偏差 >1% 自动标红告警。',
  },
  {
    title: 'Electric Capital 数据',
    description: '使用 Electric Capital Open Dev Data（eco_mads.parquet）校准开发者月活数据。',
  },
]

const dataSources = [
  {
    type: 'BTC 实时价格',
    source: 'Binance BTCUSDT',
    reliability: '高',
    reason: '全球交易量最大的交易所，BTCUSDT 是流动性最深的交易对，价格发现功能最强',
    alternative: 'CoinGecko',
  },
  {
    type: 'BTC 历史月度价格',
    source: 'Binance 月K线',
    reliability: '高',
    reason: '交易所原始K线数据，精确到开/高/低/收，可追溯到 2017 年',
    alternative: 'TradingView',
  },
  {
    type: '链上 TVL',
    source: 'DeFiLlama',
    reliability: '中高',
    reason: 'DeFi TVL 行业标准数据源，覆盖 200+ 链、5000+ 协议',
    alternative: 'DeBank',
  },
  {
    type: 'GitHub 开发活跃度',
    source: 'GitHub API',
    reliability: '高',
    reason: '代码托管平台原始数据，唯一权威源',
    alternative: '无（唯一源）',
  },
  {
    type: '开发者月度活跃数',
    source: 'Electric Capital',
    reliability: '高',
    reason: '开源原始数据，覆盖 8000+ 生态系统，月度精确统计',
    alternative: 'Santiment',
  },
]

function getConclusionCardClass(status: string): string {
  const baseClasses = isDark.value 
    ? 'bg-dark-surface border-dark-border' 
    : 'bg-light-surface border-light-border'
  
  if (status.includes('通过') || status.includes('可用')) {
    return baseClasses + ' border-l-4 border-l-accent-green'
  }
  if (status.includes('失败')) {
    return baseClasses + ' border-l-4 border-l-accent-red'
  }
  return baseClasses + ' border-l-4 border-l-accent-gold'
}

function getConclusionIconClass(status: string): string {
  if (status.includes('通过') || status.includes('可用')) return 'text-accent-green'
  if (status.includes('失败')) return 'text-accent-red'
  return 'text-accent-gold'
}
</script>
