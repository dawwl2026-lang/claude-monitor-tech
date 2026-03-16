<template>
  <div class="max-w-3xl mx-auto space-y-6 animate-fade-in">
    <h2 class="text-2xl font-bold mb-6" :class="isDark ? 'text-white' : 'text-slate-800'">
      设置
    </h2>
    
    <!-- 外观设置 -->
    <div class="chart-container p-6"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-6 flex items-center gap-2"
          :class="isDark ? 'text-white' : 'text-slate-800'">
        <el-icon><Brush /></el-icon>
        外观
      </h3>
      
      <div class="space-y-6">
        <div class="flex items-center justify-between">
          <div>
            <div class="font-medium" :class="isDark ? 'text-white' : 'text-slate-800'">主题</div>
            <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
              选择浅色或深色主题
            </div>
          </div>
          <el-radio-group v-model="theme" size="large">
            <el-radio-button label="light">
              <el-icon class="mr-1"><Sunny /></el-icon>
              浅色
            </el-radio-button>
            <el-radio-button label="dark">
              <el-icon class="mr-1"><Moon /></el-icon>
              深色
            </el-radio-button>
            <el-radio-button label="auto">
              <el-icon class="mr-1"><Monitor /></el-icon>
              自动
            </el-radio-button>
          </el-radio-group>
        </div>
        
        <el-divider :class="isDark ? 'border-dark-border' : 'border-light-border'" />
        
        <div class="flex items-center justify-between">
          <div>
            <div class="font-medium" :class="isDark ? 'text-white' : 'text-slate-800'">侧边栏</div>
            <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
              默认折叠侧边栏
            </div>
          </div>
          <el-switch v-model="sidebarCollapsed" />
        </div>
      </div>
    </div>
    
    <!-- 数据刷新设置 -->
    <div class="chart-container p-6"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-6 flex items-center gap-2"
          :class="isDark ? 'text-white' : 'text-slate-800'">
        <el-icon><Refresh /></el-icon>
        数据刷新
      </h3>
      
      <div class="space-y-6">
        <div class="flex items-center justify-between">
          <div>
            <div class="font-medium" :class="isDark ? 'text-white' : 'text-slate-800'">自动刷新</div>
            <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
              定时自动获取最新数据
            </div>
          </div>
          <el-switch v-model="autoRefresh" />
        </div>
        
        <div v-if="autoRefresh" class="flex items-center justify-between">
          <div>
            <div class="font-medium" :class="isDark ? 'text-white' : 'text-slate-800'">刷新间隔</div>
            <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
              数据更新频率
            </div>
          </div>
          <el-select v-model="refreshInterval" style="width: 120px">
            <el-option label="30 秒" :value="30" />
            <el-option label="1 分钟" :value="60" />
            <el-option label="5 分钟" :value="300" />
            <el-option label="10 分钟" :value="600" />
          </el-select>
        </div>
      </div>
    </div>
    
    <!-- 关于 -->
    <div class="chart-container p-6"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-6 flex items-center gap-2"
          :class="isDark ? 'text-white' : 'text-slate-800'">
        <el-icon><InfoFilled /></el-icon>
        关于
      </h3>
      
      <div class="space-y-4">
        <div class="flex justify-between items-center">
          <span :class="isDark ? 'text-gray-400' : 'text-slate-500'">版本</span>
          <span :class="isDark ? 'text-white' : 'text-slate-800'">v1.0.0</span>
        </div>
        <div class="flex justify-between items-center">
          <span :class="isDark ? 'text-gray-400' : 'text-slate-500'">数据更新时间</span>
          <span :class="isDark ? 'text-white' : 'text-slate-800'">
            {{ lastUpdated ? lastUpdated.toLocaleString('zh-CN') : '未加载' }}
          </span>
        </div>
        <div class="flex justify-between items-center">
          <span :class="isDark ? 'text-gray-400' : 'text-slate-500'">API 端点</span>
          <code class="px-2 py-1 rounded text-sm"
                :class="isDark ? 'bg-dark-inset text-accent-blue' : 'bg-light-inset text-accent-blue'">
            /api/signals
          </code>
        </div>
      </div>
      
      <el-divider :class="isDark ? 'border-dark-border' : 'border-light-border'" />
      
      <div class="text-sm" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
        <p class="mb-2">P4 Crypto 先导信号监控面板</p>
        <p>数据来源：GitHub API + DeFiLlama + CoinGecko + Electric Capital</p>
        <p class="mt-2 text-xs opacity-60">本面板不构成投资建议，仅作为策略辅助信号参考</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import { Brush, Sunny, Moon, Monitor, Refresh, InfoFilled } from '@element-plus/icons-vue'

const appStore = useAppStore()
const { theme: storeTheme, sidebarCollapsed, autoRefresh, refreshInterval } = storeToRefs(appStore)
const { isDark, setTheme } = appStore

const signalsStore = useSignalsStore()
const { lastUpdated } = storeToRefs(signalsStore)

const theme = computed({
  get: () => storeTheme.value,
  set: (val) => setTheme(val),
})
</script>
