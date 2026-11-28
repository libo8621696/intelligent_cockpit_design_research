import { ref } from 'vue'
import type { ConsistencyResult } from './scoringConsistency'

// 一致性分析结果跨页面传递：模块级响应式 ref + sessionStorage 备份，
// 使结果页刷新后仍能读取到最近一次计算结果。
const KEY = 'cockpit_consistency_result'

function load(): ConsistencyResult | null {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (!raw) return null
    return JSON.parse(raw) as ConsistencyResult
  } catch {
    return null
  }
}

export const consistencyResult = ref<ConsistencyResult | null>(load())

export function setConsistencyResult(r: ConsistencyResult): void {
  consistencyResult.value = r
  try {
    sessionStorage.setItem(KEY, JSON.stringify(r))
  } catch {
    /* sessionStorage 不可用时忽略 */
  }
}
