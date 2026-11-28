<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #2d0047 0%, #12001e 100%); border-color: #560bad;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(114,9,183,0.15); color:#b48aea; border-color:rgba(114,9,183,0.4)">← 返回主控台</button>
        <div>
          <div style="font-size:11px; color:#7040a0">MODULE 03 · CONSTRAINT MODELING & VERIFICATION</div>
          <div style="font-size:14px; color:#e2e8f0">整体交互约束建模与验证软件工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px" :style="{color: simRunning?'#b48aea':'#4a7a9b'}">
          <span class="dot" style="width:8px;height:8px;border-radius:50%;" :style="{background: simRunning?'#b48aea':'#4a7a9b'}"></span>
          {{ simRunning ? '数字人仿真运行中' : '仿真已暂停' }}
        </div>
        <button class="btn" @click="simRunning=!simRunning" style="background:linear-gradient(135deg,#7209b7,#560bad); color:#fff; border:none">{{ simRunning ? '暂停仿真' : '启动仿真' }}</button>
        <button class="btn" style="background:rgba(114,9,183,0.15); color:#b48aea; border-color:rgba(114,9,183,0.4)">生成报告</button>
        <SceneScoringEntry :project-id="String($route.params.projectId)" />
      </div>
    </div>

    <div class="tabs">
      <div v-for="(t,i) in tabs" :key="t" class="tab" :class="{active:activeTab===i}" @click="activeTab=i" :style="activeTab===i?{background:'linear-gradient(135deg,#2d0047,#1a0030)',color:'#b48aea',borderColor:'rgba(114,9,183,0.3)'}:{}" style="color:#4a2060">{{ t }}</div>
    </div>

    <div class="tab-content">
      <!-- TAB 0: 约束模型加载 -->
      <div v-if="activeTab===0" class="grid-3">
        <div style="display:flex; flex-direction:column; gap:14px">
          <div class="card" style="display:flex; flex-direction:column; gap:12px">
            <div style="display:flex; align-items:center; gap:8px; color:#b48aea; font-size:12px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
              约束模型导入
            </div>
            <div style="border:2px dashed rgba(114,9,183,0.3); border-radius:12px; padding:24px; text-align:center; cursor:pointer; background:rgba(114,9,183,0.05)">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="rgba(114,9,183,0.4)" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
              <div style="font-size:12px; color:#7040a0; margin-top:8px">加载约束模型文件<br><span style="color:#b48aea">支持 .cml .json .xml</span></div>
            </div>
            <div>
              <div style="font-size:11px; color:#4a2060; margin-bottom:6px">约束类型</div>
              <div v-for="t in ['安全约束','时序约束','一致性约束','禁止操作约束','工作负荷约束']" :key="t" style="display:flex; align-items:center; gap:6px; font-size:12px; color:#9060c0; padding:3px 0">
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="#b48aea" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>{{ t }}
              </div>
            </div>
          </div>
          <div class="card" style="flex:1">
            <div style="font-size:12px; color:#b48aea; margin-bottom:10px">总体加载状态</div>
            <div style="display:flex; flex-direction:column; gap:10px">
              <div v-for="m in [{label:'已加载约束集',value:'3/5',color:'#06d6a0'},{label:'总约束规则数',value:'96',color:'#b48aea'},{label:'平均覆盖率',value:'70.2%',color:'#f77f00'}]" :key="m.label" style="text-align:center; padding:10px; border-radius:8px; background:rgba(114,9,183,0.12); border:1px solid rgba(114,9,183,0.2)">
                <div style="font-size:20px; font-weight:700" :style="{color:m.color}">{{ m.value }}</div>
                <div style="font-size:11px; color:#7040a0">{{ m.label }}</div>
              </div>
            </div>
          </div>
        </div>
        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:10px">
          <div style="display:flex; align-items:center; gap:8px; color:#b48aea; font-size:12px">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
            约束模型列表
          </div>
          <div v-for="m in constraintModels" :key="m.id" style="padding:14px; border-radius:10px; background:rgba(30,0,60,0.5); border:1px solid rgba(45,0,71,0.6)">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px">
              <div><span style="font-size:11px; font-family:monospace; color:#7209b7; margin-right:8px">{{ m.id }}</span><span style="font-size:12px; color:#e2e8f0">{{ m.name }}</span></div>
              <div style="display:flex; align-items:center; gap:10px">
                <span style="font-size:11px; color:#4a2060">{{ m.version }}</span>
                <span class="badge" :style="{background: statusColor(m.status)+'18', color: statusColor(m.status)}">{{ m.status }}</span>
              </div>
            </div>
            <div style="display:flex; align-items:center; gap:12px; font-size:12px; color:#7040a0">
              <span>{{ m.rules }} 条规则</span>
              <div v-if="m.coverage>0" style="display:flex; align-items:center; gap:8px; flex:1">
                <span>覆盖率</span>
                <div style="flex:1; height:6px; border-radius:3px; background:rgba(255,255,255,0.08); overflow:hidden">
                  <div style="height:100%; border-radius:3px; background:linear-gradient(90deg,#7209b7,#b48aea)" :style="{width:m.coverage+'%'}"></div>
                </div>
                <span style="color:#b48aea">{{ m.coverage }}%</span>
              </div>
              <button v-if="m.status==='待加载'" class="btn" style="font-size:11px; padding:4px 10px; background:rgba(114,9,183,0.2); color:#b48aea; border-color:rgba(114,9,183,0.4)">加载模型</button>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 1: 数字人任务驱动 -->
      <div v-if="activeTab===1" class="grid-3">
        <div style="grid-column: span 2; display:flex; flex-direction:column; gap:14px">
          <div class="card" style="position:relative; overflow:hidden; min-height:260px">
            <div style="display:flex; align-items:center; gap:8px; color:#b48aea; font-size:12px; margin-bottom:10px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
              数字人驾驶舱仿真视图
              <span v-if="simRunning" class="badge" style="background:rgba(180,138,234,0.15); color:#b48aea; animation:pulse 1s infinite">LIVE</span>
            </div>
            <svg width="100%" height="200" viewBox="0 0 700 200">
              <rect x="0" y="0" width="700" height="200" fill="rgba(10,0,25,0.8)" rx="8"/>
              <rect x="80" y="20" width="160" height="110" fill="rgba(114,9,183,0.15)" stroke="rgba(114,9,183,0.4)" rx="4"/>
              <text x="160" y="40" text-anchor="middle" fill="#b48aea" font-size="10">PFD — 主飞行显示器</text>
              <rect x="90" y="50" width="140" height="70" fill="rgba(20,0,40,0.8)" stroke="rgba(114,9,183,0.3)" rx="2"/>
              <circle cx="160" cy="85" r="22" fill="none" stroke="#b48aea" stroke-width="1"/>
              <line x1="160" y1="63" x2="160" y2="85" stroke="#00b4d8" stroke-width="2"/>
              <line x1="160" y1="85" x2="176" y2="92" stroke="#06d6a0" stroke-width="2"/>

              <rect x="270" y="20" width="160" height="110" fill="rgba(0,100,180,0.12)" stroke="rgba(0,180,216,0.4)" rx="4"/>
              <text x="350" y="40" text-anchor="middle" fill="#00b4d8" font-size="10">ND — 导航显示器</text>
              <circle cx="350" cy="85" r="35" fill="none" stroke="rgba(0,180,216,0.3)" stroke-width="1"/>

              <rect x="460" y="20" width="160" height="110" fill="rgba(6,214,160,0.08)" stroke="rgba(6,214,160,0.3)" rx="4"/>
              <text x="540" y="40" text-anchor="middle" fill="#06d6a0" font-size="10">ECAM — 发动机告警</text>

              <rect x="220" y="145" width="260" height="38" fill="rgba(40,0,80,0.6)" stroke="rgba(114,9,183,0.25)" rx="4"/>
              <text x="350" y="168" text-anchor="middle" fill="#7040a0" font-size="10">模式控制面板 (MCP)</text>

              <g :transform="`translate(${dh.x},${dh.y})`">
                <circle cx="0" cy="-12" r="9" fill="#7209b7" opacity="0.8"/>
                <line x1="0" y1="-4" x2="0" y2="18" stroke="#b48aea" stroke-width="2.5"/>
                <line x1="0" y1="4" x2="-12" y2="12" stroke="#b48aea" stroke-width="2"/>
                <line x1="0" y1="4" x2="12" y2="12" stroke="#b48aea" stroke-width="2"/>
                <line x1="0" y1="18" x2="-8" y2="34" stroke="#b48aea" stroke-width="2"/>
                <line x1="0" y1="18" x2="8" y2="34" stroke="#b48aea" stroke-width="2"/>
                <text x="16" y="-8" fill="#b48aea" font-size="9">机长A</text>
              </g>

              <g transform="translate(580, 110)">
                <circle cx="0" cy="-12" r="9" fill="#00b4d8" opacity="0.8"/>
                <line x1="0" y1="-4" x2="0" y2="18" stroke="#64ccdd" stroke-width="2.5"/>
                <text x="14" y="-8" fill="#64ccdd" font-size="9">副驾B</text>
              </g>
            </svg>
          </div>
          <div class="card" style="flex:1">
            <div style="display:flex; align-items:center; gap:8px; color:#b48aea; font-size:12px; margin-bottom:10px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="2" ry="2"/><rect x="9" y="9" width="6" height="6"/><line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/><line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/><line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="15" x2="23" y2="15"/><line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="15" x2="4" y2="15"/></svg>
              任务执行队列
            </div>
            <div style="display:flex; flex-direction:column; gap:8px">
              <div v-for="task in tasks" :key="task.id" style="display:flex; align-items:center; gap:10px; padding:10px 14px; border-radius:8px; background:rgba(30,0,60,0.4); border:1px solid rgba(45,0,71,0.5)">
                <div style="width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700" :style="{background: task.color+'22', color: task.color, border: '1px solid ' + task.color+'33'}">{{ task.avatar }}</div>
                <div style="flex:1">
                  <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px">
                    <div style="font-size:12px; color:#e2e8f0">{{ task.name }}</div>
                    <div style="display:flex; align-items:center; gap:8px">
                      <span v-if="task.violations>0" style="display:flex; align-items:center; gap:4px; font-size:11px; color:#f77f00">
                        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                        {{ task.violations }}次违规
                      </span>
                      <span class="badge" :style="{background: task.color+'18', color: task.color}">{{ task.phase }}</span>
                    </div>
                  </div>
                  <div v-if="task.progress>0" style="height:6px; border-radius:3px; background:rgba(255,255,255,0.06); overflow:hidden">
                    <div style="height:100%; border-radius:3px; transition:width 0.4s" :style="{width:task.progress+'%', background:task.color}"></div>
                  </div>
                </div>
                <span style="font-size:11px; color:#4a2060">{{ task.progress }}%</span>
              </div>
            </div>
          </div>
        </div>
        <div class="card" style="display:flex; flex-direction:column; gap:10px">
          <div style="display:flex; align-items:center; gap:8px; color:#f77f00; font-size:12px">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
            约束违规记录
          </div>
          <div style="display:flex; flex-direction:column; gap:8px; overflow:auto">
            <div v-for="(v,i) in violations" :key="i" style="padding:12px; border-radius:8px; background:rgba(40,0,0,0.4); border:1px solid rgba(239,35,60,0.2)">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px">
                <span style="font-size:11px; font-family:monospace; color:#4a2060">{{ v.violationTime }}</span>
                <span class="badge" :style="{background: v.severity==='高'?'rgba(239,35,60,0.15)':'rgba(247,127,0,0.15)', color: v.severity==='高'?'#ef233c':'#f77f00'}">{{ v.severity }}</span>
              </div>
              <div style="font-size:12px; color:#b48aea; margin-bottom:2px">{{ v.ruleId }}</div>
              <div style="font-size:11px; color:#7040a0; line-height:1.5">{{ v.description }}</div>
              <div style="font-size:11px; color:#4a2060; margin-top:4px">任务: {{ v.taskId }}</div>
            </div>
          </div>
          <div style="padding:12px; border-radius:8px; background:rgba(114,9,183,0.1); border:1px solid rgba(114,9,183,0.25); margin-top:auto">
            <div style="font-size:12px; color:#b48aea; margin-bottom:8px">违规统计</div>
            <div v-for="m in [{label:'高严重度',value:2,color:'#ef233c'},{label:'中严重度',value:2,color:'#f77f00'},{label:'低严重度',value:0,color:'#06d6a0'}]" :key="m.label" style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px">
              <span style="color:#7040a0">{{ m.label }}</span>
              <span :style="{color:m.color}">{{ m.value }} 次</span>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 2: 实时监控 -->
      <div v-if="activeTab===2" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:grid; grid-template-columns: repeat(4,1fr); gap:12px">
          <div v-for="m in monitorStats" :key="m.label" class="card" style="display:flex; align-items:center; gap:10px">
            <div style="width:40px;height:40px;border-radius:10px;display:flex;align-items:center;justify-content:center" :style="{background: m.color+'18', border: '1px solid ' + m.color+'33'}">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" :stroke="m.color" stroke-width="2"><component :is="m.icon"/></svg>
            </div>
            <div>
              <div style="font-size:20px; font-weight:700" :style="{color:m.color}">{{ m.value }}</div>
              <div style="font-size:12px; color:#7040a0">{{ m.label }}</div>
            </div>
          </div>
        </div>
        <div style="display:grid; grid-template-columns: 1fr 1fr; gap:14px">
          <div class="card">
            <div style="font-size:12px; color:#b48aea; margin-bottom:10px">机组工作负荷实时曲线</div>
            <svg width="100%" height="160" viewBox="0 0 400 160">
              <g stroke="#2d0047" stroke-dasharray="3,3"><line x1="0" y1="130" x2="400" y2="130"/><line x1="0" y1="90" x2="400" y2="90"/><line x1="0" y1="50" x2="400" y2="50"/></g>
              <polyline points="0,100 40,90 80,110 120,85 160,95 200,75 240,80 280,60 320,70 360,55 400,50" fill="none" stroke="#b48aea" stroke-width="2"/>
              <polyline points="0,120 40,115 80,118 120,112 160,110 200,105 240,108 280,100 320,102 360,98 400,95" fill="none" stroke="#06d6a0" stroke-width="1.5" opacity="0.7"/>
            </svg>
          </div>
          <div class="card">
            <div style="font-size:12px; color:#b48aea; margin-bottom:10px">约束满足状态矩阵</div>
            <div style="display:grid; grid-template-columns: repeat(5,1fr); gap:6px">
              <div v-for="i in 30" :key="i" style="height:32px; border-radius:4px; display:flex; align-items:center; justify-content:center; font-size:12px" :style="matrixStyle(i)">
                {{ matrixText(i) }}
              </div>
            </div>
            <div style="display:flex; gap:16px; margin-top:10px; font-size:12px">
              <span style="display:flex; align-items:center; gap:4px; color:#06d6a0"><span style="width:12px;height:12px;border-radius:2px; background:rgba(6,214,160,0.3)"></span>满足</span>
              <span style="display:flex; align-items:center; gap:4px; color:#ef233c"><span style="width:12px;height:12px;border-radius:2px; background:rgba(239,35,60,0.3)"></span>违规</span>
              <span style="display:flex; align-items:center; gap:4px; color:#4a2060"><span style="width:12px;height:12px;border-radius:2px; background:rgba(255,255,255,0.05)"></span>待检</span>
            </div>
          </div>
        </div>
      </div>

      <!-- TAB 3: 综合验证报告 -->
      <div v-if="activeTab===3" class="grid-3">
        <div style="grid-column: span 2; display:flex; flex-direction:column; gap:14px">
          <div class="card">
            <div style="font-size:12px; color:#b48aea; margin-bottom:10px">各飞行阶段约束满足率分析</div>
            <div style="display:flex; align-items:flex-end; gap:20px; padding:10px 0; height:160px">
              <div v-for="d in phaseData" :key="d.scenario" style="flex:1; display:flex; flex-direction:column; align-items:center; gap:6px">
                <div style="width:100%; display:flex; align-items:flex-end; gap:3px; height:120px">
                  <div style="flex:1; border-radius:3px 3px 0 0; background:#7209b7; transition:height 0.5s" :style="{height:d.约束满足+'%'}"></div>
                  <div style="flex:1; border-radius:3px 3px 0 0; background:#06d6a0; transition:height 0.5s" :style="{height:d.覆盖率+'%'}"></div>
                  <div style="flex:1; border-radius:3px 3px 0 0; background:#ef233c; transition:height 0.5s" :style="{height:d.违规次数*8+'%'}"></div>
                </div>
                <span style="font-size:11px; color:#4a2060">{{ d.scenario }}</span>
              </div>
            </div>
          </div>
          <div class="card" style="flex:1">
            <div style="display:flex; align-items:center; gap:8px; color:#b48aea; font-size:12px; margin-bottom:10px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              验证报告摘要
            </div>
            <div style="display:flex; flex-direction:column; gap:10px">
              <div v-for="s in reportSections" :key="s.title" style="padding:12px; border-radius:8px; background:rgba(20,0,40,0.5); border:1px solid rgba(255,255,255,0.06)">
                <div style="font-size:12px; font-weight:600; color:s.color; margin-bottom:4px">{{ s.title }}</div>
                <div style="font-size:12px; color:#9060c0; line-height:1.6; white-space:pre-line">{{ s.content }}</div>
              </div>
            </div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px">
          <div class="card" style="text-align:center">
            <div style="font-size:12px; color:#b48aea; margin-bottom:8px">验证评级</div>
            <div style="font-size:48px; font-weight:700; color:#b48aea">B+</div>
            <div style="font-size:12px; color:#7040a0; margin:4px 0">整体约束符合性</div>
            <div class="progress-bar" style="margin:8px 0"><div style="width:78%; background:linear-gradient(90deg,#7209b7,#b48aea)"></div></div>
            <div style="font-size:11px; color:#4a2060">78/100分</div>
          </div>
          <div v-for="m in reportMetrics" :key="m.label" class="card">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px">
              <span style="color:#7040a0">{{ m.label }}</span>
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
import { ref, onMounted, onUnmounted } from 'vue'
import { api } from '@/api/modules'
import SceneScoringEntry from '@/components/SceneScoringEntry.vue'

