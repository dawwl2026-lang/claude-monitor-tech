<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 搜索和筛选 -->
    <div class="flex flex-wrap gap-4 items-center">
      <el-input v-model="searchQuery" placeholder="搜索链/协议..." clearable
                class="w-64" :prefix-icon="Search" />
      <el-select v-model="filterQuadrant" placeholder="筛选象限" clearable class="w-40">
        <el-option label="强势增长" value="强势" />
        <el-option label="价值洼地" value="价值" />
        <el-option label="资本驱动" value="资本" />
        <el-option label="观望区间" value="观望" />
      </el-select>
      <el-radio-group v-model="sortBy">
        <el-radio-button label="score">按评分</el-radio-button>
        <el-radio-button label="tvl">按 TVL</el-radio-button>
        <el-radio-button label="dev">按开发</el-radio-button>
      </el-radio-group>
    </div>
    
    <!-- 链列表表格 -->
    <div class="chart-container overflow-hidden"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <el-table :data="filteredChains" stripe style="width: 100%" 
                :header-cell-class-name="() => isDark ? 'dark-header' : ''">
        <el-table-column type="index" width="50" align="center" />
        
        <el-table-column label="链/协议" min-width="120">
          <template #default="{ row }">
            <div class="flex items-center gap-2">
              <span class="font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
                {{ row.name }}
              </span>
            </div>
          </template>
        </el-table-column>
        
        <el-table-column label="综合评分" width="120" sortable sort-by="opportunity_score">
          <template #default="{ row }">
            <el-tag :type="getScoreTagType(row.opportunity_score)" effect="dark">
              {{ row.opportunity_score.toFixed(0) }}
            </el-tag>
          </template>
        </el-table-column>
        
        <el-table-column label="象限" width="140">
          <template #default="{ row }">
            <span class="text-sm" :style="{ color: getQuadrantColor(row.quadrant) }">
              {{ row.quadrant }}
            </span>
          </template>
        </el-table-column>
        
        <el-table-column label="TVL" width="120" sortable sort-by="tvl_b">
          <template #default="{ row }">
            <span class="tabular-nums">${{ row.tvl_b.toFixed(2) }}B</span>
          </template>
        </el-table-column>
        
        <el-table-column label="TVL 7日变化" width="140" sortable sort-by="tvl_change_7d_pct">
          <template #default="{ row }">
            <span :class="getChangeClass(row.tvl_change_7d_pct)">
              {{ row.tvl_change_7d_pct > 0 ? '+' : '' }}{{ row.tvl_change_7d_pct.toFixed(2) }}%
            </span>
          </template>
        </el-table-column>
        
        <el-table-column label="近4周提交" width="120" sortable sort-by="commits_4w">
          <template #default="{ row }">
            <span class="tabular-nums">{{ row.commits_4w }}</span>
          </template>
        </el-table-column>
        
        <el-table-column label="分项评分" min-width="200">
          <template #default="{ row }">
            <div class="flex gap-2 text-xs">
              <span class="px-2 py-1 rounded" :class="isDark ? 'bg-dark-inset' : 'bg-light-inset'">
                TVL: {{ row.tvl_momentum.toFixed(0) }}
              </span>
              <span class="px-2 py-1 rounded" :class="isDark ? 'bg-dark-inset' : 'bg-light-inset'">
                Dev: {{ row.dev_score.toFixed(0) }}
              </span>
              <span class="px-2 py-1 rounded" :class="isDark ? 'bg-dark-inset' : 'bg-light-inset'">
                Eff: {{ row.efficiency_score.toFixed(0) }}
              </span>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>
    
    <!-- 选中链详情（简化版） -->
    <div v-if="selectedChain" class="chart-container"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-4" :class="isDark ? 'text-white' : 'text-slate-800'">
        {{ selectedChain.name }} 详情
      </h3>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div v-for="(value, key) in chainDetails" :key="key"
             class="p-4 rounded-lg" :class="isDark ? 'bg-dark-inset' : 'bg-light-inset'">
          <div class="text-sm opacity-70">{{ key }}</div>
          <div class="text-xl font-bold mt-1">{{ value }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import { Search } from '@element-plus/icons-vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { chainScores } = storeToRefs(signalsStore)

const searchQuery = ref('')
const filterQuadrant = ref('')
const sortBy = ref<'score' | 'tvl' | 'dev'>('score')
const selectedChainName = ref<string | null>(null)

const filteredChains = computed(() => {
  let result = [...chainScores.value]
  
  // 搜索筛选
  if (searchQuery.value) {
    const q = searchQuery.value.toLowerCase()
    result = result.filter(c => c.name.toLowerCase().includes(q))
  }
  
  // 象限筛选
  if (filterQuadrant.value) {
    result = result.filter(c => c.quadrant.includes(filterQuadrant.value))
  }
  
  // 排序
  result.sort((a, b) => {
    switch (sortBy.value) {
      case 'tvl': return b.tvl_b - a.tvl_b
      case 'dev': return b.commits_4w - a.commits_4w
      default: return b.opportunity_score - a.opportunity_score
    }
  })
  
  return result
})

const selectedChain = computed(() => 
  chainScores.value.find(c => c.name === selectedChainName.value)
)

const chainDetails = computed(() => {
  if (!selectedChain.value) return {}
  const c = selectedChain.value
  return {
    '综合评分': c.opportunity_score.toFixed(1),
    'TVL': `$${c.tvl_b.toFixed(2)}B`,
    'TVL 7日': `${c.tvl_change_7d_pct > 0 ? '+' : ''}${c.tvl_change_7d_pct.toFixed(2)}%`,
    'TVL 1日': `${c.tvl_change_1d_pct > 0 ? '+' : ''}${c.tvl_change_1d_pct.toFixed(2)}%`,
    '提交(4周)': c.commits_4w,
    '提交(1周)': c.commits_1w,
    'TVL动量': c.tvl_momentum.toFixed(1),
    '开发评分': c.dev_score.toFixed(1),
  }
})

function getScoreTagType(score: number): string {
  if (score >= 60) return 'success'
  if (score >= 40) return 'warning'
  return 'danger'
}

function getQuadrantColor(quadrant: string): string {
  if (quadrant.includes('强势')) return '#3fb950'
  if (quadrant.includes('价值')) return '#58a6ff'
  if (quadrant.includes('资本')) return '#e3b341'
  return '#f85149'
}

function getChangeClass(change: number): string {
  if (change > 0) return 'text-accent-green'
  if (change < 0) return 'text-accent-red'
  return isDark.value ? 'text-gray-400' : 'text-slate-400'
}
</script>

<style scoped>
.dark-header {
  background-color: #21262d !important;
  color: #c9d1d9 !important;
}
</style>
