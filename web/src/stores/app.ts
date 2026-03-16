import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'

export type Theme = 'light' | 'dark' | 'auto'

export const useAppStore = defineStore('app', () => {
  // 主题设置
  const theme = ref<Theme>('dark')
  const isDark = computed(() => {
    if (theme.value === 'auto') {
      return window.matchMedia('(prefers-color-scheme: dark)').matches
    }
    return theme.value === 'dark'
  })

  // 侧边栏折叠
  const sidebarCollapsed = ref(false)

  // 自动刷新
  const autoRefresh = ref(false)
  const refreshInterval = ref(30) // 秒

  // 设置主题
  function setTheme(newTheme: Theme) {
    theme.value = newTheme
    updateHtmlClass()
  }

  // 切换主题
  function toggleTheme() {
    theme.value = isDark.value ? 'light' : 'dark'
    updateHtmlClass()
  }

  // 更新 HTML class
  function updateHtmlClass() {
    const html = document.documentElement
    if (isDark.value) {
      html.classList.add('dark')
    } else {
      html.classList.remove('dark')
    }
  }

  // 切换侧边栏
  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  // 监听系统主题变化
  if (typeof window !== 'undefined') {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
    mediaQuery.addEventListener('change', () => {
      if (theme.value === 'auto') {
        updateHtmlClass()
      }
    })
  }

  // 初始化
  updateHtmlClass()

  return {
    theme,
    isDark,
    sidebarCollapsed,
    autoRefresh,
    refreshInterval,
    setTheme,
    toggleTheme,
    toggleSidebar,
  }
})