const tabs = ['约束模型加载', '数字人任务驱动', '实时监控', '综合验证报告']
const activeTab = ref(0)
const simRunning = ref(true)
const constraintModels = ref<any[]>([])
const tasks = ref<any[]>([])
const violations = ref<any[]>([])
const dh = ref({x: 80, y: 60})

const monitorStats = [
  { label: '当前工作负荷', value: '62%', color: '#b48aea', icon: 'activity' },
  { label: '约束满足率', value: '91.4%', color: '#06d6a0', icon: 'check' },
  { label: '本次违规', value: '4', color: '#f77f00', icon: 'alert' },
  { label: '监控时长', value: '12m 30s', color: '#00b4d8', icon: 'clock' },
]
const phaseData = [
  { scenario: '起飞', 约束满足: 95, 覆盖率: 94, 违规次数: 1 },
  { scenario: '爬升', 约束满足: 98, 覆盖率: 91, 违规次数: 0 },
  { scenario: '巡航', 约束满足: 92, 覆盖率: 88, 违规次数: 2 },
  { scenario: '下降', 约束满足: 89, 覆盖率: 96, 违规次数: 3 },
  { scenario: '进近', 约束满足: 85, 覆盖率: 100, 违规次数: 4 },
  { scenario: '着陆', 约束满足: 93, 覆盖率: 97, 违规次数: 1 },
]
const reportSections = [
  { title: '验证范围', color: '#b48aea', content: '覆盖6个飞行阶段，执行5类数字人任务，加载3个约束模型（96条规则），总仿真时长4.2小时。' },
  { title: '约束满足情况', color: '#06d6a0', content: '总体约束满足率92.0%，进近阶段满足率最低（85%），巡航阶段出现2次违规。' },
  { title: '关键违规分析', color: '#ef233c', content: '4次违规中高严重度2次：\n① 语音确认超时导致自动驾驶指令悬空\n② 进近阶段发出非必要语音指令' },
  { title: '改进建议', color: '#f77f00', content: '① 优化语音确认超时阈值\n② 进近阶段实施自动静默锁定\n③ 增加约束CM-005验证\n④ 扩大数字人任务覆盖' },
]
const reportMetrics = [
  { label: '约束满足率', value: 92, color: '#b48aea' },
  { label: '场景覆盖率', value: 87, color: '#06d6a0' },
  { label: '无违规任务比', value: 60, color: '#f77f00' },
  { label: '数字人轨迹正确率', value: 94, color: '#00b4d8' },
]

