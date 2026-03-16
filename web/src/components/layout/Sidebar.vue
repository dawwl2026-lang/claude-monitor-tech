<template>
  <aside class="flex flex-col transition-all duration-300 border-r"
         :class="[
           sidebarCollapsed ? 'w-16' : 'w-56',
           isDark ? 'bg-dark-surface border-dark-border' : 'bg-light-surface border-light-border'
         ]">
    <!-- Logo -->
    <div class="h-16 flex items-center justify-center border-b"
         :class="isDark ? 'border-dark-border' : 'border-light-border'">
      <div class="flex items-center gap-3">
        <div class="w-8 h-8 rounded-lg bg-gradient-to-br from-accent-blue to-accent-purple 
                    flex items-center justify-center text-white font-bold text-sm">
          P4
        </div>
        <span v-if="!sidebarCollapsed" 
              class="font-bold text-lg truncate"
              :class="isDark ? 'text-white' : 'text-slate-800'">
          监控面板
        </span>
      </div>
    </div>
    
    <!-- 导航菜单 -->
    <nav class="flex-1 py-4 px-2 space-y-1 overflow-y-auto custom-scrollbar">
      <router-link v-for="route in routes" :key="route.path"
                   :to="route.path"
                   class="flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all duration-200 group"
                   :class="[
                     $route.path === route.path
                       ? (isDark ? 'bg-accent-blue/20 text-accent-blue' : 'bg-accent-blue/10 text-accent-blue')
                       : (isDark ? 'text-gray-400 hover:bg-dark-inset hover:text-gray-200' 
                                  : 'text-slate-500 hover:bg-light-inset hover:text-slate-700')
                   ]">
        <el-icon :size="20" class="flex-shrink-0">
          <component :is="route.meta?.icon" />
        </el-icon>
        <span v-if="!sidebarCollapsed" class="font-medium text-sm">
          {{ route.meta?.title }}
        </span>
      </router-link>
    </nav>
    
    <!-- 底部折叠按钮 -->
    <div class="p-2 border-t" :class="isDark ? 'border-dark-border' : 'border-light-border'">
      <button @click="toggleSidebar"
              class="w-full flex items-center justify-center p-2 rounded-lg transition-colors"
              :class="isDark ? 'hover:bg-dark-inset text-gray-400' : 'hover:bg-light-inset text-slate-500'">
        <el-icon :size="18" :class="{ 'rotate-180': sidebarCollapsed }">
          <Fold />
        </el-icon>
      </button>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppStore } from '@/stores/app'
import { useRoute, useRouter } from 'vue-router'
import { Fold } from '@element-plus/icons-vue'

const appStore = useAppStore()
const { isDark, sidebarCollapsed } = storeToRefs(appStore)
const { toggleSidebar } = appStore

const router = useRouter()
const currentRoute = useRoute()

const routes = computed(() => 
  router.getRoutes().filter(r => r.meta?.title)
)
</script>
