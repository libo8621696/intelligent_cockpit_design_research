<template>
  <div class="home">
    <!-- Hero Banner -->
    <div class="hero">
      <div class="hero-bg"></div>
      <div class="hero-content">
        <div class="hero-tag">INTELLIGENT COCKPIT INTERACTION DESIGN PLATFORM · 智能驾驶舱交互设计平台</div>
        <h1>{{ project?.name || '民用飞机智能驾驶舱交互设计工具平台' }}</h1>
        <p v-if="project?.objective" class="hero-project-goal">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
          项目目标：{{ project.objective }}
        </p>
        <p class="hero-desc">
          集成多模态交互建模、冲突检测、约束验证、语音分析和感知评估于一体的综合性航空人机交互设计与验证平台，
          支持飞行任务全生命周期的交互设计研究与安全性评估。
        </p>
      </div>
      <div class="metrics">
        <div v-for="m in metrics" :key="m.label" class="metric-item">
          <div class="metric-icon" :style="{ color: m.color }">
            <svg v-if="m.icon==='Activity'" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            <svg v-else-if="m.icon==='CheckCircle'" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
            <svg v-else-if="m.icon==='Clock'" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
            <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>
          </div>
          <div class="metric-value" :style="{ color: m.color }">{{ m.value }}</div>
          <div class="metric-label">{{ m.label }}</div>
        </div>
      </div>
    </div>

    <!-- Modules Grid -->
    <div class="modules-row">
      <div v-for="mod in modules.slice(0,3)" :key="mod.id" class="module-card" @click="$router.push(mod.path)"
        :style="{ borderColor: mod.borderColor, boxShadow: `0 4px 24px ${mod.glowColor}` }">
        <div class="card-bg" :style="{ background: mod.accentColor }"></div>
        <div class="card-header">
          <div class="card-icon" :style="{ background: mod.accentColor+'22', borderColor: mod.accentColor+'44', color: mod.accentColor }">
            <component :is="mod.icon" />
          </div>
          <div class="card-status" :style="{ color: mod.statusColor }">
            <span class="status-dot" :style="{ background: mod.statusColor, boxShadow: `0 0 6px ${mod.statusColor}` }"></span>
            {{ mod.status }}
          </div>
        </div>
        <h3>{{ mod.title }}</h3>
        <p class="subtitle" :style="{ color: mod.accentColor }">{{ mod.subtitle }}</p>
        <p class="desc">{{ mod.description }}</p>
        <div class="tags">
          <span v-for="tag in mod.tags" :key="tag" class="tag" :style="{ background: mod.accentColor+'18', borderColor: mod.accentColor+'33', color: mod.accentColor }">{{ tag }}</span>
        </div>
        <div class="card-footer">
          <div v-for="s in mod.stats" :key="s.label">
            <div class="stat-value" :style="{ color: mod.accentColor }">{{ s.value }}</div>
            <div class="stat-label">{{ s.label }}</div>
          </div>
          <div class="enter" :style="{ color: mod.accentColor }">
            进入模块 <span>→</span>
          </div>
        </div>
      </div>
    </div>
    <div class="modules-row modules-row-2">
      <div v-for="mod in modules.slice(3,6)" :key="mod.id" class="module-card" @click="$router.push(mod.path)"
        :style="{ borderColor: mod.borderColor, boxShadow: `0 4px 24px ${mod.glowColor}` }">
        <div class="card-bg" :style="{ background: mod.accentColor }"></div>
        <div class="card-header">
          <div class="card-icon" :style="{ background: mod.accentColor+'22', borderColor: mod.accentColor+'44', color: mod.accentColor }">
            <component :is="mod.icon" />
          </div>
          <div class="card-status" :style="{ color: mod.statusColor }">
            <span class="status-dot" :style="{ background: mod.statusColor, boxShadow: `0 0 6px ${mod.statusColor}` }"></span>
            {{ mod.status }}
          </div>
        </div>
        <h3>{{ mod.title }}</h3>
        <p class="subtitle" :style="{ color: mod.accentColor }">{{ mod.subtitle }}</p>
        <p class="desc">{{ mod.description }}</p>
        <div class="tags">
          <span v-for="tag in mod.tags" :key="tag" class="tag" :style="{ background: mod.accentColor+'18', borderColor: mod.accentColor+'33', color: mod.accentColor }">{{ tag }}</span>
        </div>
        <div class="card-footer">
          <div v-for="s in mod.stats" :key="s.label">
            <div class="stat-value" :style="{ color: mod.accentColor }">{{ s.value }}</div>
            <div class="stat-label">{{ s.label }}</div>
          </div>
          <div class="enter" :style="{ color: mod.accentColor }">
            进入模块 <span>→</span>
          </div>
        </div>
      </div>
    </div>
    <div v-if="modules.length > 3" class="modules-row modules-row-3">
      <div v-for="mod in modules.slice(6)" :key="mod.id" class="module-card" @click="$router.push(mod.path)"
        :style="{ borderColor: mod.borderColor, boxShadow: `0 4px 24px ${mod.glowColor}` }">
        <div class="card-bg" :style="{ background: mod.accentColor }"></div>
        <div class="card-header">
          <div class="card-icon" :style="{ background: mod.accentColor+'22', borderColor: mod.accentColor+'44', color: mod.accentColor }">
            <component :is="mod.icon" />
          </div>
          <div class="card-status" :style="{ color: mod.statusColor }">
            <span class="status-dot" :style="{ background: mod.statusColor, boxShadow: `0 0 6px ${mod.statusColor}` }"></span>
            {{ mod.status }}
          </div>
        </div>
        <h3>{{ mod.title }}</h3>
        <p class="subtitle" :style="{ color: mod.accentColor }">{{ mod.subtitle }}</p>
        <p class="desc">{{ mod.description }}</p>
        <div class="tags">
          <span v-for="tag in mod.tags" :key="tag" class="tag" :style="{ background: mod.accentColor+'18', borderColor: mod.accentColor+'33', color: mod.accentColor }">{{ tag }}</span>
        </div>
        <div class="card-footer">
          <div v-for="s in mod.stats" :key="s.label">
            <div class="stat-value" :style="{ color: mod.accentColor }">{{ s.value }}</div>
            <div class="stat-label">{{ s.label }}</div>
          </div>
          <div class="enter" :style="{ color: mod.accentColor }">
            进入模块 <span>→</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, h } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/api/modules'
