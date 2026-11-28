<template>
  <div class="module6-result">
    <div class="mod-header">
      <div class="mod-header-left">
        <button class="btn" @click="back">← 返回工具</button>
        <div>
          <div class="mod-header-sub">MODULE 06 VOICE-VISUAL CHANNEL ALLOCATION CONSISTENCY ANALYSIS RESULT</div>
          <div class="mod-header-title">语音视觉通道分配一致性分析结果</div>
        </div>
      </div>
    </div>

    <div v-if="!result" class="result-empty">
      暂无一致性分析结果。请先在工具中完成通道分配评分，再上传其他工具分析结果并点击「一致性分析」。
    </div>

    <template v-else>
      <!-- 醒目指标卡 -->
      <div class="metrics">
        <div class="metric">
          <div class="metric-label">有效断言总数</div>
          <div class="metric-value">{{ result.N }}</div>
          <div class="metric-sub">N（两工具按序号对齐且评分有效）</div>
        </div>
        <div class="metric">
          <div class="metric-label">表面一致率</div>
          <div class="metric-value">{{ fmtPct(result.p0) }}</div>
          <div class="metric-sub">p₀ = 对角线一致 {{ result.diagonal }} / {{ result.N }}</div>
        </div>
        <div class="metric">
          <div class="metric-label">偶然一致率</div>
          <div class="metric-value">{{ fmtPct(result.pe) }}</div>
          <div class="metric-sub">pₑ（完全独立假设下的碰巧一致概率）</div>
        </div>
        <div class="metric metric-kappa">
          <div class="metric-label">Cohen's Kappa</div>
          <div class="metric-value">κ = {{ result.kappa.toFixed(6) }}</div>
          <div class="metric-sub">κ = (p₀ − pₑ) / (1 − pₑ)</div>
        </div>
        <div class="metric metric-level">
          <div class="metric-label">一致性判断</div>
          <div class="metric-value level">{{ result.level }}</div>
          <div class="metric-sub">Landis &amp; Koch (1977) 五级判读</div>
        </div>
      </div>

      <!-- 混淆矩阵列联表 -->
      <div class="matrix-card">
        <h3 class="matrix-title">混淆矩阵列联表（行 = 本工具，列 = 其他工具）</h3>
        <div class="matrix-wrap">
          <table class="matrix">
            <thead>
              <tr>
                <th class="corner"></th>
                <th v-for="c in result.categories" :key="c">{{ c }}</th>
                <th class="margin-head">行边际</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in result.matrix" :key="result.categories[i]">
                <th class="row-head">{{ result.categories[i] }}</th>
                <td v-for="(v, j) in row" :key="j" :class="{ 'diag': i === j && v > 0 }">{{ v }}</td>
                <td class="margin">{{ result.rowMargins[i] }}</td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th class="row-head">列边际</th>
                <td v-for="(v, j) in result.colMargins" :key="j">{{ v }}</td>
                <td class="margin total">{{ result.N }}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { consistencyResult } from '@/utils/consistencyStore'

const route = useRoute()
const router = useRouter()
const projectId = route.params.projectId as string

const result = computed(() => consistencyResult.value)

function back() {
  router.push('/project/' + projectId + '/module6')
}

function fmtPct(x: number): string {
  return (x * 100).toFixed(4) + '%'
}
</script>

<style scoped>
.module6-result {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
  color: #e2e8f0;
  background: linear-gradient(135deg, #050d1a 0%, #0a1628 55%, #060f1f 100%);
  overflow: auto;
}
.mod-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-radius: 12px;
  border: 1px solid #c9a227;
  background: linear-gradient(135deg, #3d3300 0%, #1a1400 100%);
  flex-shrink: 0;
}
.mod-header-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.mod-header-sub {
  font-size: 11px;
  color: #d4b45a;
}
.mod-header-title {
  font-size: 15px;
  color: #e2e8f0;
  margin-top: 2px;
}
.btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 13px;
  border-radius: 7px;
  border: 1px solid rgba(247, 201, 72, 0.3);
  background: rgba(247, 201, 72, 0.12);
  color: #f7c948;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
  transition: opacity 0.2s;
}
.btn:hover {
  opacity: 0.85;
}

.result-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #3d6b8e;
  font-size: 14px;
  border: 1px dashed rgba(0, 180, 216, 0.3);
  border-radius: 12px;
  padding: 40px 20px;
  text-align: center;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 14px;
  flex-shrink: 0;
}
.metric {
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid #1a3a5c;
  background: rgba(10, 22, 40, 0.6);
}
.metric-label {
  font-size: 12px;
  color: #64a8d1;
}
.metric-value {
  font-size: 26px;
  font-weight: 700;
  color: #e2e8f0;
  margin: 6px 0 4px;
  font-family: 'Segoe UI', monospace;
  line-height: 1.2;
}
.metric-sub {
  font-size: 11px;
  color: #4a7a9b;
  line-height: 1.5;
}
.metric-kappa {
  border-color: rgba(0, 180, 216, 0.5);
  background: rgba(0, 180, 216, 0.08);
}
.metric-kappa .metric-value {
  color: #00b4d8;
}
.metric-level {
  border-color: rgba(6, 214, 160, 0.45);
  background: rgba(6, 214, 160, 0.08);
}
.metric-level .metric-value.level {
  font-size: 18px;
  color: #06d6a0;
}

.matrix-card {
  border: 1px solid #1a3a5c;
  border-radius: 12px;
  background: rgba(10, 22, 40, 0.5);
  padding: 16px;
  min-height: 0;
}
.matrix-title {
  font-size: 14px;
  color: #00b4d8;
  margin: 0 0 12px;
}
.matrix-wrap {
  overflow: auto;
}
.matrix {
  border-collapse: collapse;
  font-size: 12px;
  min-width: 720px;
}
.matrix th,
.matrix td {
  border: 1px solid #1a3a5c;
  padding: 6px 8px;
  text-align: center;
  white-space: nowrap;
}
.matrix thead th {
  background: #0c1f3a;
  color: #64a8d1;
  font-weight: 600;
}
.matrix .corner {
  min-width: 44px;
}
.matrix .row-head,
.matrix tfoot th {
  background: #0c1f3a;
  color: #64a8d1;
  text-align: left;
  font-weight: 600;
}
.matrix tbody td {
  color: #b9c9d8;
}
.matrix td.diag {
  background: rgba(6, 214, 160, 0.18);
  color: #06d6a0;
  font-weight: 700;
}
.matrix .margin {
  background: rgba(0, 180, 216, 0.08);
  color: #00b4d8;
  font-weight: 600;
}
.matrix .margin-head {
  background: rgba(0, 180, 216, 0.12);
  color: #00b4d8;
}
.matrix .total {
  color: #f7c948;
}
</style>