function statusColor(s: string) {
  if (s==='已加载') return '#06d6a0'
  if (s==='加载中') return '#f77f00'
  return '#4a7a9b'
}
function matrixStyle(i: number) {
  const v = [3,8,14,21].includes(i-1)
  const p = i>22
  return {
    background: p?'rgba(255,255,255,0.05)':v?'rgba(239,35,60,0.2)':'rgba(6,214,160,0.15)',
    border: `1px solid ${p?'rgba(255,255,255,0.08)':v?'rgba(239,35,60,0.4)':'rgba(6,214,160,0.3)'}`,
    color: p?'#2a1060':v?'#ef233c':'#06d6a0'
  }
}
function matrixText(i: number) {
  const v = [3,8,14,21].includes(i-1)
  const p = i>22
  return p?'—':v?'✗':'✓'
}

let timer: any
onMounted(async () => {
  const [r1, r2, r3]: any = await Promise.all([api.module3.models(), api.module3.tasks(), api.module3.violations()])
  if (r1?.code === 200) constraintModels.value = r1.data
  if (r2?.code === 200) tasks.value = r2.data
  if (r3?.code === 200) violations.value = r3.data
  timer = setInterval(()=>{
    if(simRunning.value) dh.value = { x: 50+Math.random()*40, y: 40+Math.random()*30 }
  }, 2500)
})
onUnmounted(()=> clearInterval(timer))
</script>

<style scoped>
.module { display: flex; flex-direction: column; gap: 14px; }
.mod-header { display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; border-radius: 12px; border: 1px solid; }
.mod-header-left { display: flex; align-items: center; gap: 12px; }
.mod-header-right { display: flex; align-items: center; gap: 10px; }
.tab-content { flex: 1; overflow: auto; }
.grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
</style>