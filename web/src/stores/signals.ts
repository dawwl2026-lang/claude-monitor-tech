import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { SignalsResponse, ChainScore, BTCCycle } from '@/types/signals'
import { fetchSignals, triggerRefresh } from '@/api/signals'

export const useSignalsStore = defineStore('signals', () => {
  // 状态
  const data = ref<SignalsResponse | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const lastUpdated = ref<Date | null>(null)
  const refreshing = ref(false)

  // 计算属性
  const chainScores = computed<ChainScore[]>(() => 
    data.value?.signals.chain_scores || []
  )

  const btcCycle = computed<BTCCycle | null>(() => 
    data.value?.signals.btc_cycle || null
  )

  const devEcosystem = computed(() => 
    data.value?.signals.dev_ecosystem || null
  )

  const dataQuality = computed(() => 
    data.value?.signals.data_quality || null
  )

  const signalEvaluation = computed(() => 
    data.value?.signals.signal_evaluation || null
  )

  const changeTracking = computed(() => 
    data.value?.signals.change_tracking || null
  )

  // 按评分排序的链
  const sortedChains = computed(() => 
    [...chainScores.value].sort((a, b) => b.opportunity_score - a.opportunity_score)
  )

  // 象限分组
  const chainsByQuadrant = computed(() => {
    const groups: Record<string, ChainScore[]> = {}
    chainScores.value.forEach(chain => {
      const q = chain.quadrant
      if (!groups[q]) groups[q] = []
      groups[q].push(chain)
    })
    return groups
  })

  // 方法
  async function loadSignals() {
    loading.value = true
    error.value = null
    try {
      data.value = await fetchSignals()
      lastUpdated.value = new Date()
    } catch (err) {
      error.value = err instanceof Error ? err.message : '未知错误'
      console.error('加载信号失败:', err)
    } finally {
      loading.value = false
    }
  }

  async function refresh() {
    refreshing.value = true
    try {
      await triggerRefresh()
      // 刷新后重新加载数据
      await loadSignals()
    } catch (err) {
      error.value = err instanceof Error ? err.message : '刷新失败'
      console.error('刷新失败:', err)
    } finally {
      refreshing.value = false
    }
  }

  // 获取链颜色（用于图表）
  function getChainColor(chainName: string): string {
    const colors = [
      '#58a6ff', '#3fb950', '#e3b341', '#bc8cff', '#f85149',
      '#79c0ff', '#56d364', '#ffa657', '#d2a8ff', '#ff7b72',
      '#a371f7', '#3fb950', '#58a6ff', '#e3b341', '#f0883e'
    ]
    const index = chainScores.value.findIndex(c => c.name === chainName)
    return colors[index % colors.length]
  }

  return {
    data,
    loading,
    error,
    lastUpdated,
    refreshing,
    chainScores,
    btcCycle,
    devEcosystem,
    dataQuality,
    signalEvaluation,
    changeTracking,
    sortedChains,
    chainsByQuadrant,
    loadSignals,
    refresh,
    getChainColor,
  }
})
