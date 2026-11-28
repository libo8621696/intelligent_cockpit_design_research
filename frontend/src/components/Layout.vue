<template>
  <div class="layout">
    <header class="header">
      <div class="header-left">
        <button class="back-btn" @click="$router.push('/')" title="返回项目列表">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M19 12H5M12 19l-7-7 7-7"/>
          </svg>
        </button>
        <div class="logo">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2">
            <path d="M2 12h20M2 12l5-5m-5 5l5 5"/>
          </svg>
        </div>
        <div>
          <div class="sub-title">CIVIL AVIATION INTELLIGENT COCKPIT</div>
          <div class="main-title">民用飞机智能驾驶舱交互设计工具平台</div>
        </div>
        <div v-if="project" class="project-badge">
          <span class="project-sep">|</span>
          <span class="project-name">{{ project.name }}</span>
        </div>
      </div>
      <div class="breadcrumb">
        <span class="crumb-home" @click="$router.push('/')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>
          项目列表
        </span>
        <span class="crumb-sep">/</span>
        <span class="crumb-current">{{ project ? '主控台' : '' }}</span>
        <span v-if="moduleName" class="crumb-sep">/</span>
        <span v-if="moduleName" class="crumb-current-module">{{ moduleName }}</span>
      </div>
      <div class="header-right">
        <div class="status">
          <span class="dot" style="background:#06d6a0"></span>
          <span>系统运行正常</span>
        </div>
        <span class="sep">|</span>
        <span>V2.5.0 · {{ today }}</span>
        <span class="sep">|</span>
        <span>操作员：{{ project?.operator || '未指定' }}</span>
      </div>
    </header>
    <div class="deco-line"></div>
    <main class="main" :class="{ 'main-with-player': !!noisePlayer.url }">
      <router-view />
    </main>
    <footer class="footer">
      <span>© 2026 民用飞机智能驾驶舱交互设计工具平台 · 保密等级：内部使用</span>
      <span>数据更新时间：{{ nowTime }}</span>
    </footer>
    <!-- 全局噪声音频播放条：跨「噪声库」与「频谱分析」页面保持播放 -->
    <NoisePlayerBar />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { projectStore, type Project } from '@/stores/project'
import { noisePlayer } from '@/stores/noisePlayer'
import NoisePlayerBar from '@/components/NoisePlayerBar.vue'

const route = useRoute()
const nowTime = ref('')

const moduleMap: Record<string, string> = {
  '/module1': '多模态交互逻辑建模与验证',
  '/module2': '多模态交互冲突检测与消解',
  '/module3': '整体交互约束建模与验证',
  '/module4': '驾驶舱语音交互约束分析',
  '/module5': '驾驶舱机组感知交互约束分析',
  '/module6': '语音视觉通道分配一致性分析工具',
  '/module6/result': '语音视觉通道分配一致性分析结果',
  '/moduleNoise': '驾驶舱噪声库',
  '/moduleNoise/spectrum': '噪声音频片段频谱分析',
  '/moduleNoise/text': '基于需求文本的噪声生成',
}

const project = computed<Project | undefined>(() => {
  const id = route.params.projectId as string
  return projectStore.getProject(id)
})

const moduleName = computed(() => {
  for (const [key, val] of Object.entries(moduleMap)) {
    if (route.path.endsWith(key)) return val
  }
  return ''
})

const today = new Date().toLocaleDateString('zh-CN')

function updateTime() {
  nowTime.value = new Date().toLocaleTimeString('zh-CN')
}
onMounted(async () => {
  updateTime()
  setInterval(updateTime, 1000)
  // 确保项目列表已加载（处理直接访问 /project/:id 的场景）
  if (!projectStore.loaded && !projectStore.loading) {
    await projectStore.fetchProjects()
  }
})
</script>

<style scoped>
.layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(135deg, #050d1a 0%, #0a1628 50%, #060f1f 100%);
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 24px;
  border-bottom: 1px solid #1a3a5c;
  background: linear-gradient(90deg, #050d1a 0%, #0c1f3a 50%, #050d1a 100%);
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.back-btn {
  width: 32px; height: 32px;
  border-radius: 8px;
  display: flex; align-items: center; justify-content: center;
  cursor: pointer;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.08);
  color: #4a7a9b;
  transition: all 0.2s;
}
.back-btn:hover { color: #00b4d8; border-color: rgba(0,180,216,0.3); }
.logo {
  width: 36px; height: 36px;
  border-radius: 8px;
  background: linear-gradient(135deg, #0077b6, #00b4d8);
  display: flex; align-items: center; justify-content: center;
}
.sub-title {
  font-size: 11px;
  color: #64a8d1;
  letter-spacing: 0.12em;
}
.main-title {
  font-size: 14px;
  font-weight: 600;
  color: #e2e8f0;
}
.project-badge {
  display: flex; align-items: center; gap: 8px;
}
.project-sep { color: #1e3a5f; }
.project-name {
  font-size: 12px; font-weight: 500;
  color: #00b4d8;
  padding: 2px 10px;
  border-radius: 4px;
  background: rgba(0,180,216,0.08);
  border: 1px solid rgba(0,180,216,0.15);
  max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.breadcrumb {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #64a8d1;
}
.crumb-home {
  display: flex; align-items: center; gap: 4px;
  cursor: pointer;
}
.crumb-home:hover { color: #00b4d8; }
.crumb-current { color: #00b4d8; }
.crumb-current-module { color: #f77f00; }
.header-right {
  display: flex; align-items: center; gap: 12px;
  font-size: 12px; color: #64a8d1;
}
.status {
  display: flex; align-items: center; gap: 6px;
}
.dot {
  width: 8px; height: 8px; border-radius: 50%;
  box-shadow: 0 0 6px currentColor;
}
.sep { color: #1e3a5f; }
.deco-line {
  height: 2px;
  background: linear-gradient(90deg, transparent, #00b4d8, #7209b7, #00b4d8, transparent);
}
.main {
  flex: 1;
  overflow: auto;
  padding: 20px 24px;
}
/* 底部固定播放条出现时留出空间，避免遮住表格末行/页脚 */
.main-with-player { padding-bottom: 92px; }
.footer {
  display: flex; justify-content: space-between;
  padding: 8px 24px;
  border-top: 1px solid #1a3a5c;
  font-size: 11px; color: #3d6b8e;
}
</style>
