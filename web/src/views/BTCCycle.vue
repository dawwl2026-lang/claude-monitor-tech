<template>
  <div class="space-y-6 animate-fade-in">
    <!-- 周期状态卡片 -->
    <div v-if="btcCycle" class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div class="p-5 rounded-xl border kpi-card"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="text-sm opacity-70 mb-1">当前阶段</div>
        <div class="text-2xl font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          {{ btcCycle.current_phase_cn }}
        </div>
        <div class="text-sm mt-2" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
          第 {{ btcCycle.cycle_number }} 轮周期
        </div>
      </div>
      
      <div class="p-5 rounded-xl border kpi-card"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="text-sm opacity-70 mb-1">减半至今收益</div>
        <div class="text-2xl font-bold"
             :class="btcReturn && btcReturn > 0 ? 'text-accent-green' : 'text-accent-red'">
          {{ btcReturn && btcReturn > 0 ? '+' : '' }}{{ btcReturn?.toFixed(1) }}%
        </div>
        <div class="text-sm mt-2" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
          当前价格: ${{ btcPrice?.toLocaleString() }}
        </div>
      </div>
      
      <div class="p-5 rounded-xl border kpi-card"
           :class="isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'">
        <div class="text-sm opacity-70 mb-1">距下次减半</div>
        <div class="text-2xl font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          {{ btcCycle.days_until_next }} 天
        </div>
        <div class="text-sm mt-2" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
          预计: {{ btcCycle.next_halving_date }}
        </div>
      </div>
    </div>
    
    <!-- 周期进度 -->
    <div class="chart-container p-6"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold mb-6" :class="isDark ? 'text-white' : 'text-slate-800'">
        BTC 减半周期进度
      </h3>
      <CycleProgress :cycle="btcCycle" />
    </div>
    
    <!-- BTC 价格历史 -->
    <div class="chart-container"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <div class="flex items-center justify-between p-4 border-b"
           :class="isDark ? 'border-dark-border' : 'border-light-border'">
        <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          ₿ BTC 价格历史（对数轴）— 减半周期标注
        </h3>
        <el-radio-group v-model="priceTimeRange" size="small">
          <el-radio-button label="1Y">1年</el-radio-button>
          <el-radio-button label="4Y">4年</el-radio-button>
          <el-radio-button label="ALL">全部</el-radio-button>
        </el-radio-group>
      </div>
      <div class="p-4">
        <BTCCycleChart :cycle="btcCycle" />
      </div>
    </div>
    
    <!-- 开发者活跃度 & TVL 双 Y 轴 -->
    <div class="chart-container"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <div class="flex items-center justify-between p-4 border-b"
           :class="isDark ? 'border-dark-border' : 'border-light-border'">
        <h3 class="text-lg font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
          👨‍💻 开发者活跃度 & 💰 DeFi TVL 历史趋势
        </h3>
      </div>
      <div class="p-4">
        <DevTVLDualAxisChart :cycle="btcCycle" :dev-ecosystem="devEcosystem" />
      </div>
    </div>
    
    <!-- 阶段时间线 -->
    <div class="chart-container overflow-hidden"
         :class="isDark ? 'bg-dark-surface' : 'bg-light-surface'">
      <h3 class="text-lg font-bold p-4 border-b" 
          :class="[isDark ? 'text-white border-dark-border' : 'text-slate-800 border-light-border']">
        周期阶段时间线
      </h3>
      <el-timeline class="p-6">
        <el-timeline-item v-for="phase in btcCycle?.phase_timeline" :key="phase.phase_en"
                          :type="phase.is_current ? 'primary' : 'info'"
                          :color="phase.is_current ? '#58a6ff' : undefined">
          <div class="flex items-center justify-between">
            <div>
              <div class="font-bold" :class="isDark ? 'text-white' : 'text-slate-800'">
                {{ phase.phase_cn }}
                <el-tag v-if="phase.is_current" size="small" type="primary" effect="dark" class="ml-2">
                  当前
                </el-tag>
              </div>
              <div class="text-sm mt-1" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
                {{ phase.start_date }} ~ {{ phase.end_date }}
              </div>
            </div>
            <div class="text-right">
              <div class="text-sm font-mono" :class="isDark ? 'text-gray-400' : 'text-slate-500'">
                {{ phase.progress_range }}
              </div>
            </div>
          </div>
        </el-timeline-item>
      </el-timeline>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import CycleProgress from '@/components/charts/CycleProgress.vue'
import BTCCycleChart from '@/components/charts/BTCCycleChart.vue'
import DevTVLDualAxisChart from '@/components/charts/DevTVLDualAxisChart.vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()
const { btcCycle, devEcosystem } = storeToRefs(signalsStore)

const priceTimeRange = ref('1Y')

const btcPrice = computed(() => btcCycle.value?.btc_latest_price)
const btcReturn = computed(() => btcCycle.value?.btc_return_from_halving_pct)
</script>
