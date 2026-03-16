import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'Overview',
    component: () => import('@/views/Overview.vue'),
    meta: { title: '总览', icon: 'DataLine' },
  },
  {
    path: '/snapshot',
    name: 'Snapshot',
    component: () => import('@/views/Snapshot.vue'),
    meta: { title: '当前快照', icon: 'Camera' },
  },
  {
    path: '/trends',
    name: 'Trends',
    component: () => import('@/views/Trends.vue'),
    meta: { title: '周度趋势', icon: 'TrendCharts' },
  },
  {
    path: '/chains',
    name: 'Chains',
    component: () => import('@/views/Chains.vue'),
    meta: { title: '链分析', icon: 'Connection' },
  },
  {
    path: '/btc-cycle',
    name: 'BTCCycle',
    component: () => import('@/views/BTCCycle.vue'),
    meta: { title: 'BTC 周期', icon: 'Money' },
  },
  {
    path: '/signals',
    name: 'Signals',
    component: () => import('@/views/Signals.vue'),
    meta: { title: '信号分析', icon: 'Histogram' },
  },
  {
    path: '/quality',
    name: 'Quality',
    component: () => import('@/views/Quality.vue'),
    meta: { title: '数据质量', icon: 'CircleCheck' },
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('@/views/Settings.vue'),
    meta: { title: '设置', icon: 'Setting' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
