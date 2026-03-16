<template>
  <div class="min-h-screen transition-colors duration-300"
       :class="isDark ? 'bg-dark-bg' : 'bg-light-bg'">
    <AppLayout />
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useSignalsStore } from '@/stores/signals'
import AppLayout from '@/components/layout/AppLayout.vue'

const appStore = useAppStore()
const { isDark } = storeToRefs(appStore)

const signalsStore = useSignalsStore()

onMounted(() => {
  // 初始加载数据
  signalsStore.loadSignals()
})
</script>
