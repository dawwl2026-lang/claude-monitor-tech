<template>
  <header class="h-16 flex items-center justify-between px-6 border-b transition-colors duration-300"
          :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
    <!-- 左侧：页面标题 -->
    <div class="flex items-center gap-3">
      <h1 class="text-xl font-bold"
          :class="isDark ? 'text-white' : 'text-slate-800'">
        {{ currentRoute.meta?.title }}
      </h1>
      <!-- 时间显示 -->
      <div class="flex items-center gap-2">
        <!-- 数据更新时间 -->
        <div v-if="lastUpdated" 
             :class="isDark ? 'bg-dark-800/60 border-dark-600' : 'bg-slate-100 border-slate-300'"
             class="flex items-center gap-2 px-3 py-1.5 rounded-md border">
          <el-icon :class="isDark ? 'text-blue-400' : 'text-blue-600'" class="text-lg"><Clock /></el-icon>
          <div class="flex flex-col leading-tight">
            <span :class="isDark ? 'text-slate-400' : 'text-slate-500'" class="text-[10px] font-medium">数据更新</span>
            <div class="flex items-baseline gap-1.5">
              <span class="text-sm font-bold" :class="isDark ? 'text-slate-200' : 'text-slate-700'">
                {{ formattedDate }}
              </span>
              <span class="text-xs font-semibold" :class="isDark ? 'text-blue-400' : 'text-blue-600'">
                {{ formattedTimeUTC }}
              </span>
              <span class="text-[10px] px-1 rounded" :class="isDark ? 'bg-blue-500/20 text-blue-300' : 'bg-blue-100 text-blue-700'">UTC</span>
            </div>
          </div>
        </div>
        <!-- 当前时间 -->
        <div :class="isDark ? 'bg-dark-800/40 border-dark-700' : 'bg-slate-50 border-slate-200'"
             class="flex items-center gap-2 px-3 py-1.5 rounded-md border">
          <el-icon :class="isDark ? 'text-emerald-400' : 'text-emerald-600'" class="text-lg"><Clock /></el-icon>
          <div class="flex flex-col leading-tight">
            <span :class="isDark ? 'text-slate-500' : 'text-slate-400'" class="text-[10px] font-medium">当前时间</span>
            <div class="flex items-baseline gap-1.5">
              <span class="text-sm font-bold" :class="isDark ? 'text-slate-300' : 'text-slate-600'">
                {{ currentLocalDate }}
              </span>
              <span class="text-xs font-semibold" :class="isDark ? 'text-emerald-400' : 'text-emerald-600'">
                {{ currentLocalTime }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
    
    <!-- 右侧：操作按钮 -->
    <div class="flex items-center gap-3">
      <!-- 刷新按钮 -->
      <el-button 
        :type="isDark ? 'default' : 'primary'"
        :plain="isDark"
        :loading="refreshing"
        @click="handleRefresh"
        class="!rounded-lg">
        <el-icon class="mr-1"><Refresh /></el-icon>
        刷新数据
      </el-button>
      
      <!-- 主题切换 -->
      <el-button
        circle
        :type="isDark ? 'default' : 'default'"
        :plain="isDark"
        @click="toggleTheme"
        class="!rounded-lg">
        <el-icon :size="18">
          <Sunny v-if="isDark" />
          <Moon v-else />
        </el-icon>
      </el-button>
      
      <!-- 设置 -->
      <el-button
        circle
        :type="isDark ? 'default' : 'default'"
        :plain="isDark"
        @click="$router.push('/settings')"
        class="!rounded-lg">
        <el-icon><Setting /></el-icon>
      </el-button>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import { Refresh, Sunny, Moon, Setting, Clock } from '@element-plus/icons-vue'
import { format } from 'date-fns'
import { zhCN } from 'date-fns/locale'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)
const { toggleTheme } = appStore

const signalsStore = useSignalsStore()
const { lastUpdated, refreshing } = storeToRefs(signalsStore)

const currentRoute = useRoute()

const formattedDate = computed(() => {
  if (!lastUpdated.value) return ''
  const d = new Date(lastUpdated.value)
  return `${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`
})

const formattedTimeUTC = computed(() => {
  if (!lastUpdated.value) return ''
  const d = new Date(lastUpdated.value)
  return `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}:${String(d.getUTCSeconds()).padStart(2, '0')}`
})

// 当前时间（实时更新）
const now = ref(new Date())
let timeInterval: number | null = null

const currentLocalDate = computed(() => {
  const d = now.value
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
})

const currentLocalTime = computed(() => {
  const d = now.value
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}:${String(d.getSeconds()).padStart(2, '0')}`
})

onMounted(() => {
  timeInterval = window.setInterval(() => {
    now.value = new Date()
  }, 1000)
})

onUnmounted(() => {
  if (timeInterval) clearInterval(timeInterval)
})

async function handleRefresh() {
  await signalsStore.refresh()
}
</script>
