<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #3d2000 0%, #1a0d00 100%); border-color: #cc6600;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(247,127,0,0.12); color:#f77f00; border-color:rgba(247,127,0,0.3)">← 返回主控台</button>
        <div>
          <div style="font-size:11px; color:#cc8844">MODULE 02 · CONFLICT DETECTION & RESOLUTION</div>
          <div style="font-size:14px; color:#e2e8f0">多模态交互冲突检测与消解软件工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px" :style="{color: monitoring?'#f77f00':'#4a7a9b'}">
          <span class="dot" style="width:8px;height:8px;border-radius:50%;" :style="{background: monitoring?'#f77f00':'#4a7a9b'}"></span>
          {{ monitoring ? '动态监控中' : '监控暂停' }}
        </div>
        <button class="btn" @click="startScan" :disabled="scanning" style="background:linear-gradient(135deg,#f77f00,#cc6600); color:#fff; border:none">
          {{ scanning ? `扫描中 ${scanProgress}%` : '执行静态扫描' }}
        </button>
        <button class="btn" @click="monitoring=!monitoring" style="background:rgba(247,127,0,0.12); color:#f77f00; border-color:rgba(247,127,0,0.3)">{{ monitoring ? '暂停监控' : '恢复监控' }}</button>
        <button class="btn" style="background:rgba(247,127,0,0.12); color:#f77f00; border-color:rgba(247,127,0,0.3)">导出报告</button>
        <SceneScoringEntry :project-id="String($route.params.projectId)" />
      </div>
    </div>

    <div class="tabs">
      <div v-for="(t,i) in tabs" :key="t" class="tab" :class="{active:activeTab===i}" @click="activeTab=i" :style="activeTab===i?{background:'linear-gradient(135deg,#3d2000,#2a1500)',color:'#f77f00',borderColor:'rgba(247,127,0,0.3)'}:{}" style="color:#7a5020">{{ t }}</div>
    </div>

    <div class="tab-content">
      <!-- TAB 0: 静态扫描 -->
      <div v-if="activeTab===0" style="display:flex; flex-direction:column; gap:14px">
        <div v-if="scanning" class="card" style="background:rgba(247,127,0,0.08); border-color:rgba(247,127,0,0.3)">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
            <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#f77f00">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
              正在对交互设计文档执行静态扫描...
            </div>
            <span style="font-size:12px; color:#f77f00">{{ scanProgress }}%</span>
          </div>
          <div class="progress-bar"><div style="height:100%; border-radius:3px; background:linear-gradient(90deg,#f77f00,#ffd166); transition:width 0.1s" :style="{width:scanProgress+'%'}"></div></div>
        </div>
        <div style="display:grid; grid-template-columns: repeat(4,1fr); gap:12px">
          <div v-for="m in scanStats" :key="m.label" class="card" style="display:flex; align-items:center; gap:10px">
            <div style="width:40px;height:40px;border-radius:10px;display:flex;align-items:center;justify-content:center" :style="{background: m.color+'18', border: '1px solid ' + m.color+'33'}">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" :stroke="m.color" stroke-width="2"><component :is="m.icon"/></svg>
            </div>
            <div>
              <div style="font-size:20px; font-weight:700" :style="{color:m.color}">{{ m.value }}</div>
              <div style="font-size:12px; color:#e2e8f0">{{ m.label }}</div>
              <div style="font-size:11px; color:#7a5020">{{ m.sub }}</div>
            </div>
          </div>
        </div>
        <div class="card" style="flex:1">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px">
            <div style="display:flex; align-items:center; gap:8px; color:#f77f00; font-size:12px">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 14 10 14 10 20"/><polyline points="20 10 14 10 14 4"/><line x1="14" y1="10" x2="21" y2="3"/><line x1="3" y1="21" x2="10" y2="14"/></svg>
              静态扫描问题列表
            </div>
            <div style="display:flex; gap:8px">
              <span v-for="s in ['高','中','低']" :key="s" class="badge" :style="{background:severityBg(s), color:severityColor(s)}">{{ s }}危</span>
            </div>
          </div>
          <table class="data-table">
            <thead><tr><th>问题ID</th><th>文件</th><th>行号</th><th>类型</th><th>描述</th><th>严重度</th><th>规则</th></tr></thead>
            <tbody>
              <tr v-for="issue in issues" :key="issue.id">
                <td style="color:#f77f00">{{ issue.id }}</td>
                <td style="color:#cc9955; font-family:monospace">{{ issue.fileName.length>20?issue.fileName.slice(0,20)+'…':issue.fileName }}</td>
                <td style="color:#7a5020">{{ issue.lineNo }}</td>
                <td>{{ issue.type }}</td>
                <td style="color:#cc9955; max-width:200px">{{ issue.description }}</td>
                <td><span class="badge" :style="{background:severityBg(issue.severity), color:severityColor(issue.severity)}">{{ issue.severity }}</span></td>
                <td style="font-family:monospace; color:#4a7a9b">{{ issue.ruleId }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- TAB 1: 动态监控 -->
      <div v-if="activeTab===1" style="display:grid; grid-template-columns: 2fr 1fr; gap:14px">
        <div style="display:flex; flex-direction:column; gap:14px">
          <div class="card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px">
              <div style="display:flex; align-items:center; gap:8px; color:#f77f00; font-size:12px">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
                实时交互流监控
              </div>
              <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#06d6a0">
                <span style="width:6px;height:6px;border-radius:50%;background:#06d6a0"></span>
                LIVE · 刷新间隔 2s
              </div>
            </div>
            <svg width="100%" height="180" viewBox="0 0 500 180">
              <g stroke="#3d2000" stroke-dasharray="3,3"><line x1="0" y1="150" x2="500" y2="150"/><line x1="0" y1="100" x2="500" y2="100"/><line x1="0" y1="50" x2="500" y2="50"/></g>
              <polyline v-for="s in flowSeries" :key="s.name" :points="s.points" :stroke="s.color" fill="none" stroke-width="2" opacity="0.9"/>
            </svg>
          </div>
          <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:12px">
            <div v-for="m in liveMetrics" :key="m.label" class="card" style="text-align:center">
              <div style="font-size:24px; font-weight:700" :style="{color:m.color}">{{ m.value }}</div>
              <div style="font-size:12px; color:#7a5020">{{ m.label }}</div>
            </div>
          </div>
          <div class="card" style="flex:1">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px">
              <div style="font-size:12px; color:#f77f00">消解引擎状态</div>
              <span class="badge" style="background:rgba(6,214,160,0.15); color:#06d6a0">运行中</span>
            </div>
            <div style="display:grid; grid-template-columns: repeat(4,1fr); gap:8px">
              <div v-for="(s,i) in engineStates" :key="s" style="padding:10px; border-radius:8px; text-align:center; background:rgba(0,30,0,0.4); border:1px solid rgba(6,214,160,0.2)">
                <div style="width:8px;height:8px;border-radius:50%;margin:0 auto 6px" :style="{background: tick%4===i?'#06d6a0':'#4a7a9b'}"></div>
                <div style="font-size:12px; color:#7aadcc">{{ s }}</div>
                <div style="font-size:11px; color:#4a7a9b; margin-top:4px">{{ ['92%','78%','87%','99%'][i] }}</div>
              </div>
            </div>
          </div>
        </div>
        <div class="card" style="display:flex; flex-direction:column; gap:10px">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:8px; color:#f77f00; font-size:12px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              实时事件日志
            </div>
            <span style="font-size:12px; color:#4a7a9b">滚动更新</span>
          </div>
          <div style="display:flex; flex-direction:column; gap:8px; overflow:auto">
            <div v-for="(e,i) in events" :key="i" style="padding:10px; border-radius:8px; background:rgba(0,20,0,0.4); border:1px solid rgba(255,255,255,0.06)">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px">
                <span style="font-size:11px; font-family:monospace; color:#4a7a9b">{{ e.eventTime }}</span>
                <span class="badge" :style="{background: e.color+'18', color: e.color}">{{ e.severity }}</span>
              </div>
              <div style="font-size:12px" :style="{color:e.color}">{{ e.type }}</div>
              <div style="font-size:11px; color:#7a8090; margin-top:2px">{{ e.description }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 2: 可视化报告 -->
      <div v-if="activeTab===2" style="display:grid; grid-template-columns: 1fr 1fr; gap:14px">
        <div class="card">
          <div style="font-size:12px; color:#f77f00; margin-bottom:10px">冲突类型分布</div>
          <div style="display:flex; align-items:center; justify-content:center; gap:12px; padding:20px 0">
            <svg width="180" height="180" viewBox="0 0 200 200">
              <g transform="translate(100,100)">
                <circle r="60" fill="none" stroke="#3d2000" stroke-width="30"/>
                <circle r="60" fill="none" stroke="#ef233c" stroke-width="30" stroke-dasharray="75.4 301.6" transform="rotate(-90)"/>
                <circle r="60" fill="none" stroke="#f77f00" stroke-width="30" stroke-dasharray="48.8 301.6" stroke-dashoffset="-75.4" transform="rotate(-90)"/>
                <circle r="60" fill="none" stroke="#7209b7" stroke-width="30" stroke-dasharray="39.9 301.6" stroke-dashoffset="-124.2" transform="rotate(-90)"/>
                <circle r="60" fill="none" stroke="#00b4d8" stroke-width="30" stroke-dasharray="31.1 301.6" stroke-dashoffset="-164.1" transform="rotate(-90)"/>
                <circle r="60" fill="none" stroke="#06d6a0" stroke-width="30" stroke-dasharray="26.7 301.6" stroke-dashoffset="-195.2" transform="rotate(-90)"/>
              </g>
            </svg>
            <div style="display:flex; flex-direction:column; gap:8px">
              <div v-for="c in conflictTypes" :key="c.name" style="display:flex; align-items:center; gap:6px; font-size:12px">
                <span style="width:10px;height:10px;border-radius:2px" :style="{background:c.color}"></span>
                <span style="color:#cc9955">{{ c.name }}</span>
                <span style="color:#e2e8f0; margin-left:auto">{{ c.value }}%</span>
              </div>
            </div>
          </div>
        </div>
        <div class="card">
          <div style="font-size:12px; color:#f77f00; margin-bottom:10px">各模态质量雷达图</div>
          <svg width="100%" height="200" viewBox="0 0 300 200">
            <g transform="translate(120,100)">
              <polygon v-for="n in [0.2,0.4,0.6,0.8,1]" :key="n" :points="radarPoints(n)" fill="none" stroke="#3d2000" stroke-width="1"/>
              <line v-for="(a,i) in radarAxes" :key="i" x1="0" y1="0" :x2="Math.cos((Math.PI*2/6)*i-Math.PI/2)*90" :y2="Math.sin((Math.PI*2/6)*i-Math.PI/2)*90" stroke="#3d2000" stroke-width="1"/>
              <polygon :points="radarDataPoints(radarDataA)" fill="rgba(247,127,0,0.2)" stroke="#f77f00" stroke-width="1.5"/>
              <polygon :points="radarDataPoints(radarDataB)" fill="rgba(6,214,160,0.15)" stroke="#06d6a0" stroke-width="1.5"/>
            </g>
          </svg>
        </div>
        <div class="card">
          <div style="font-size:12px; color:#f77f00; margin-bottom:10px">冲突消解漏斗</div>
          <div style="display:flex; flex-direction:column; gap:10px; padding:10px 0">
            <div v-for="item in funnelData" :key="item.phase" style="display:flex; align-items:center; gap:10px">
              <div style="width:70px; font-size:12px; color:#7a5020; text-align:right">{{ item.phase }}</div>
              <div style="flex:1; height:20px; background:rgba(255,255,255,0.06); border-radius:4px; overflow:hidden">
                <div style="height:100%; border-radius:4px; background:#f77f00; transition:width 0.6s" :style="{width:item.rate+'%'}"></div>
              </div>
              <div style="width:36px; font-size:12px; color:#e2e8f0">{{ item.rate }}%</div>
            </div>
          </div>
        </div>
        <div class="card" style="display:flex; flex-direction:column; gap:12px">
          <div style="font-size:12px; color:#f77f00">综合评估结论</div>
          <div v-for="m in evalConclusion" :key="m.label">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px">
              <span style="color:#cc9955">{{ m.label }}</span>
              <span :style="{color:m.color}">{{ m.value }}{{ m.suffix||'%' }}</span>
            </div>
            <div class="progress-bar"><div style="height:100%; border-radius:3px" :style="{width:m.value+'%', background:m.color}"></div></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { api } from '@/api/modules'
import SceneScoringEntry from '@/components/SceneScoringEntry.vue'

const tabs = ['静态扫描', '动态监控', '可视化报告']
const activeTab = ref(0)
const scanning = ref(false)
const scanProgress = ref(0)
const monitoring = ref(true)
const tick = ref(0)
const issues = ref<any[]>([])
const events = ref<any[]>([])

const scanStats = [
  { label: '扫描文件', value: '6', sub: '设计规范文档', color: '#f77f00', icon: 'scan' },
  { label: '检测规则', value: '86', sub: '已加载规则集', color: '#7209b7', icon: 'shield' },
  { label: '发现问题', value: '6', sub: '总计', color: '#ef233c', icon: 'alert' },
  { label: '已修复', value: '0', sub: '本次扫描', color: '#06d6a0', icon: 'check' },
]
const flowSeries = [
  { name: '语音流', color: '#00b4d8', points: '0,130 50,110 100,120 150,90 200,100 250,80 300,90 350,70 400,80 450,60 500,70' },
  { name: '触控流', color: '#f77f00', points: '0,140 50,130 100,110 150,120 200,100 250,110 300,90 350,100 400,80 450,90 500,70' },
  { name: '冲突事件', color: '#ef233c', points: '0,160 50,160 100,150 150,160 200,140 250,150 300,130 350,140 400,120 450,130 500,110' },
]
const liveMetrics = [
  { label: '当前语音交互率', value: '3.2/s', color: '#00b4d8' },
  { label: '当前触控交互率', value: '2.1/s', color: '#f77f00' },
  { label: '活跃冲突数', value: '2', color: '#ef233c' },
]
const engineStates = ['优先级策略', '时窗分割', '意图融合', '人工确认']
const conflictTypes = [
  { name: '模态歧义', value: 34, color: '#ef233c' },
  { name: '时序冲突', value: 22, color: '#f77f00' },
  { name: '资源争用', value: 18, color: '#7209b7' },
  { name: '响应缺失', value: 14, color: '#00b4d8' },
  { name: '状态死锁', value: 12, color: '#06d6a0' },
]
const radarAxes = ['语音交互模态', '触控交互模态', '感知交互模态', '跨模态融合', '冲突处理', '响应实时性']
const radarDataA = [85, 72, 65, 90, 68, 75]
const radarDataB = [92, 88, 78, 85, 82, 90]
const funnelData = [
  { phase: '扫描检测', rate: 100 }, { phase: '规则匹配', rate: 88 },
  { phase: '策略推荐', rate: 82 }, { phase: '自动消解', rate: 64 },
  { phase: '人工确认', rate: 28 }, { phase: '关闭归档', rate: 40 },
]
const evalConclusion = [
  { label: '静态扫描发现率', value: 94, color: '#f77f00' },
  { label: '动态冲突捕获率', value: 88, color: '#ef233c' },
  { label: '自动消解成功率', value: 64, color: '#06d6a0' },
  { label: '平均消解延迟', value: 28, suffix: 'ms', color: '#7209b7' },
  { label: '系统可用性', value: 99, color: '#00b4d8' },
]

function severityColor(s: string) { return s==='高'?'#ef233c':s==='中'?'#f77f00':'#06d6a0' }
function severityBg(s: string) { return s==='高'?'rgba(239,35,60,0.15)':s==='中'?'rgba(247,127,0,0.15)':'rgba(6,214,160,0.15)' }
function radarPoints(r: number) {
  return radarAxes.map((_,i)=>`${Math.cos((Math.PI*2/6)*i-Math.PI/2)*90*r+120},${Math.sin((Math.PI*2/6)*i-Math.PI/2)*90*r+100}`).join(' ')
}
function radarDataPoints(data: number[]) {
  return data.map((v,i)=>`${Math.cos((Math.PI*2/6)*i-Math.PI/2)*90*(v/100)+120},${Math.sin((Math.PI*2/6)*i-Math.PI/2)*90*(v/100)+100}`).join(' ')
}

function startScan() {
  scanning.value = true; scanProgress.value = 0
  const iv = setInterval(()=>{ scanProgress.value += 4; if(scanProgress.value>=100){ clearInterval(iv); scanning.value=false } }, 80)
}

let timer: any
onMounted(async () => {
  const [r1, r2]: any = await Promise.all([api.module2.issues(), api.module2.events()])
  if (r1?.code === 200) issues.value = r1.data
  if (r2?.code === 200) events.value = r2.data
  timer = setInterval(()=>{ if(monitoring.value) tick.value++ }, 2000)
})
onUnmounted(()=> clearInterval(timer))
</script>

<style scoped>
.module { display: flex; flex-direction: column; gap: 14px; }
.mod-header { display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; border-radius: 12px; border: 1px solid; }
.mod-header-left { display: flex; align-items: center; gap: 12px; }
.mod-header-right { display: flex; align-items: center; gap: 10px; }
.tab-content { flex: 1; overflow: auto; }
</style>