<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #3d0008 0%, #1a0003 100%); border-color: #c1121f;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(230,57,70,0.12); color:#e63946; border-color:rgba(230,57,70,0.3)">← 返回主控台</button>
        <div>
          <div style="font-size:11px; color:#8b1a22">MODULE 05 · CREW PERCEPTION INTERACTION ANALYSIS</div>
          <div style="font-size:14px; color:#e2e8f0">驾驶舱机组感知交互约束分析软件工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px" :style="{color: running?'#e63946':'#4a7a9b'}">
          <span class="dot" style="width:8px;height:8px;border-radius:50%;" :style="{background: running?'#e63946':'#4a7a9b'}"></span>
          {{ running ? `测试运行中 ${runProgress.toFixed(0)}%` : '测试引擎就绪' }}
        </div>
        <button class="btn" @click="startTest" :disabled="running" style="background:linear-gradient(135deg,#e63946,#c1121f); color:#fff; border:none">{{ running ? '运行中...' : '运行测试集' }}</button>
        <button class="btn" style="background:rgba(230,57,70,0.12); color:#e63946; border-color:rgba(230,57,70,0.3)">导出报告</button>
        <SceneScoringEntry :project-id="String($route.params.projectId)" />
      </div>
    </div>

    <div class="tabs">
      <div v-for="(t,i) in tabs" :key="t" class="tab" :class="{active:activeTab===i}" @click="activeTab=i" :style="activeTab===i?{background:'linear-gradient(135deg,#3d0008,#2a0005)',color:'#e63946',borderColor:'rgba(230,57,70,0.3)'}:{}" style="color:#6b1520">{{ t }}</div>
    </div>

    <div class="tab-content">
      <!-- TAB 0: 候选模型加载 -->
      <div v-if="activeTab===0" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div style="display:flex; gap:8px; font-size:12px">
            <span style="color:#6b1520">已加载: </span>
            <span class="badge" style="background:rgba(6,214,160,0.12); color:#06d6a0">已测试 6</span>
            <span class="badge" style="background:rgba(230,57,70,0.12); color:#e63946">运行中 1</span>
            <span class="badge" style="background:rgba(74,122,155,0.12); color:#4a7a9b">待测试 1</span>
          </div>
          <div style="display:flex; align-items:center; gap:8px">
            <span style="font-size:12px; color:#6b1520">排序:</span>
            <button v-for="s in [{k:'accuracy',l:'精度'},{k:'latency',l:'延迟'},{k:'power',l:'功耗'}]" :key="s.k" @click="sortBy=s.k" class="btn" style="font-size:11px; padding:4px 10px" :style="sortBy===s.k?{background:'rgba(230,57,70,0.15)',color:'#e63946',borderColor:'rgba(230,57,70,0.3)'}:{background:'rgba(255,255,255,0.04)',color:'#6b1520',borderColor:'rgba(61,0,8,0.5)'}">{{ s.l }}</button>
          </div>
        </div>
        <div style="display:grid; grid-template-columns: repeat(4,1fr); gap:12px">
          <div v-for="model in sortedModels" :key="model.id" @click="toggleModel(model.id)" style="padding:16px; border-radius:12px; cursor:pointer; transition:all 0.2s; display:flex; flex-direction:column; gap:8px" :style="{background: selectedModels.includes(model.id) ? model.color + '12' : 'var(--bg-card)', border: '1px solid ' + (selectedModels.includes(model.id) ? model.color + '44' : '#3d0008')}">
            <div style="display:flex; justify-content:space-between; align-items:center">
              <span style="font-size:11px; font-family:monospace" :style="{color:model.color}">{{ model.id }}</span>
              <div style="display:flex; align-items:center; gap:4px">
                <svg v-if="selectedModels.includes(model.id)" width="12" height="12" viewBox="0 0 24 24" fill="none" :stroke="model.color" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                <span class="badge" :style="{background: model.status==='已测试'?'rgba(6,214,160,0.12)':model.status==='运行中'?model.color+'18':'rgba(74,122,155,0.12)', color: model.status==='已测试'?'#06d6a0':model.status==='运行中'?model.color:'#4a7a9b'}">{{ model.status }}</span>
              </div>
            </div>
            <div style="font-size:12px; color:#e2e8f0">{{ model.name }}</div>
            <div style="font-size:11px; color:#6b1520">{{ model.type }} · {{ model.task }}</div>
            <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:6px; margin-top:4px">
              <div v-for="p in [{k:'精度',v:model.accuracy+'%',c:model.color},{k:'延迟',v:model.latency+'ms',c:'#f77f00'},{k:'功耗',v:model.power+'W',c:'#7209b7'}]" :key="p.k" style="text-align:center; padding:6px 2px; border-radius:4px; background:rgba(255,255,255,0.04)">
                <div style="font-size:12px; font-weight:700" :style="{color:p.c}">{{ p.v }}</div>
                <div style="font-size:9px; color:#6b1520">{{ p.k }}</div>
              </div>
            </div>
            <div style="font-size:11px; color:#6b1520">大小: {{ model.sizeMb }}</div>
          </div>
        </div>
      </div>

      <!-- TAB 1: 测试数据集运行 -->
      <div v-if="activeTab===1" class="grid-3">
        <div style="grid-column: span 2; display:flex; flex-direction:column; gap:14px">
          <div v-if="running" class="card" style="background:rgba(230,57,70,0.06); border-color:rgba(230,57,70,0.25)">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
              <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#e63946">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
                正在对8个候选模型运行标准化测试数据集...
              </div>
              <span style="font-size:12px; color:#e63946">{{ runProgress.toFixed(0) }}%</span>
            </div>
            <div class="progress-bar"><div style="height:100%; border-radius:3px; background:linear-gradient(90deg,#e63946,#f77f00); transition:width 0.1s" :style="{width:runProgress+'%'}"></div></div>
          </div>
          <div class="card">
            <div style="display:flex; align-items:center; gap:8px; color:#e63946; font-size:12px; margin-bottom:10px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/></svg>
              测试数据集状态
            </div>
            <div style="display:flex; flex-direction:column; gap:8px">
              <div v-for="(ds,i) in datasets" :key="i" style="padding:12px 14px; border-radius:8px; background:rgba(30,0,5,0.5); border:1px solid rgba(61,0,8,0.5)">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px">
                  <div style="font-size:12px; color:#e2e8f0">{{ ds.name }}</div>
                  <span class="badge" :style="{background: ds.status==='完成'?'rgba(6,214,160,0.12)':ds.status==='运行中'?'rgba(230,57,70,0.12)':'rgba(74,122,155,0.12)', color: ds.status==='完成'?'#06d6a0':ds.status==='运行中'?'#e63946':'#4a7a9b'}">{{ ds.status }}</span>
                </div>
                <div style="display:flex; gap:14px; font-size:11px; color:#6b1520">
                  <span>{{ ds.samples }} 样本</span><span>{{ ds.classes }} 类别</span><span>{{ ds.source }}</span>
                </div>
                <div v-if="ds.status==='完成'||ds.status==='运行中'" style="margin-top:6px; height:6px; border-radius:3px; background:rgba(255,255,255,0.06); overflow:hidden">
                  <div style="height:100%; border-radius:3px" :style="{width: ds.status==='完成'?'100%':runProgress*0.6+'%', background: ds.status==='完成'?'#06d6a0':'#e63946'}"></div>
                </div>
              </div>
            </div>
          </div>
          <div class="card" style="flex:1">
            <div style="font-size:12px; color:#e63946; margin-bottom:10px">批次精度趋势</div>
            <svg width="100%" height="140" viewBox="0 0 400 140">
              <g stroke="#3d0008" stroke-dasharray="3,3"><line x1="0" y1="110" x2="400" y2="110"/><line x1="0" y1="70" x2="400" y2="70"/><line x1="0" y1="30" x2="400" y2="30"/></g>
              <polyline points="40,110 120,80 200,55 280,35" fill="none" stroke="#e63946" stroke-width="2"/>
              <polyline points="40,90 120,60 200,40 280,25" fill="none" stroke="#f77f00" stroke-width="2"/>
              <polyline points="40,125 120,100 200,80 280,65" fill="none" stroke="#7209b7" stroke-width="2"/>
              <polyline points="40,70 120,45 200,30 280,15" fill="none" stroke="#06d6a0" stroke-width="2"/>
              <text x="40" y="135" font-size="10" fill="#6b1520">B1</text><text x="120" y="135" font-size="10" fill="#6b1520">B2</text>
              <text x="200" y="135" font-size="10" fill="#6b1520">B3</text><text x="280" y="135" font-size="10" fill="#6b1520">B4</text>
            </svg>
          </div>
        </div>
        <div class="card" style="display:flex; flex-direction:column; gap:10px">
          <div style="font-size:12px; color:#e63946">实时测试指标</div>
          <div style="display:flex; flex-direction:column; gap:8px">
            <div v-for="model in candidates.filter(m=>m.status!=='待测试')" :key="model.id" style="padding:12px; border-radius:8px; background:rgba(30,0,5,0.5); border:1px solid rgba(255,255,255,0.06)">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
                <span style="font-size:12px" :style="{color:model.color}">{{ model.id }}</span>
                <span style="font-size:12px; color:#6b1520">{{ model.accuracy }}%</span>
              </div>
              <div class="progress-bar" style="margin-bottom:6px"><div style="height:100%; border-radius:3px" :style="{width:model.accuracy+'%', background:model.color}"></div></div>
              <div style="display:flex; gap:10px; font-size:11px">
                <span style="color:#f77f00">{{ model.latency }}ms</span>
                <span style="color:#7209b7">{{ model.power }}W</span>
                <span style="color:#4a7a9b">{{ model.sizeMb }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 2: 多维指标分析 -->
      <div v-if="activeTab===2" style="display:grid; grid-template-columns: 1fr 1fr; gap:14px">
        <div class="card">
          <div style="font-size:12px; color:#e63946; margin-bottom:10px">综合性能雷达图 (Top 5 模型)</div>
          <svg width="100%" height="220" viewBox="0 0 300 220">
            <g transform="translate(130,110)">
              <polygon v-for="n in [0.2,0.4,0.6,0.8,1]" :key="n" :points="radarPoints(n)" fill="none" stroke="#3d0008" stroke-width="1"/>
              <line v-for="(a,i) in radarAxes" :key="i" x1="0" y1="0" :x2="Math.cos((Math.PI*2/6)*i-Math.PI/2)*90" :y2="Math.sin((Math.PI*2/6)*i-Math.PI/2)*90" stroke="#3d0008" stroke-width="1"/>
              <polygon :points="radarDataPoints(radarMA)" fill="rgba(230,57,70,0.15)" stroke="#e63946" stroke-width="1.5"/>
              <polygon :points="radarDataPoints(radarMB)" fill="rgba(247,127,0,0.1)" stroke="#f77f00" stroke-width="1.5"/>
              <polygon :points="radarDataPoints(radarMC)" fill="rgba(114,9,183,0.1)" stroke="#7209b7" stroke-width="1.5"/>
              <polygon :points="radarDataPoints(radarMD)" fill="rgba(0,180,216,0.1)" stroke="#00b4d8" stroke-width="1.5"/>
              <polygon :points="radarDataPoints(radarMH)" fill="rgba(6,214,160,0.12)" stroke="#06d6a0" stroke-width="1.5"/>
            </g>
          </svg>
        </div>
        <div class="card">
          <div style="font-size:12px; color:#e63946; margin-bottom:10px">精度 vs 延迟 分布图</div>
          <svg width="100%" height="220" viewBox="0 0 300 220">
            <g stroke="#3d0008" stroke-dasharray="3,3"><line x1="30" y1="190" x2="280" y2="190"/><line x1="30" y1="140" x2="280" y2="140"/><line x1="30" y1="90" x2="280" y2="90"/><line x1="30" y1="40" x2="280" y2="40"/></g>
            <g v-for="d in scatterData" :key="d.name">
              <circle :cx="30+d.latency*2.5" :cy="190-(d.accuracy-85)*10" :r="d.power*1.5" :fill="d.color" fill-opacity="0.3" :stroke="d.color" stroke-width="1"/>
              <text :x="30+d.latency*2.5" :y="190-(d.accuracy-85)*10-d.power*1.8" text-anchor="middle" :fill="d.color" font-size="9">{{ d.name }}</text>
            </g>
            <text x="155" y="210" text-anchor="middle" fill="#6b1520" font-size="10">延迟(ms)</text>
            <text x="10" y="115" text-anchor="middle" fill="#6b1520" font-size="10" transform="rotate(-90 10 115)">精度(%)</text>
          </svg>
          <div style="font-size:11px; text-align:center; color:#4a2030; margin-top:4px">气泡大小代表功耗大小</div>
        </div>
        <div class="card">
          <div style="font-size:12px; color:#e63946; margin-bottom:10px">多维指标对比柱状图</div>
          <div style="display:flex; align-items:flex-end; gap:20px; height:140px; padding:10px 0">
            <div v-for="m in candidates.filter(x=>x.status!=='待测试').slice(0,5)" :key="m.id" style="flex:1; display:flex; flex-direction:column; align-items:center; gap:4px">
              <div style="width:100%; display:flex; align-items:flex-end; gap:2px; height:100px">
                <div style="flex:1; border-radius:2px 2px 0 0; background:#e63946" :style="{height:m.precisionVal+'px'}"></div>
                <div style="flex:1; border-radius:2px 2px 0 0; background:#f77f00" :style="{height:m.recallVal+'px'}"></div>
                <div style="flex:1; border-radius:2px 2px 0 0; background:#7209b7" :style="{height:m.f1+'px'}"></div>
              </div>
              <span style="font-size:10px; color:#6b1520">{{ m.id }}</span>
            </div>
          </div>
        </div>
        <div class="card">
          <div style="font-size:12px; color:#e63946; margin-bottom:10px">能效比排名</div>
          <div style="display:flex; flex-direction:column; gap:8px">
            <div v-for="(m, rank) in candidates.filter(x=>x.status!=='待测试').sort((a,b)=>(b.accuracy/b.power)-(a.accuracy/a.power))" :key="m.id" style="display:flex; align-items:center; gap:10px; padding:8px 10px; border-radius:8px" :style="{background: rank===0 ? m.color+'15' : 'rgba(30,0,5,0.4)', border: '1px solid ' + (rank===0 ? m.color+'33' : 'rgba(61,0,8,0.4)')}">
              <div style="width:24px;height:24px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700" :style="{background: rank<3?(['#ffd700','#c0c0c0','#cd7f32'][rank]+'22'):'rgba(255,255,255,0.05)', color: rank<3?['#ffd700','#c0c0c0','#cd7f32'][rank]:'#4a2030'}">{{ rank+1 }}</div>
              <div style="flex:1">
                <div style="display:flex; justify-content:space-between">
                  <span style="font-size:12px" :style="{color:m.color}">{{ m.name }}</span>
                  <span style="font-size:12px; color:#e2e8f0">{{ (m.accuracy/m.power).toFixed(1) }} 分/W</span>
                </div>
                <div style="display:flex; gap:10px; font-size:11px; margin-top:2px; color:#4a2030">
                  <span :style="{color:m.color}">{{ m.accuracy }}%</span><span style="color:#7209b7">{{ m.power }}W</span><span>{{ m.sizeMb }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 3: 对比报告 -->
      <div v-if="activeTab===3" class="grid-3">
        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:12px">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:8px; color:#e63946; font-size:12px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              候选模型对比分析报告
            </div>
            <button class="btn" style="background:rgba(230,57,70,0.12); color:#e63946; border-color:rgba(230,57,70,0.3)">导出 PDF</button>
          </div>
          <div style="display:flex; flex-direction:column; gap:10px; max-height:420px; overflow:auto">
            <div v-for="s in reportSections" :key="s.title" style="padding:14px; border-radius:8px; background:rgba(20,0,3,0.5); border:1px solid rgba(255,255,255,0.06)">
              <div style="font-size:12px; font-weight:600; color:s.color; margin-bottom:6px">{{ s.title }}</div>
              <div style="font-size:12px; color:#8b3040; line-height:1.7; white-space:pre-line">{{ s.content }}</div>
            </div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px">
          <div class="card" style="text-align:center">
            <div style="font-size:12px; color:#e63946; margin-bottom:8px">推荐模型</div>
            <div style="width:56px;height:56px;border-radius:16px; background:rgba(6,214,160,0.15); border:2px solid rgba(6,214,160,0.4); display:flex;align-items:center;justify-content:center; margin:0 auto">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#06d6a0" stroke-width="2"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
            </div>
            <div style="font-size:14px; font-weight:700; color:#06d6a0; margin-top:8px">Tiny-AlertNet</div>
            <div style="font-size:11px; color:#6b1520">M-H · CNN轻量</div>
            <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:8px; margin-top:10px">
              <div v-for="m in [{label:'精度',value:'97.8%',color:'#06d6a0'},{label:'延迟',value:'8ms',color:'#f77f00'},{label:'功耗',value:'0.9W',color:'#7209b7'}]" :key="m.label" :style="{textAlign:'center', padding:'8px', borderRadius:'8px', background: m.color+'12', border: '1px solid ' + m.color+'22'}">
                <div style="font-size:12px; font-weight:700" :style="{color:m.color}">{{ m.value }}</div>
                <div style="font-size:9px; color:#6b1520">{{ m.label }}</div>
              </div>
            </div>
          </div>
          <div class="card">
            <div style="font-size:12px; color:#e63946; margin-bottom:8px">综合评分排名</div>
            <div v-for="(m,i) in [{name:'Tiny-AlertNet',score:96,color:'#06d6a0'},{name:'ViT-Aviation',score:89,color:'#f77f00'},{name:'ResNet-Cockpit',score:85,color:'#e63946'},{name:'YOLO-v8',score:82,color:'#7209b7'},{name:'EfficientNet-B4',score:80,color:'#00b4d8'}]" :key="m.name" style="margin-bottom:10px">
              <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px">
                <span :style="{color:m.color}">#{{ i+1 }} {{ m.name }}</span>
                <span :style="{color:m.color}">{{ m.score }}</span>
              </div>
              <div class="progress-bar"><div style="height:100%; border-radius:3px" :style="{width:m.score+'%', background:m.color}"></div></div>
            </div>
          </div>
          <div v-for="m in [{label:'约束延迟达标率',value:86,color:'#e63946'},{label:'精度约束达标率',value:100,color:'#06d6a0'},{label:'功耗约束达标率',value:86,color:'#7209b7'},{label:'部署推荐置信度',value:94,color:'#00b4d8'}]" :key="m.label" class="card">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px">
              <span style="color:#6b1520">{{ m.label }}</span>
              <span :style="{color:m.color}">{{ m.value }}%</span>
            </div>
            <div class="progress-bar"><div style="height:100%; border-radius:3px" :style="{width:m.value+'%', background:m.color}"></div></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api } from '@/api/modules'
import SceneScoringEntry from '@/components/SceneScoringEntry.vue'

const tabs = ['候选模型加载', '测试数据集运行', '多维指标分析', '对比报告']
const activeTab = ref(0)
const running = ref(false)
const runProgress = ref(0)
const selectedModels = ref<string[]>(['M-A', 'M-B', 'M-H'])
const sortBy = ref('accuracy')
const candidates = ref<any[]>([])
const datasets = ref<any[]>([])

const radarAxes = ['精确率', '召回率', '实时性', '能效比', '模型大小', '鲁棒性']
const radarMA = [93, 94, 85, 70, 72, 88]
const radarMB = [97, 96, 45, 40, 20, 94]
const radarMC = [90, 92, 95, 62, 85, 85]
const radarMD = [91, 92, 90, 85, 95, 84]
const radarMH = [98, 97, 98, 99, 99, 96]

const reportSections = [
  { title: '1. 测试覆盖摘要', color: '#e63946', content: '本次评估共测试8个候选感知模型，使用5个标准化数据集（共5,120个样本），覆盖正常飞行、告警场景、低能见度、机组视线行为及压力测试等场景，记录精度、延迟、功耗等7项核心指标。' },
  { title: '2. 综合性能排名', color: '#f77f00', content: '① Tiny-AlertNet（M-H）: 精度97.8%、延迟8ms、功耗0.9W —— 综合最优\n② ViT-Aviation-Base（M-B）: 精度96.8%，鲁棒性最强\n③ ResNet-Cockpit-v2（M-A）: 精度94.2%，适合通用感知任务\n④ YOLO-v8-Cockpit（M-C）: 多目标检测最优，实时性强（18ms）' },
  { title: '3. 各维度最优模型', color: '#06d6a0', content: '• 最高精度: Tiny-AlertNet (97.8%)\n• 最低延迟: Tiny-AlertNet (8ms)\n• 最低功耗: Tiny-AlertNet (0.9W)\n• 最佳鲁棒性: ViT-Aviation-Base\n• 最佳能效比: Tiny-AlertNet (108.7分/W)' },
  { title: '4. 部署方案建议', color: '#7209b7', content: '方案A（推荐）：主系统部署Tiny-AlertNet（告警/紧急）+ ViT-Aviation（仪表识别），双引擎互补\n方案B：轻量化部署EfficientNet-B4 + YOLO-v8-Cockpit\n方案C：高精度方案，ViT-Aviation作为主引擎，ResNet-Cockpit作为备份' },
  { title: '5. 关键约束验证', color: '#00b4d8', content: '延迟约束（<50ms）：通过模型数 6/7\n精度约束（>90%）：全部通过\n功耗约束（<10W）：全部通过\n模型大小约束（<100MB）：6/7通过' },
]

const scatterData = computed(() => candidates.value.filter(m => m.status !== '待测试').map(m => ({
  name: m.id, latency: m.latency, accuracy: m.accuracy, power: m.power, color: m.color
})))

const sortedModels = computed(() => {
  const arr = [...candidates.value]
  arr.sort((a, b) => {
    if (sortBy.value === 'accuracy') return b.accuracy - a.accuracy
    if (sortBy.value === 'latency') return a.latency - b.latency
    if (sortBy.value === 'power') return a.power - b.power
    return 0
  })
  return arr
})

function toggleModel(id: string) {
  selectedModels.value = selectedModels.value.includes(id) ? selectedModels.value.filter(m => m !== id) : [...selectedModels.value, id]
}
function startTest() {
  running.value = true; runProgress.value = 0
  const iv = setInterval(()=>{ runProgress.value += 1.5; if(runProgress.value>=100){ clearInterval(iv); running.value=false } }, 100)
}
function radarPoints(r: number) {
  return radarAxes.map((_,i)=>`${Math.cos((Math.PI*2/6)*i-Math.PI/2)*90*r+130},${Math.sin((Math.PI*2/6)*i-Math.PI/2)*90*r+110}`).join(' ')
}
function radarDataPoints(data: number[]) {
  return data.map((v,i)=>`${Math.cos((Math.PI*2/6)*i-Math.PI/2)*90*(v/100)+130},${Math.sin((Math.PI*2/6)*i-Math.PI/2)*90*(v/100)+110}`).join(' ')
}

onMounted(async () => {
  const [r1, r2]: any = await Promise.all([api.module5.candidates(), api.module5.datasets()])
  if (r1?.code === 200) candidates.value = r1.data
  if (r2?.code === 200) datasets.value = r2.data
})
</script>

<style scoped>
.module { display: flex; flex-direction: column; gap: 14px; }
.mod-header { display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; border-radius: 12px; border: 1px solid; }
.mod-header-left { display: flex; align-items: center; gap: 12px; }
.mod-header-right { display: flex; align-items: center; gap: 10px; }
.tab-content { flex: 1; overflow: auto; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
</style>