import type { SignalsResponse } from '@/types/signals'

const API_BASE = ''

export async function fetchSignals(): Promise<SignalsResponse> {
  console.log('[API] 获取真实 signals 数据...')
  
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 10000)
  
  const response = await fetch(`${API_BASE}/api/signals`, {
    method: 'GET',
    headers: { 'Accept': 'application/json' },
    signal: controller.signal,
  })
  
  clearTimeout(timeoutId)
  
  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`API 错误 ${response.status}: ${errorText}`)
  }
  
  const data = await response.json()
  console.log('[API] 真实数据获取成功，链数:', data.signals?.chain_scores?.length)
  return data
}

export async function triggerRefresh(): Promise<{ status: string; message: string }> {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 300000) // 5分钟超时
  
  const response = await fetch(`${API_BASE}/refresh`, {
    method: 'POST',
    signal: controller.signal,
  })
  
  clearTimeout(timeoutId)
  
  if (!response.ok) {
    throw new Error(`刷新失败: ${response.status}`)
  }
  
  return response.json()
}
