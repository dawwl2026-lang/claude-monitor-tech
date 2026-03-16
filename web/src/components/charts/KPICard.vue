<template>
  <div class="kpi-card relative overflow-hidden group cursor-pointer"
       :class="{ 'ring-2 ring-accent-blue': selected }"
       @click="$emit('click')">
    <!-- 背景渐变 -->
    <div class="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
         :class="gradientClass"></div>
    
    <div class="relative z-10">
      <!-- 标题 -->
      <div class="flex items-center gap-2 mb-2">
        <el-icon :size="16" :class="iconColor">
          <component :is="icon" />
        </el-icon>
        <span class="text-sm font-medium"
              :class="isDark ? 'text-gray-400' : 'text-slate-500'">
          {{ title }}
        </span>
      </div>
      
      <!-- 数值 -->
      <div class="flex items-baseline gap-2">
        <span class="text-3xl font-bold tabular-nums"
              :class="isDark ? 'text-white' : 'text-slate-800'">
          {{ formattedValue }}
        </span>
        <span v-if="unit" class="text-sm"
              :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          {{ unit }}
        </span>
      </div>
      
      <!-- 变化指示 -->
      <div v-if="change !== undefined" class="flex items-center gap-1 mt-2">
        <el-icon :size="14" :class="changeColor">
          <CaretTop v-if="change > 0" />
          <CaretBottom v-else-if="change < 0" />
          <Minus v-else />
        </el-icon>
        <span class="text-sm font-medium" :class="changeColor">
          {{ Math.abs(change).toFixed(1) }}%
        </span>
        <span class="text-xs ml-1"
              :class="isDark ? 'text-gray-500' : 'text-slate-400'">
          vs 上周
        </span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { CaretTop, CaretBottom, Minus } from '@element-plus/icons-vue'

interface Props {
  title: string
  value: number
  unit?: string
  icon: string
  change?: number
  color?: 'blue' | 'green' | 'gold' | 'purple' | 'red'
  selected?: boolean
  prefix?: string
}

const props = withDefaults(defineProps<Props>(), {
  unit: '',
  color: 'blue',
  selected: false,
  prefix: '',
})

defineEmits<{
  click: []
}>()

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const formattedValue = computed(() => {
  if (props.value >= 1e9) {
    return props.prefix + (props.value / 1e9).toFixed(2) + 'B'
  } else if (props.value >= 1e6) {
    return props.prefix + (props.value / 1e6).toFixed(2) + 'M'
  } else if (props.value >= 1e3) {
    return props.prefix + (props.value / 1e3).toFixed(2) + 'K'
  }
  return props.prefix + props.value.toLocaleString()
})

const gradientClass = computed(() => {
  const gradients: Record<string, string> = {
    blue: 'bg-gradient-to-br from-accent-blue/10 to-transparent',
    green: 'bg-gradient-to-br from-accent-green/10 to-transparent',
    gold: 'bg-gradient-to-br from-accent-gold/10 to-transparent',
    purple: 'bg-gradient-to-br from-accent-purple/10 to-transparent',
    red: 'bg-gradient-to-br from-accent-red/10 to-transparent',
  }
  return gradients[props.color]
})

const iconColor = computed(() => {
  const colors: Record<string, string> = {
    blue: 'text-accent-blue',
    green: 'text-accent-green',
    gold: 'text-accent-gold',
    purple: 'text-accent-purple',
    red: 'text-accent-red',
  }
  return colors[props.color]
})

const changeColor = computed(() => {
  if (props.change === undefined) return ''
  if (props.change > 0) return 'text-accent-green'
  if (props.change < 0) return 'text-accent-red'
  return isDark.value ? 'text-gray-500' : 'text-slate-400'
})
</script>