import { projectStore } from '@/stores/project'

const route = useRoute()
const metrics = ref<any[]>([])

const projectId = computed(() => route.params.projectId as string)
const project = computed(() => projectStore.getProject(projectId.value))
const basePath = computed(() => `/project/${projectId.value}`)

const IconGitBranch = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('line',{x1:6,y1:3,x2:6,y2:15}),h('circle',{cx:18,cy:6,r:3}),h('circle',{cx:6,cy:18,r:3}),h('path',{d:'M18 9a9 9 0 0 1-9 9'})])
const IconAlertTriangle = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('path',{d:'M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z'}),h('line',{x1:12,y1:9,x2:12,y2:13}),h('line',{x1:12,y1:17,x2:12.01,y2:17})])
const IconShield = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('path',{d:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'})])
const IconMic = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('path',{d:'M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z'}),h('path',{d:'M19 10v2a7 7 0 0 1-14 0v-2'}),h('line',{x1:12,y1:19,x2:12,y2:23}),h('line',{x1:8,y1:23,x2:16,y2:23})])
const IconEye = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('path',{d:'M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z'}),h('circle',{cx:12,cy:12,r:3})])
const IconChannels = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('rect',{x:3,y:3,width:7,height:18,rx:2}),h('rect',{x:14,y:3,width:7,height:18,rx:2}),h('line',{x1:3,y1:10,x2:10,y2:10}),h('line',{x1:14,y1:10,x2:21,y2:10})])
const IconVolume = () => h('svg',{width:22,height:22,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',strokeWidth:2},[h('polygon',{points:'11 5 6 9 2 9 2 15 6 15 11 19 11 5'}),h('path',{d:'M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07'})])

const modules = computed(() => [
  { id: 1, path: `${basePath.value}/module1`, icon: IconGitBranch, title: '多模态交互逻辑建模与验证', subtitle: 'Multimodal Interaction Logic Modeling & Verification',
    description: buildModuleDesc('基于飞行运行场景列表的交互指令，建立语音、触控、感知三个模态的交互逻辑映射关系，形成适应不同飞行场景的多模态交互逻辑模型。参考人机功能分配要求，明确各飞行阶段机组与智能系统的职责分配。'),
    accentColor: '#00b4d8', glowColor: 'rgba(0,180,216,0.25)', borderColor: '#0077b6',
    tags: ['交互指令映射','多模态逻辑建模','人机功能分配','模态协作'], status: '就绪', statusColor: '#06d6a0',
    stats: [{label:'已加载场景',value:'17'},{label:'指令映射',value:'12'}] },
  { id: 2, path: `${basePath.value}/module2`, icon: IconAlertTriangle, title: '多模态交互冲突检测与消解', subtitle: 'Conflict Detection & Resolution',
    description: buildModuleDesc('对多模态交互设计进行静态扫描，并在仿真或实机环境中对运行时的交互流进行动态监控和消解，提供可视化分析报告。'),
    accentColor: '#f77f00', glowColor: 'rgba(247,127,0,0.25)', borderColor: '#cc6600',
    tags: ['静态扫描','动态监控','冲突消解','可视化报告'], status: '监控中', statusColor: '#f77f00',
    stats: [{label:'检测规则',value:'86'},{label:'活动冲突',value:'3'}] },
  { id: 3, path: `${basePath.value}/module3`, icon: IconShield, title: '整体交互约束建模与验证', subtitle: 'Overall Interaction Constraint Modeling & Verification',
    description: buildModuleDesc('加载约束模型、驱动数字人执行任务、实时监控交互过程、自动检测约束违规，并生成综合验证报告。'),
    accentColor: '#7209b7', glowColor: 'rgba(114,9,183,0.3)', borderColor: '#560bad',
    tags: ['约束建模','数字人驱动','实时监控','违规检测'], status: '验证中', statusColor: '#b48aea',
    stats: [{label:'约束规则',value:'124'},{label:'完成率',value:'89%'}] },
  { id: 4, path: `${basePath.value}/module4`, icon: IconMic, title: '驾驶舱语音交互约束分析', subtitle: 'Cockpit Voice Interaction Constraint Analysis',
    description: buildModuleDesc('加载噪声数据库，驱动语音识别模型，执行语音识别性能评估，并自动生成包含噪声特性、模型参数、WER性能曲线等在内的综合分析报告。'),
    accentColor: '#06d6a0', glowColor: 'rgba(6,214,160,0.25)', borderColor: '#04a87d',
    tags: ['噪声数据库','语音识别','WER分析','性能评估'], status: '分析中', statusColor: '#06d6a0',
    stats: [{label:'噪声样本',value:'2,840'},{label:'平均WER',value:'4.7%'}] },
  { id: 5, path: `${basePath.value}/module5`, icon: IconEye, title: '驾驶舱机组感知交互约束分析', subtitle: 'Crew Perception Interaction Constraint Analysis',
    description: buildModuleDesc('自动化地加载候选模型、运行标准化的测试数据集、记录精度、延迟、功耗等多维指标，并生成直观的对比报告和可视化图表，辅助决策。'),
    accentColor: '#e63946', glowColor: 'rgba(230,57,70,0.25)', borderColor: '#c1121f',
    tags: ['候选模型','多维指标','对比分析','决策辅助'], status: '运行中', statusColor: '#e63946',
    stats: [{label:'候选模型',value:'8'},{label:'测试样本',value:'5,120'}] },
  { id: 6, path: `${basePath.value}/module6`, icon: IconChannels, title: '语音视觉通道分配一致性分析工具', subtitle: 'Voice-Visual Channel Allocation Consistency Analysis',
    description: buildModuleDesc('导入飞行任务场景表，依据语音/视觉通道 0/1/2 评分准则，逐行完成语音与视觉通道适用性评分与一致性分析，输出可追溯、可引证（C919-FCOM）的场景评分结果。'),
    accentColor: '#f7c948', glowColor: 'rgba(247,201,72,0.25)', borderColor: '#c9a227',
    tags: ['通道分配准则','语音评分','视觉评分','证据追溯'], status: '就绪', statusColor: '#06d6a0',
    stats: [{label:'场景行数',value:'3,897'},{label:'评分字段',value:'6'}] },
  { id: 7, path: `${basePath.value}/moduleNoise`, icon: IconVolume, title: '驾驶舱噪声库', subtitle: 'Cockpit Noise Library',
    description: buildModuleDesc('按飞行阶段/状态检索 20 段驾驶舱录音，逐行查看 1/2 通道噪声音频片段与噪声声压级（LAeq/LApeak ch1/ch2）及发动机转速（N1）、姿态、空速、温度、飞行高度等 18 项关联参数（首列为全局唯一序号ID）；点击音频片段链接可在界面下方播放 5 s 噪声，并跳转到该片段的频谱分析页（A 计权时间历程 / LAmax 1/3 倍频程谱 / LAmax 窄带谱），支撑噪声环境特性与语音交互约束分析。'),
    accentColor: '#58a6ff', glowColor: 'rgba(88,166,255,0.25)', borderColor: '#3a6ea5',
    tags: ['噪声数据库','飞行阶段检索','序号ID关联','频谱分析'], status: '就绪', statusColor: '#06d6a0',
    stats: [{label:'录音文件',value:'20'},{label:'关联数据行',value:'2,376'}] },
  { id: 8, path: `${basePath.value}/moduleNoise/text`, icon: IconVolume, title: '基于需求文本的噪声生成', subtitle: 'Text-Conditioned Cockpit Noise Generation',
    description: buildModuleDesc('输入一段任务场景需求文字（如「现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节」），由 ONNX 文本条件模型在图内解析高度/俯仰角/空速等数值并推断飞行阶段，一次生成 5 s / 65536 Hz / 24 bit 双通道驾驶舱噪声音频、声谱图与 A 计权 1/3 倍频程谱，同时返回三路分量 LAeq 与融合后的 12 维飞行参数，用于语音交互约束分析与人机工效评估。'),
    accentColor: '#5ee0c8', glowColor: 'rgba(94,224,200,0.25)', borderColor: '#2e8f7d',
    tags: ['需求文字输入','图内数值解析','音频+频谱生成','参数可审计'], status: '就绪', statusColor: '#06d6a0',
    stats: [{label:'输出时长',value:'5 s'},{label:'飞行参数',value:'12'}] },
])

function buildModuleDesc(base: string): string {
  if (project.value?.aircraftModel) {
    return `针对${project.value.aircraftModel}机型，${base}`
  }
  return base
}

onMounted(async () => {
  const res: any = await api.dashboard()
  if (res && res.code === 200) metrics.value = res.data
})
</script>

<style scoped>
.home { display: flex; flex-direction: column; gap: 20px; }
.hero {
  position: relative;
  border-radius: 16px;
  padding: 24px;
  display: flex; align-items: center; justify-content: space-between;
  background: linear-gradient(135deg, #0c1f3a 0%, #0d2b4a 50%, #071628 100%);
  border: 1px solid #1a3a5c;
  overflow: hidden;
}
.hero-bg {
  position: absolute; inset: 0; opacity: 0.1;
  background-image: radial-gradient(circle at 20% 50%, #00b4d8 0%, transparent 50%), radial-gradient(circle at 80% 50%, #7209b7 0%, transparent 50%);
}
.hero-content { position: relative; z-index: 1; max-width: 60%; }
.hero-tag { font-size: 11px; color: #00b4d8; letter-spacing: 0.1em; margin-bottom: 8px; }
.hero h1 { font-size: 22px; margin: 0 0 8px; color: #e2e8f0; }
.hero-project-goal {
  display: flex; align-items: flex-start; gap: 6px;
  margin: 0 0 10px;
  font-size: 13px; color: #f77f00; line-height: 1.5;
  padding: 8px 12px;
  background: rgba(247,127,0,0.08);
  border: 1px solid rgba(247,127,0,0.15);
  border-radius: 8px;
}
.hero-project-goal svg { flex-shrink: 0; margin-top: 1px; }
.hero-desc { font-size: 13px; color: #7aadcc; line-height: 1.6; margin: 0; }
.metrics { position: relative; z-index: 1; display: flex; gap: 12px; }
.metric-item {
  display: flex; flex-direction: column; align-items: center; gap: 4px;
  padding: 12px 16px; border-radius: 12px;
  background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08);
  min-width: 80px;
}
.metric-value { font-size: 20px; font-weight: 700; }
.metric-label { font-size: 11px; color: #4a7a9b; text-align: center; }
.modules-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }
.modules-row-2 { grid-template-columns: repeat(3, 1fr); }
.modules-row-3 { grid-template-columns: repeat(3, 1fr); }
.module-card {
  position: relative; border-radius: 16px; padding: 20px;
  background: linear-gradient(145deg, rgba(0,50,80,0.4) 0%, rgba(0,20,40,0.5) 100%);
  border: 1px solid; cursor: pointer; transition: all 0.3s;
  display: flex; flex-direction: column; gap: 10px; overflow: hidden;
}
.module-card:hover { transform: translateY(-4px); }
.card-bg {
  position: absolute; top: 0; right: 0; width: 120px; height: 120px;
  border-radius: 50%; opacity: 0.08; filter: blur(40px); transform: translate(30%, -30%);
}
.card-header { display: flex; justify-content: space-between; align-items: flex-start; position: relative; z-index: 1; }
.card-icon {
  width: 44px; height: 44px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  border: 1px solid;
}
.card-status { display: flex; align-items: center; gap: 6px; font-size: 12px; }
.status-dot { width: 8px; height: 8px; border-radius: 50%; }
.module-card h3 { margin: 0; font-size: 14px; color: #e2e8f0; position: relative; z-index: 1; }
.subtitle { margin: 0; font-size: 11px; opacity: 0.7; position: relative; z-index: 1; }
.desc { margin: 0; font-size: 12px; color: #7aadcc; line-height: 1.6; position: relative; z-index: 1; }
.tags { display: flex; flex-wrap: wrap; gap: 6px; position: relative; z-index: 1; }
.tag { padding: 2px 8px; border-radius: 4px; font-size: 11px; border: 1px solid; }
.card-footer {
  display: flex; justify-content: space-between; align-items: center;
  padding-top: 10px; border-top: 1px solid rgba(255,255,255,0.06);
  position: relative; z-index: 1;
}
.stat-value { font-size: 16px; font-weight: 700; }
.stat-label { font-size: 11px; color: #4a7a9b; }
.enter { font-size: 12px; display: flex; align-items: center; gap: 4px; }
</style>
