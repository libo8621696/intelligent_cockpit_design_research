<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #003322 0%, #001510 100%); border-color: #04a87d;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(6,214,160,0.12); color:#06d6a0; border-color:rgba(6,214,160,0.3)">← 返回主控台</button>
        <div>
          <div style="font-size:11px; color:#047a5a">MODULE 04 · VOICE INTERACTION CONSTRAINT ANALYSIS</div>
          <div style="font-size:14px; color:#e2e8f0">驾驶舱语音交互约束分析工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#06d6a0">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
          语音分析引擎 v3.1 就绪
        </div>
        <button class="btn" @click="startEval" :disabled="evaluating" style="background:linear-gradient(135deg,#06d6a0,#04a87d); color:#001510; border:none">
          {{ evaluating ? `评估中 ${evalProgress}%` : '启动性能评估' }}
        </button>
        <button class="btn" style="background:rgba(6,214,160,0.12); color:#06d6a0; border-color:rgba(6,214,160,0.3)">导出报告</button>
        <SceneScoringEntry :project-id="String($route.params.projectId)" />
      </div>
    </div>

    <div class="tabs">
      <div v-for="(t,i) in tabs" :key="t" class="tab" :class="{active:activeTab===i}" @click="activeTab=i" :style="activeTab===i?{background:'linear-gradient(135deg,#003322,#002218)',color:'#06d6a0',borderColor:'rgba(6,214,160,0.3)'}:{}" style="color:#1a6b4a">{{ t }}</div>
    </div>

    <div class="tab-content">
      <!-- TAB 0: 噪声数据库 -->
      <div v-if="activeTab===0" class="grid-3">
        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:10px">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:8px; color:#06d6a0; font-size:12px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>
              噪声数据库 — 共 {{ noises.length }} 个噪声类别
            </div>
            <div style="display:flex; gap:8px">
              <span class="badge" style="background:rgba(239,35,60,0.12); color:#ef233c">极高危 1</span>
              <span class="badge" style="background:rgba(247,127,0,0.12); color:#f77f00">高噪 2</span>
              <span class="badge" style="background:rgba(6,214,160,0.12); color:#06d6a0">低噪 1</span>
            </div>
          </div>
          <div style="display:flex; flex-direction:column; gap:8px">
            <div v-for="n in noises" :key="n.id" @click="selectedNoise=selectedNoise===n.id?null:n.id" style="padding:14px; border-radius:10px; cursor:pointer; transition:all 0.2s" :style="{background: selectedNoise===n.id ? 'rgba(6,214,160,0.08)' : 'rgba(0,30,20,0.4)', border: '1px solid ' + (selectedNoise===n.id ? 'rgba(6,214,160,0.4)' : 'rgba(0,80,50,0.4)')}">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
                <div style="display:flex; align-items:center; gap:10px">
                  <span style="font-size:11px; font-family:monospace; color:#06d6a0">{{ n.id }}</span>
                  <span style="font-size:12px; color:#e2e8f0">{{ n.name }}</span>
                  <span class="badge" :style="{background: levelColor(n.level)+'18', color: levelColor(n.level)}">{{ n.level }}噪声</span>
                </div>
                <div style="display:flex; align-items:center; gap:10px; font-size:12px">
                  <span style="color:#1a6b4a">{{ n.samples }} 样本</span>
                  <button @click.stop style="display:flex; align-items:center; gap:4px; padding:4px 8px; border-radius:4px; background:rgba(6,214,160,0.12); color:#06d6a0; font-size:11px; border:none; cursor:pointer">
                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
                    试听
                  </button>
                </div>
              </div>
              <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:10px; font-size:12px">
                <div><span style="color:#1a6b4a">SNR: </span><span :style="{color: n.snr<10?'#ef233c':n.snr<18?'#f77f00':'#06d6a0'}">{{ n.snr }} dB</span></div>
                <div><span style="color:#1a6b4a">频率范围: </span><span style="color:#7aadcc">{{ n.freqRange }}</span></div>
                <div><span style="color:#1a6b4a">类别: </span><span style="color:#7aadcc">{{ n.category }}</span></div>
              </div>
            </div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:14px">
          <div class="card">
            <div style="font-size:12px; color:#06d6a0; margin-bottom:10px">噪声频谱分析</div>
            <div style="display:flex; align-items:flex-end; gap:6px; height:120px; padding:10px 0">
              <div v-for="f in freqData" :key="f.freq" style="flex:1; display:flex; flex-direction:column; align-items:center; gap:4px">
                <div style="width:100%; border-radius:3px 3px 0 0; background:#06d6a0; transition:height 0.5s" :style="{height:f.energy+'px'}"></div>
                <span style="font-size:9px; color:#1a6b4a">{{ f.freq }}</span>
              </div>
            </div>
          </div>
          <div class="card" style="flex:1">
            <div style="font-size:12px; color:#06d6a0; margin-bottom:10px">数据库统计</div>
            <div style="display:flex; flex-direction:column; gap:12px">
              <div v-for="m in dbStats" :key="m.label" style="display:flex; justify-content:space-between; align-items:center">
                <span style="font-size:12px; color:#1a6b4a">{{ m.label }}</span>
                <span style="font-size:12px; font-weight:600" :style="{color:m.color}">{{ m.value }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 1: 语音识别模型 -->
      <div v-if="activeTab===1" style="display:grid; grid-template-columns: 1fr 1fr; gap:14px">
        <div v-for="model in asrModels" :key="model.id" @click="selectedModel=model.id" style="padding:20px; border-radius:12px; cursor:pointer; transition:all 0.2s; display:flex; flex-direction:column; gap:12px" :style="{background: selectedModel===model.id ? 'rgba(6,214,160,0.08)' : 'var(--bg-card)', border: '1px solid ' + (selectedModel===model.id ? 'rgba(6,214,160,0.4)' : '#003322')}">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:10px">
              <div style="width:40px;height:40px;border-radius:10px; background:rgba(6,214,160,0.12); border:1px solid rgba(6,214,160,0.25); display:flex; align-items:center; justify-content:center">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#06d6a0" stroke-width="2"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>
              </div>
              <div>
                <div style="font-size:12px; color:#e2e8f0">{{ model.name }}</div>
                <div style="font-size:11px; color:#1a6b4a">{{ model.id }} · {{ model.type }}</div>
              </div>
            </div>
            <div style="display:flex; flex-direction:column; align-items:flex-end; gap:4px">
              <span v-if="model.finetuned" class="badge" style="background:rgba(6,214,160,0.15); color:#06d6a0">航空微调</span>
              <span v-if="selectedModel===model.id" class="badge" style="background:rgba(6,214,160,0.25); color:#06d6a0">已选择</span>
            </div>
          </div>
          <div style="display:grid; grid-template-columns: 1fr 1fr; gap:8px">
            <div v-for="p in [{k:'参数量',v:model.params},{k:'支持语言',v:model.lang},{k:'WER',v:model.wer+'%',color:model.wer<5?'#06d6a0':model.wer<8?'#f77f00':'#ef233c'},{k:'推理延迟',v:model.latency+'ms',color:model.latency<200?'#06d6a0':'#f77f00'}]" :key="p.k" style="padding:8px; border-radius:6px; background:rgba(0,30,20,0.5); border:1px solid rgba(0,80,50,0.3)">
              <div style="font-size:11px; color:#1a6b4a">{{ p.k }}</div>
              <div style="font-size:14px; font-weight:600" :style="{color:p.color||'#7aadcc'}">{{ p.v }}</div>
            </div>
          </div>
          <div>
            <div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:4px"><span style="color:#1a6b4a">词错率 (WER) 评级</span><span style="color:#06d6a0">{{ model.wer }}%</span></div>
            <div class="progress-bar"><div style="height:100%; border-radius:3px; background:linear-gradient(90deg,#06d6a0,#00b4d8)" :style="{width:(100-model.wer*3)+'%'}"></div></div>
          </div>
        </div>
      </div>

      <!-- TAB 2: 性能评估 -->
      <div v-if="activeTab===2" style="display:flex; flex-direction:column; gap:14px">
        <div v-if="evaluating" class="card" style="background:rgba(6,214,160,0.06); border-color:rgba(6,214,160,0.25)">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
            <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#06d6a0">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
              正在评估 WhisperLarge-Aviation 语音识别性能...
            </div>
            <span style="font-size:12px; color:#06d6a0">{{ evalProgress }}% · 已处理 {{ Math.floor(evalProgress*28.4) }} 样本</span>
          </div>
          <div class="progress-bar"><div style="height:100%; border-radius:3px; background:linear-gradient(90deg,#06d6a0,#00b4d8); transition:width 0.1s" :style="{width:evalProgress+'%'}"></div></div>
        </div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:14px">
          <div class="card">
            <div style="font-size:12px; color:#06d6a0; margin-bottom:10px">WER vs SNR 性能曲线 (4种模型对比)</div>
            <svg width="100%" height="180" viewBox="0 0 400 180">
              <g stroke="#003322" stroke-dasharray="3,3"><line x1="0" y1="150" x2="400" y2="150"/><line x1="0" y1="110" x2="400" y2="110"/><line x1="0" y1="70" x2="400" y2="70"/></g>
              <polyline v-for="s in snrSeries" :key="s.name" :points="s.points" :stroke="s.color" fill="none" stroke-width="2"/>
            </svg>
          </div>
          <div class="card">
            <div style="font-size:12px; color:#06d6a0; margin-bottom:10px">WER随样本批次变化趋势</div>
            <svg width="100%" height="180" viewBox="0 0 400 180">
              <g stroke="#003322" stroke-dasharray="3,3"><line x1="0" y1="150" x2="400" y2="150"/><line x1="0" y1="100" x2="400" y2="100"/><line x1="0" y1="50" x2="400" y2="50"/></g>
              <polyline points="0,140 50,130 100,120 150,115 200,110 250,105 300,100 350,95 400,90" fill="none" stroke="#06d6a0" stroke-width="2"/>
              <polyline points="0,155 50,150 100,145 150,140 200,138 250,135 300,132 350,130 400,128" fill="none" stroke="#00b4d8" stroke-width="1.5" opacity="0.7"/>
              <polyline points="0,165 50,162 100,160 150,158 200,156 250,154 300,152 350,150 400,148" fill="none" stroke="#f77f00" stroke-width="1.5" opacity="0.7"/>
            </svg>
          </div>
        </div>
        <div style="display:grid; grid-template-columns: repeat(4,1fr); gap:12px">
          <div v-for="m in evalMetrics" :key="m.label" class="card" style="text-align:center">
            <div style="display:flex; align-items:center; justify-content:center; gap:4px; margin-bottom:4px">
              <svg v-if="m.pass" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#06d6a0" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14L23 10"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
              <svg v-else width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#ef233c" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
              <span style="font-size:12px" :style="{color:m.pass?'#06d6a0':'#ef233c'}">{{ m.pass?'达标':'未达标' }}</span>
            </div>
            <div style="font-size:24px; font-weight:700; color:#e2e8f0">{{ m.value }}</div>
            <div style="font-size:12px; color:#1a6b4a">{{ m.label }}</div>
            <div style="font-size:11px; color:#4a7a9b; margin-top:4px">{{ m.sub }}</div>
          </div>
        </div>
      </div>

      <!-- TAB 3: 综合分析报告 -->
      <div v-if="activeTab===3" class="grid-3">
        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:12px">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:8px; color:#06d6a0; font-size:12px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              驾驶舱语音交互约束综合分析报告
            </div>
            <button class="btn" style="background:rgba(6,214,160,0.12); color:#06d6a0; border-color:rgba(6,214,160,0.3)">导出 PDF</button>
          </div>
          <div style="display:flex; flex-direction:column; gap:10px">
            <div v-for="s in reportSections" :key="s.title" style="padding:14px; border-radius:8px; background:rgba(0,15,10,0.5); border:1px solid rgba(255,255,255,0.06)">
              <div style="font-size:12px; font-weight:600; color:s.color; margin-bottom:6px">{{ s.title }}</div>
              <div style="font-size:12px; color:#4a9b78; line-height:1.7; white-space:pre-line">{{ s.content }}</div>
            </div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px">
          <div class="card" style="text-align:center">
            <div style="font-size:12px; color:#06d6a0; margin-bottom:8px">综合评级</div>
            <div style="font-size:48px; font-weight:700; color:#06d6a0">A</div>
            <div style="font-size:12px; color:#1a6b4a; margin:4px 0">语音识别性能</div>
            <div class="progress-bar" style="margin:8px 0"><div style="width:91%; background:linear-gradient(90deg,#06d6a0,#00b4d8)"></div></div>
            <div style="font-size:11px; color:#1a6b4a">得分：91/100</div>
          </div>
          <div v-for="m in reportMetrics" :key="m.label" class="card">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px">
              <span style="color:#1a6b4a">{{ m.label }}</span>
              <span :style="{color:m.color}">{{ m.value }}%</span>
            </div>
            <div class="progress-bar"><div :style="{width:m.value+'%', background:m.color}"></div></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { api } from '@/api/modules'
import SceneScoringEntry from '@/components/SceneScoringEntry.vue'

const tabs = ['噪声数据库', '语音识别模型', '性能评估', '综合分析报告']
const activeTab = ref(0)
const evaluating = ref(false)
const evalProgress = ref(0)
const selectedNoise = ref<string|null>(null)
const selectedModel = ref('M-001')
const noises = ref<any[]>([])
const asrModels = ref<any[]>([])

const freqData = [
  { freq: '80Hz', energy: 85 }, { freq: '200Hz', energy: 72 }, { freq: '500Hz', energy: 48 },
  { freq: '1kHz', energy: 38 }, { freq: '2kHz', energy: 55 }, { freq: '4kHz', energy: 62 },
  { freq: '8kHz', energy: 44 }, { freq: '12kHz', energy: 28 },
]
const dbStats = [
  { label: '总样本数', value: '1,900', color: '#06d6a0' }, { label: '平均SNR', value: '11.8 dB', color: '#f77f00' },
  { label: '频率覆盖', value: '50-12000Hz', color: '#00b4d8' }, { label: '录制环境', value: '6类', color: '#7209b7' },
  { label: '总时长', value: '28.4小时', color: '#06d6a0' },
]
const snrSeries = [
  { name: 'Whisper-Aviation', color: '#06d6a0', points: '0,160 50,130 100,100 150,75 200,60 250,50 300,45 350,42' },
  { name: 'AviationASR', color: '#f77f00', points: '0,130 50,110 100,85 150,65 200,55 250,48 300,44 350,41' },
  { name: 'ConformerCTC', color: '#7209b7', points: '0,100 50,85 100,70 150,55 200,48 250,44 300,41 350,39' },
  { name: 'DeepSpeech2', color: '#00b4d8', points: '0,145 50,120 100,95 150,75 200,62 250,54 300,48 350,44' },
]
const evalMetrics = [
  { label: '最终WER', value: '3.8%', sub: '目标: <5%', pass: true },
  { label: '字符错误率(CER)', value: '1.4%', sub: '目标: <2%', pass: true },
  { label: '实时率(RTF)', value: '0.28', sub: '目标: <0.5', pass: true },
  { label: 'SNR=5dB时WER', value: '9.8%', sub: '目标: <10%', pass: true },
]
const reportSections = [
  { title: '1. 噪声环境特性分析', color: '#06d6a0', content: '驾驶舱噪声环境复杂，频率范围覆盖50Hz-12000Hz。起飞阶段发动机噪声SNR仅5dB，为最严峻测试条件。\n分析发现2-4kHz频段噪声能量显著升高，与人声基频存在交叠，对语音识别系统构成挑战。' },
  { title: '2. 语音识别模型性能评估', color: '#00b4d8', content: '测试了4种语音识别模型。WhisperLarge-Aviation表现最优，最终WER为3.8%，SNR=5dB时WER为9.8%，满足航空语音交互<10%的设计约束。' },
  { title: '3. WER性能曲线特征', color: '#f77f00', content: '所有模型WER随SNR改善均呈非线性下降趋势，SNR从5dB到15dB区间改善最显著。建议将驾驶舱SNR设计目标设为≥12dB。' },
  { title: '4. 约束满足评估', color: '#7209b7', content: '语音识别延迟约束（<500ms）：全部通过\n低SNR识别约束：全部通过\n中文指令识别约束：WER<5% ✓\n实时率约束（RTF<0.5）：全部通过' },
  { title: '5. 系统部署建议', color: '#ef233c', content: '① 推荐部署WhisperLarge-Aviation作为主要语音识别引擎\n② 配合AviationASR-LSTM作为低延迟备份引擎\n③ 在驾驶舱安装主动降噪系统\n④ 建立语音指令置信度阈值（建议0.85）' },
]
const reportMetrics = [
  { label: 'WER性能达标率', value: 100, color: '#06d6a0' },
  { label: '低SNR鲁棒性', value: 82, color: '#f77f00' },
  { label: '实时性约束满足', value: 100, color: '#06d6a0' },
  { label: '中文识别精度', value: 96, color: '#00b4d8' },
  { label: '噪声鲁棒性', value: 78, color: '#7209b7' },
]

function levelColor(l: string) {
  const map: Record<string,string> = { '极高':'#ef233c', '高':'#f77f00', '中':'#f7c948', '低':'#06d6a0' }
  return map[l] || '#4a7a9b'
}
function startEval() {
  evaluating.value = true; evalProgress.value = 0
  const iv = setInterval(()=>{ evalProgress.value += 2; if(evalProgress.value>=100){ clearInterval(iv); evaluating.value=false } }, 100)
}

onMounted(async () => {
  const [r1, r2]: any = await Promise.all([api.module4.noises(), api.module4.asrModels()])
  if (r1?.code === 200) noises.value = r1.data
  if (r2?.code === 200) asrModels.value = r2.data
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