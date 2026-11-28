<template>
  <div class="module6">
    <div class="mod-header" style="background: linear-gradient(135deg, #3d3300 0%, #1a1400 100%); border-color: #c9a227;">
      <div class="mod-header-left">
        <button class="btn" @click="exitViaPanel" style="background:rgba(247,201,72,0.12); color:#f7c948; border-color:rgba(247,201,72,0.3)">
          ← 返回主控台
        </button>
        <div>
          <div style="font-size:11px; color:#d4b45a">MODULE 06 VOICE-VISUAL CHANNEL ALLOCATION CONSISTENCY ANALYSIS</div>
          <div style="font-size:14px; color:#e2e8f0">语音视觉通道分配一致性分析工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#06d6a0">
          <span style="width:8px;height:8px;border-radius:50%;background:#06d6a0;box-shadow:0 0 6px #06d6a0"></span>
          引擎就绪
        </div>
      </div>
    </div>

    <div class="panel-wrap">
      <SceneScoringPanel ref="panelRef" :project-id="projectId" :show-exit-button="false" @exit="goBack" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SceneScoringPanel from '@/components/SceneScoringPanel.vue'

const route = useRoute()
const router = useRouter()
const projectId = route.params.projectId as string

const panelRef = ref<{ requestExit: () => void } | null>(null)

function goBack() {
  router.push('/project/' + projectId)
}

// 复用面板内部的「未保存改动 → 批量保存」校验流程后再返回主控台
function exitViaPanel() {
  panelRef.value?.requestExit()
}
</script>

<style scoped>
.module6 {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.mod-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-radius: 12px;
  border: 1px solid rgba(0, 180, 216, 0.25);
  flex-shrink: 0;
}
.mod-header-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.mod-header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(0, 40, 70, 0.5);
  color: #7aadcc;
  font-size: 12px;
  cursor: pointer;
  transition: opacity 0.2s;
  white-space: nowrap;
}
.btn:hover {
  opacity: 0.85;
}
.panel-wrap {
  flex: 1;
  min-height: 0;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid #1a3a5c;
}
</style>
