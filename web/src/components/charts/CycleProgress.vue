<template>
  <div class="space-y-4">
    <!-- 总体进度 -->
    <div class="flex items-center justify-between">
      <span class="text-sm font-medium" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
        周期进度
      </span>
      <span class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
        {{ progress.toFixed(1) }}%
      </span>
    </div>
    
    <!-- 进度条 -->
    <div class="relative">
      <div class="h-4 rounded-full overflow-hidden flex"
           :class="isDark ? 'bg-dark-inset' : 'bg-light-inset'">
        <div v-for="(phase, index) in phases" :key="index"
             class="h-full transition-all duration-500 relative group"
             :style="{ width: phase.width + '%', backgroundColor: phase.color }"
             :class="{ 'opacity-80': !phase.isCurrent, 'ring-2 ring-white': phase.isCurrent }">
          
          <!-- Tooltip -->
          <div class="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 rounded-lg text-xs whitespace-nowrap
                      opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-20"
               :class="isDark ? 'bg-dark-surface border border-dark-border text-gray-200' : 'bg-white border border-light-border text-slate-700 shadow-lg'">
            <div class="font-bold">{{ phase.name }}</div>
            <div class="text-[10px] opacity-70">{{ phase.range }}</div>
          </div>
        </div>
      </div>
      
      <!-- 当前位置标记 -->
      <div class="absolute top-1/2 -translate-y-1/2 w-0.5 h-6 bg-white shadow-lg rounded"
           :style="{ left: progress + '%' }">
        <div class="absolute -top-6 left-1/2 -translate-x-1/2 px-2 py-0.5 rounded text-[10px] font-bold bg-white text-slate-800 whitespace-nowrap">
          当前
        </div>
      </div>
    </div>
    
    <!-- 阶段标签 -->
    <div class="flex justify-between text-xs" :class="isDark ? 'text-gray-500' : 'text-slate-400'">
      <span>减半</span>
      <span>下次减半</span>
    </div>
    
    <!-- 当前阶段信息 -->
    <div v-if="cycle" class="p-4 rounded-lg border mt-4"
         :class="isDark ? 'bg-dark-surface/50 border-dark-border' : 'bg-light-surface/50 border-light-border'">
      <div class="flex items-center gap-3">
        <div class="w-3 h-3 rounded-full animate-pulse" :style="{ backgroundColor: currentPhaseColor }"></div>
        <div>
          <div class="font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
            {{ cycle.current_phase_cn }}
          </div>
          <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
            第 {{ cycle.cycle_number }} 轮周期 | 剩余 {{ cycle.days_until_next }} 天
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import type { BTCCycle } from '@/types/signals'

interface Props {
  cycle: BTCCycle | null
}

const props = defineProps<Props>()

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const progress = computed(() => props.cycle?.progress_pct || 0)

const phaseColors: Record<string, string> = {
  'Post-Halving Buildup': '#3fb950',
  'Main Bull Run': '#58a6ff',
  'Distribution & Correction': '#e3b341',
  'Bear Market Bottom': '#f85149',
  'Recovery & Accumulation': '#bc8cff',
  'Pre-Halving Rally': '#6e7681',
}

const phases = computed(() => {
  if (!props.cycle) return []
  
  return (props.cycle.phase_timeline || [])
    .filter(p => p.progress_range)
    .map(p => {
      const [start, end] = p.progress_range.split('-').map(x => parseFloat(x.replace('%', '')))
      return {
        name: p.phase_cn,
        range: `${p.start_date} ~ ${p.end_date}`,
        width: end - start,
        color: phaseColors[p.phase_en] || '#888',
        isCurrent: p.is_current,
      }
    })
})

const currentPhaseColor = computed(() => {
  const current = props.cycle?.current_phase_en
  return current ? phaseColors[current] : '#888'
})
</script>
