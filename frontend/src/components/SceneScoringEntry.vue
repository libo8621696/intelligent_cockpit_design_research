<template>
  <!-- 嵌入入口按钮（模块头部显示） -->
  <button class="scoring-trigger" title="语音/视觉通道场景评分工具" @click="open = true">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/>
      <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
      <line x1="12" y1="19" x2="12" y2="23"/>
      <line x1="8" y1="23" x2="16" y2="23"/>
    </svg>
    场景评分
  </button>

  <!-- 全屏覆盖层 -->
  <teleport to="body">
    <div v-if="open" class="scoring-overlay">
      <SceneScoringPanel :project-id="projectId" @exit="open = false" />
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import SceneScoringPanel from './SceneScoringPanel.vue'

defineProps<{ projectId: string }>()

const open = ref(false)
</script>

<style scoped>
.scoring-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  border-radius: 8px;
  font-size: 12px;
  cursor: pointer;
  background: rgba(0, 180, 216, 0.12);
  color: #00b4d8;
  border: 1px solid rgba(0, 180, 216, 0.35);
  transition: all 0.2s;
}
.scoring-trigger:hover {
  background: rgba(0, 180, 216, 0.22);
  color: #7ae0ff;
}

.scoring-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  background: linear-gradient(135deg, #050d1a 0%, #0a1628 55%, #060f1f 100%);
  color: #e2e8f0;
}
</style>
