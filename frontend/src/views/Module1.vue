<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #003d5c 0%, #001a2c 100%); border-color: #0077b6;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(0,180,216,0.12); color:#00b4d8; border-color:rgba(0,180,216,0.3)">
          ← 返回主控台
        </button>
        <div>
          <div style="font-size:11px; color:#64a8d1">MODULE 01 MULTIMODAL INTERACTION LOGIC MODELING</div>
          <div style="font-size:14px; color:#e2e8f0">多模态交互逻辑建模与验证软件工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#06d6a0">
          <span style="width:8px;height:8px;border-radius:50%;background:#06d6a0;box-shadow:0 0 6px #06d6a0"></span>
          引擎就绪
        </div>
        <button class="btn" style="background:linear-gradient(135deg,#00b4d8,#0077b6); color:#fff; border:none">
          {{ simRunning ? '仿真运行中 ' + progress + '%' : '启动仿真' }}
        </button>
        <button class="btn" style="background:rgba(0,180,216,0.12); color:#00b4d8; border-color:rgba(0,180,216,0.3)">
          导出报告
        </button>
        <SceneScoringEntry :project-id="String($route.params.projectId)" />
      </div>
    </div>
    <div class="tabs">
      <div v-for="(t,i) in tabs" :key="t" class="tab" :class="{active:activeTab===i}" @click="activeTab=i">{{ t }}</div>
    </div>

    <div class="tab-content">
      <!-- TAB 0: 任务场景导入 -->
      <div v-if="activeTab===0" class="grid-3">
        <div class="card" style="display:flex; flex-direction:column; gap:12px">
          <div style="display:flex; align-items:center; gap:8px; color:#00b4d8; font-size:12px">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
            导入飞行任务场景
          </div>
          <!-- 文件上传区域 -->
          <div
            class="file-drop-zone"
            :class="{
              'drag-over': dragOver,
              'error': importError,
              'success': importSuccess
            }"
            @click="triggerFileSelect"
            @dragover.prevent="dragOver = true"
            @dragleave.prevent="dragOver = false"
            @drop.prevent="handleDrop"
            style="border:2px dashed rgba(0,180,216,0.3); border-radius:12px; padding:32px 16px; text-align:center; background:rgba(0,180,216,0.04); cursor:pointer; transition:all 0.2s"
          >
            <!-- 隐藏的文件输入框 -->
            <input
              ref="fileInputRef"
              type="file"
              accept=".xlsx,.xls,.csv"
              style="display:none"
              @change="handleFileSelect"
            />

            <!-- 上传图标和文字 -->
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" :stroke="dragOver ? '#00b4d8' : 'rgba(0,180,216,0.4)'" stroke-width="2">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
              <polyline points="17 8 12 3 7 8"/>
              <line x1="12" y1="3" x2="12" y2="15"/>
            </svg>
            <div style="font-size:12px; color:#4a7a9b; margin-top:8px">
              <template v-if="dragOver">
                松开鼠标导入文件
              </template>
              <template v-else>
                拖拽文件至此处<br>
                <span style="color:#00b4d8">或点击选择文件</span>
              </template>
            </div>
            <div style="font-size:11px; color:#2d5a78; margin-top:4px">支持 .xlsx .csv 格式</div>

            <!-- 当前文件显示 -->
            <div v-if="currentFileName" style="margin-top:12px; padding:8px; background:rgba(0,180,216,0.1); border-radius:6px">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#06d6a0" stroke-width="2" style="vertical-align:middle; margin-right:4px">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
              <span style="color:#7aadcc; font-size:12px">{{ currentFileName }}</span>
              <button
                v-if="!importing"
                @click.stop="clearFile"
                style="margin-left:8px; background:none; border:none; color:#ef233c; cursor:pointer; font-size:12px; padding:0"
              >
                ×
              </button>
            </div>

            <!-- 导入进度 -->
            <div v-if="importing" style="margin-top:12px; color:#00b4d8; font-size:12px">
              正在导入...
            </div>

            <!-- 错误提示 -->
            <div v-if="importError" style="margin-top:12px; padding:8px; background:rgba(239,35,60,0.15); border:1px solid rgba(239,35,60,0.3); border-radius:6px; color:#ef233c; font-size:12px; max-height:120px; overflow:auto">
              <div style="display:flex; align-items:center; gap:4px; margin-bottom:4px">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <circle cx="12" cy="12" r="10"/>
                  <line x1="12" y1="8" x2="12" y2="12"/>
                  <line x1="12" y1="16" x2="12.01" y2="16"/>
                </svg>
                导入失败
              </div>
              {{ importError }}
            </div>

            <!-- 成功提示 -->
            <div v-if="importSuccess" style="margin-top:12px; padding:10px; background:rgba(6,214,160,0.15); border:1px solid rgba(6,214,160,0.3); border-radius:6px; color:#06d6a0; font-size:12px">
              <div style="display:flex; align-items:center; gap:4px; margin-bottom:4px">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <polyline points="20 6 9 17 4 12"/>
                </svg>
                导入成功
              </div>
              <div>成功导入 {{ importSummary?.validRows || 0 }} 条记录</div>
              <div v-if="importSummary && importSummary.invalidRows && importSummary.invalidRows > 0" style="color:#f77f00; margin-top:2px">
                跳过 {{ importSummary.invalidRows }} 条无效记录
              </div>
            </div>

            <!-- 警告信息 -->
            <div v-if="importWarnings && importWarnings.length > 0" style="margin-top:8px; padding:8px; background:rgba(247,127,0,0.1); border:1px solid rgba(247,127,0,0.3); border-radius:6px; color:#f77f00; font-size:11px; max-height:100px; overflow:auto">
              <div style="display:flex; align-items:center; gap:4px; margin-bottom:4px; font-weight:600">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
                  <line x1="12" y1="9" x2="12" y2="13"/>
                  <line x1="12" y1="17" x2="12.01" y2="17"/>
                </svg>
                格式提示 ({{ importWarnings.length }})
              </div>
              <div v-for="(w, i) in importWarnings.slice(0, 5)" :key="i" style="padding-left:18px; position:relative; margin-bottom:2px">
                <span style="position:absolute; left:0; color:#f77f00">•</span>
                {{ w }}
              </div>
              <div v-if="importWarnings.length > 5" style="margin-top:4px; color:#4a7a9b">
                ... 还有 {{ importWarnings.length - 5 }} 条警告
              </div>
            </div>
          </div>

          <!-- 格式说明按钮 -->
          <div style="display:flex; justify-content:center; gap:8px; margin-top:4px">
            <button
              @click="showFormatHelp = !showFormatHelp"
              class="btn"
              style="background:rgba(0,180,216,0.12); color:#00b4d8; border-color:rgba(0,180,216,0.3); font-size:11px; padding:4px 10px"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle; margin-right:4px">
                <circle cx="12" cy="12" r="10"/>
                <line x1="12" y1="16" x2="12" y2="12"/>
                <line x1="12" y1="8" x2="12.01" y2="8"/>
              </svg>
              {{ showFormatHelp ? '隐藏' : '查看' }}格式说明
            </button>
            <button
              @click="downloadTemplate"
              class="btn"
              style="background:rgba(6,214,160,0.12); color:#06d6a0; border-color:rgba(6,214,160,0.3); font-size:11px; padding:4px 10px"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle; margin-right:4px">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
                <polyline points="7 10 12 15 17 10"/>
                <line x1="12" y1="15" x2="12" y2="3"/>
              </svg>
              下载模板
            </button>
          </div>

          <!-- 格式说明面板 -->
          <div v-if="showFormatHelp" class="card" style="background:rgba(0,40,70,0.3); border-color:rgba(0,180,216,0.2); margin-top:8px">
            <div style="font-size:12px; color:#4a7a9b; margin-bottom:8px">文件格式要求</div>
            <div style="font-size:11px; color:#7aadcc; line-height:1.7">
              <div style="margin-bottom:6px"><span style="color:#00b4d8">支持格式：</span>.xlsx / .xls (Excel) 或 .csv (逗号分隔)</div>
              <div style="margin-bottom:6px"><span style="color:#00b4d8">必需列：</span>场景类别、编号、细分场景、飞行阶段、飞行环境、飞机状态、涉及机组方、参与方、交互指令、语音交互指令响应时间 (s)、语音交互准确率 (%)、触控交互响应时间 (s)、触控交互准确率 (%)、视觉交互响应时间 (s)、视觉交互准确率 (%)</div>
              <div style="margin-bottom:6px"><span style="color:#00b4d8">飞行阶段有效值：</span>航前、推出、滑行、起飞、爬升、巡航、下降、进近、着陆、复飞、航后（支持组合值如"推出/牵引"）</div>
              <div style="margin-bottom:6px"><span style="color:#00b4d8">飞行环境有效值：</span>正常、异常、紧急</div>
              <div style="margin-bottom:6px"><span style="color:#00b4d8">涉及机组方有效值：</span>是、否</div>
              <div><span style="color:#00b4d8">数值字段：</span>响应时间应为数字 (秒)，准确率应为数字 (百分比)</div>
            </div>
          </div>

          <div>
            <div style="font-size:12px; color:#4a7a9b; margin-bottom:6px">适用场景来源</div>
            <div v-for="t in ['智能辅助飞行运行场景表 (XLSX)','结构化场景数据 (CSV)','交互指令对照表 (CSV)']" :key="t" style="display:flex; align-items:center; gap:6px; font-size:12px; color:#7aadcc; padding:3px 0">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#06d6a0" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
              {{ t }}
            </div>
          </div>
        </div>

        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:12px; overflow:hidden">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px">
            <div style="display:flex; align-items:center; gap:8px; color:#00b4d8; font-size:12px">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
              智能辅助飞行运行场景表 ({{ scenarios.length }} 条记录)
            </div>
            <div style="display:flex; gap:8px; align-items:center">
              <button
                v-if="scenarios.length > 0"
                @click="clearAllScenarios"
                class="btn"
                style="background:rgba(239,35,60,0.15); color:#ef233c; border-color:rgba(239,35,60,0.3); font-size:11px; padding:4px 10px"
              >
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle; margin-right:4px">
                  <polyline points="3 6 5 6 21 6"/>
                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                </svg>
                清空数据
              </button>
              <span style="font-size:11px; color:#4a7a9b">点击行查看/编辑详情</span>
              <span class="badge" style="background:rgba(6,214,160,0.1); color:#06d6a0">{{ scenarios.length }} 个场景</span>
            </div>
          </div>
          <div class="table-scroll">
            <table class="scenario-table">
              <thead>
                <tr>
                  <th class="col-fixed">#</th><th>场景类别</th><th>编号</th><th>细分场景</th><th>飞行阶段</th>
                  <th>飞行环境</th><th>飞机状态</th><th>涉及机组方</th><th>参与方</th><th class="col-wide">交互指令</th>
                  <th>语音交互指令响应(s)</th><th>语音交互准确率</th><th>触控交互响应(s)</th><th>触控交互准确率</th><th>视觉交互响应(s)</th><th>视觉交互准确率</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in scenarios" :key="s.id" @click="selectScenario(s)" :class="{ selected: selectedScenario?.id === s.id }">
                  <td class="col-fixed" style="color:#00b4d8; font-weight:600">{{ s.id }}</td>
                  <td>{{ s.category }}</td>
                  <td><code style="font-size:11px; background:rgba(255,255,255,0.04); padding:2px 6px; border-radius:3px">{{ s.code }}</code></td>
                  <td>{{ s.subScenario }}</td>
                  <td><span class="cell-tag">{{ s.flightPhase }}</span></td>
                  <td>{{ s.flightEnv }}</td>
                  <td>{{ s.aircraftStatus }}</td>
                  <td>{{ s.crewInvolved }}</td>
                  <td>{{ s.relatedParticipants }}</td>
                  <td class="col-wide text-ellipsis">{{ s.interactionCommands }}</td>
                  <td style="text-align:right">{{ s.cmdResponseTime }}</td>
                  <td style="text-align:right">{{ s.cmdAccuracy }}%</td>
                  <td style="text-align:right">{{ s.touchResponseTime }}</td>
                  <td style="text-align:right">{{ s.touchAccuracy }}%</td>
                  <td style="text-align:right">{{ s.perceptionResponseTime }}</td>
                  <td style="text-align:right">{{ s.perceptionAccuracy }}%</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:10px; margin-top:4px">
            <div v-for="m in tableMetrics" :key="m.label" style="text-align:center; padding:10px; border-radius:8px; background:rgba(0,100,180,0.15); border:1px solid rgba(0,180,216,0.2)">
              <div style="font-size:18px; font-weight:700; color:#00b4d8">{{ m.value }}</div>
              <div style="font-size:12px; color:#e2e8f0">{{ m.label }}</div>
              <div style="font-size:11px; color:#4a7a9b">{{ m.sub }}</div>
            </div>
          </div>
        </div>

        <div v-if="selectedScenario" class="edit-panel-overlay" @click.self="closeEdit">
          <div class="edit-panel">
            <div class="edit-panel-header">
              <h3>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                编辑场景 #{{ selectedScenario.id }} — {{ selectedScenario.code }}
              </h3>
              <div style="display:flex; gap:8px">
                <button class="btn" style="background:rgba(6,214,160,0.12); color:#06d6a0; border-color:rgba(6,214,160,0.3)" @click="saveEdit" :disabled="saving">{{ saving ? '保存中...' : '保存修改' }}</button>
                <button class="btn" @click="closeEdit">关闭</button>
              </div>
            </div>
            <div class="edit-panel-body">
              <div class="form-grid-edit">
                <label><span>场景类别</span><input v-model="editForm.category" /></label>
                <label><span>编号</span><input v-model="editForm.code" /></label>
                <label><span>细分场景</span><input v-model="editForm.subScenario" /></label>
                <label><span>飞行阶段</span><select v-model="editForm.flightPhase"><option value="">请选择</option><option>航前</option><option>推出</option><option>滑行</option><option>起飞</option><option>爬升</option><option>巡航</option><option>下降</option><option>进近</option><option>着陆</option><option>复飞</option><option>航后</option></select></label>
                <label><span>飞行环境</span><select v-model="editForm.flightEnv"><option value="">请选择</option><option>正常</option><option>异常</option><option>紧急</option></select></label>
                <label><span>飞机状态</span><input v-model="editForm.aircraftStatus" /></label>
                <label><span>涉及飞行机组方</span><select v-model="editForm.crewInvolved"><option value="">请选择</option><option>是</option><option>否</option></select></label>
                <label><span>参与方</span><input v-model="editForm.relatedParticipants" /></label>
                <label><span>涉及飞机系统</span><input v-model="editForm.aircraftSystems" /></label>
                <label class="full"><span>场景描述</span><textarea v-model="editForm.scenarioDesc" rows="3"></textarea></label>
                <label class="full"><span>场景要素</span><textarea v-model="editForm.scenarioElements" rows="3"></textarea></label>
                <label class="full"><span>交互活动</span><textarea v-model="editForm.interactionActivities" rows="3"></textarea></label>
                <label class="full"><span>交互约束</span><textarea v-model="editForm.interactionConstraints" rows="3"></textarea></label>
                <label class="full"><span>交互指令</span><textarea v-model="editForm.interactionCommands" rows="2"></textarea></label>
                <label><span>语音交互指令响应时间(s)</span><input v-model.number="editForm.cmdResponseTime" type="number" step="0.001" /></label>
                <label><span>语音交互准确率(%)</span><input v-model.number="editForm.cmdAccuracy" type="number" /></label>
                <label><span>触控交互响应时间(s)</span><input v-model.number="editForm.touchResponseTime" type="number" step="0.001" /></label>
                <label><span>触控交互准确率(%)</span><input v-model.number="editForm.touchAccuracy" type="number" /></label>
                <label><span>视觉交互响应时间(s)</span><input v-model.number="editForm.perceptionResponseTime" type="number" step="0.001" /></label>
                <label><span>视觉交互准确率(%)</span><input v-model.number="editForm.perceptionAccuracy" type="number" /></label>
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- TAB 1: 交互指令映射 -->
      <div v-if="activeTab===1" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap">
          <div style="font-size:12px; color:#00b4d8; display:flex; align-items:center; gap:8px">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
            飞行运行场景列表 — 交互指令到多模态表示的映射关系
          </div>
          <div style="display:flex; gap:8px">
            <span style="font-size:11px; color:#4a7a9b">共 {{ commandMappings.length }} 条映射</span>
            <span class="badge" style="background:rgba(0,180,216,0.15); color:#00b4d8">语音 {{ commandMappings.filter(m=>m.primaryModal==='语音').length }}</span>
            <span class="badge" style="background:rgba(114,9,183,0.15); color:#b48aea">触控 {{ commandMappings.filter(m=>m.primaryModal==='触控').length }}</span>
            <span class="badge" style="background:rgba(6,214,160,0.15); color:#06d6a0">视觉 {{ commandMappings.filter(m=>m.primaryModal==='感知').length }}</span>
          </div>
        </div>
        <div class="card" style="overflow-x:auto">
          <table class="data-table" style="font-size:12px">
            <thead>
              <tr>
                <th>指令编号</th>
                <th style="min-width:240px">交互指令</th>
                <th>飞行阶段</th>
                <th style="min-width:200px">语音交互表示</th>
                <th style="min-width:120px">语音交互动作</th>
                <th style="min-width:120px">语音交互结果</th>
                <th style="min-width:200px">触控交互表示</th>
                <th style="min-width:120px">触控交互动作</th>
                <th style="min-width:120px">触控交互结果</th>
                <th style="min-width:200px">视觉交互表示</th>
                <th style="min-width:120px">视觉交互动作</th>
                <th style="min-width:120px">视觉交互结果</th>
                <th>主模态</th>
                <th>备用模态</th>
                <th>适用条件</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in commandMappings" :key="m.id" @click="selectedCmd = selectedCmd===m.id ? null : m.id" :class="{ active: selectedCmd===m.id }" style="cursor:pointer">
                <td style="color:#00b4d8; font-weight:600; font-family:monospace; white-space:nowrap">{{ m.commandId }}</td>
                <td style="color:#cc9955">{{ m.interactionCommand }}</td>
                <td><span class="cell-tag">{{ m.flightPhase }}</span></td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.voiceRepresentation }}</td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.voiceInteractionAction }}</td>
                <td style="color:#06d6a0; font-size:11px; line-height:1.5; white-space:nowrap">{{ m.voiceInteractionResult }}</td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.touchRepresentation }}</td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.touchInteractionAction }}</td>
                <td style="color:#06d6a0; font-size:11px; line-height:1.5; white-space:nowrap">{{ m.touchInteractionResult }}</td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.perceptionRepresentation }}</td>
                <td style="color:#7aadcc; font-size:11px; line-height:1.5">{{ m.perceptionInteractionAction }}</td>
                <td style="color:#06d6a0; font-size:11px; line-height:1.5; white-space:nowrap">{{ m.perceptionInteractionResult }}</td>
                <td><span class="modality-tag" :style="modalityStyle(m.primaryModal)">{{ m.primaryModal }}</span></td>
                <td><span class="modality-tag" :style="modalityStyle(m.fallbackModal)">{{ m.fallbackModal }}</span></td>
                <td style="color:#4a7a9b; font-size:11px">{{ m.applicableCondition }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="selectedCmd" class="card" style="border-color:rgba(0,180,216,0.3); background:rgba(0,180,216,0.06)">
          <div style="font-size:12px; color:#00b4d8; margin-bottom:8px; display:flex; align-items:center; gap:6px">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>
            映射详情: {{ commandMappings.find(c=>c.id===selectedCmd)?.commandId }}
          </div>
          <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:12px">
            <div style="padding:10px; border-radius:8px; background:rgba(0,180,216,0.08); border:1px solid rgba(0,180,216,0.2)">
              <div style="font-size:11px; color:#00b4d8; margin-bottom:6px; display:flex; align-items:center; gap:4px">
                <span style="width:8px;height:8px;border-radius:50%;background:#00b4d8"></span>语音模态
              </div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">表示：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.voiceRepresentation }}</div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">动作：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.voiceInteractionAction }}</div>
              <div style="font-size:11px; color:#06d6a0; line-height:1.6; white-space:nowrap"><span style="color:#4a7a9b">结果：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.voiceInteractionResult }}</div>
            </div>
            <div style="padding:10px; border-radius:8px; background:rgba(114,9,183,0.08); border:1px solid rgba(114,9,183,0.2)">
              <div style="font-size:11px; color:#b48aea; margin-bottom:6px; display:flex; align-items:center; gap:4px">
                <span style="width:8px;height:8px;border-radius:50%;background:#b48aea"></span>触控模态
              </div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">表示：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.touchRepresentation }}</div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">动作：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.touchInteractionAction }}</div>
              <div style="font-size:11px; color:#06d6a0; line-height:1.6; white-space:nowrap"><span style="color:#4a7a9b">结果：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.touchInteractionResult }}</div>
            </div>
            <div style="padding:10px; border-radius:8px; background:rgba(6,214,160,0.08); border:1px solid rgba(6,214,160,0.2)">
              <div style="font-size:11px; color:#06d6a0; margin-bottom:6px; display:flex; align-items:center; gap:4px">
                <span style="width:8px;height:8px;border-radius:50%;background:#06d6a0"></span>视觉交互模态
              </div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">表示：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.perceptionRepresentation }}</div>
              <div style="font-size:11px; color:#7aadcc; line-height:1.6; margin-bottom:4px"><span style="color:#4a7a9b">动作：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.perceptionInteractionAction }}</div>
              <div style="font-size:11px; color:#06d6a0; line-height:1.6; white-space:nowrap"><span style="color:#4a7a9b">结果：</span>{{ commandMappings.find(c=>c.id===selectedCmd)?.perceptionInteractionResult }}</div>
            </div>
          </div>
        </div>
        <div class="card" style="background:rgba(0,30,50,0.5); border:1px solid rgba(255,255,255,0.06)">
          <div style="font-size:12px; color:#00b4d8; margin-bottom:10px; display:flex; align-items:center; gap:6px">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>
            交互指令映射设计原则（参考人机功能分配要求）
          </div>
          <div style="display:grid; grid-template-columns: repeat(3,1fr); gap:12px; font-size:12px">
            <div style="padding:10px; border-radius:8px; background:rgba(0,180,216,0.08); border:1px solid rgba(0,180,216,0.15)">
              <div style="color:#00b4d8; font-weight:600; margin-bottom:6px">语音模态主导场景</div>
              <div style="color:#7aadcc; line-height:1.6">
                地面通讯场景：维修人员/乘务组语音交互<br>
                紧急情况：语音告警/复飞呼叫<br>
                ATC通信：起飞许可/进近指令<br>
                参考：人在环主导，语音为最直接通信方式
              </div>
            </div>
            <div style="padding:10px; border-radius:8px; background:rgba(114,9,183,0.08); border:1px solid rgba(114,9,183,0.15)">
              <div style="color:#b48aea; font-weight:600; margin-bottom:6px">触控模态主导场景</div>
              <div style="color:#7aadcc; line-height:1.6">
                航前检查：触控检查单逐项确认<br>
                系统管理：FMS/MCDU输入操作<br>
                巡航管理：航路/高度调整<br>
                参考：单机组高效操作，触控具有审阅性和可追溯性
              </div>
            </div>
            <div style="padding:10px; border-radius:8px; background:rgba(6,214,160,0.08); border:1px solid rgba(6,214,160,0.15)">
              <div style="color:#06d6a0; font-weight:600; margin-bottom:6px">视觉交互增强场景</div>
              <div style="color:#7aadcc; line-height:1.6">
                状态监测：传感器自动上报系统状态<br>
                飞行安全：近地告警/防碰撞视觉交互<br>
                环境视觉交互：舱压/温度自动监测<br>
                参考：机辅助人，自动监测减少机组工作负荷
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- TAB 2: 多模态交互逻辑建模 -->
      <div v-if="activeTab===2" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div style="display:flex; align-items:center; gap:8px; color:#00b4d8; font-size:12px">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>
            多模态交互逻辑模型 — 不同飞行场景下的模态分配与人机功能角色
          </div>
          <div style="display:flex; gap:12px">
            <div v-for="(c,i) in ['语音交互（主）','触控交互（主）','视觉交互（增强）']" :key="c" style="display:flex; align-items:center; gap:4px; font-size:11px; color:#7aadcc">
              <div style="width:12px;height:3px;border-radius:2px" :style="{background:['#00b4d8','#7209b7','#06d6a0'][i]}"></div>{{ c }}
            </div>
          </div>
        </div>

        <div style="display:grid; grid-template-columns: repeat(2,1fr); gap:14px">
          <div class="card" style="overflow-x:auto">
            <div style="font-size:12px; color:#00b4d8; margin-bottom:10px">飞行阶段 — 模态主导关系矩阵</div>
            <table class="data-table" style="font-size:12px">
              <thead>
                <tr>
                  <th>飞行阶段</th>
                  <th>语音交互模态角色</th>
                  <th>触控交互模态角色</th>
                  <th>视觉交互模态角色</th>
                  <th>统一指令</th>
                  <th>人机功能分配</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="l in interactionLogics" :key="l.id" @click="selectedLogic = selectedLogic===l.id ? null : l.id" :class="{ active: selectedLogic===l.id }" style="cursor:pointer">
                  <td><span class="cell-tag">{{ l.flightPhase }}</span></td>
                  <td style="color:#00b4d8; font-size:11px; max-width:180px">{{ l.voiceLogic }}</td>
                  <td style="color:#b48aea; font-size:11px; max-width:180px">{{ l.touchLogic }}</td>
                  <td style="color:#06d6a0; font-size:11px; max-width:180px">{{ l.perceptionLogic }}</td>
                  <td style="color:#cc9955; font-size:11px; max-width:200px">{{ l.unifiedCommand }}</td>
                  <td><span class="badge" :style="{color: roleColor(l.humanMachineRole), background: roleBg(l.humanMachineRole)}">{{ l.humanMachineRole }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="card" style="display:flex; flex-direction:column; gap:10px">
            <div v-if="selectedLogic" style="display:flex; flex-direction:column; gap:10px">
              <div style="font-size:12px; color:#00b4d8; display:flex; align-items:center; gap:6px">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>
                逻辑详情: {{ interactionLogics.find(l=>l.id===selectedLogic)?.flightPhase }}
              </div>
              <div v-for="item in logicDetail(selectedLogic)" :key="item.label" style="padding:10px; border-radius:8px" :style="{background: item.bg, border: '1px solid ' + item.border}">
                <div style="font-size:11px; margin-bottom:4px; display:flex; align-items:center; gap:4px" :style="{color: item.color}">
                  <span style="width:8px;height:8px;border-radius:50%" :style="{background: item.color}"></span>{{ item.label }}
                </div>
                <div style="font-size:12px; color:#7aadcc; line-height:1.6">{{ item.content }}</div>
              </div>
              <div style="padding:10px; border-radius:8px; background:rgba(255,255,255,0.04); border:1px solid rgba(255,255,255,0.08)">
                <div style="font-size:11px; color:#4a7a9b; margin-bottom:4px">人机功能分配角色</div>
                <div style="font-size:12px; color:#e2e8f0; font-weight:600">{{ interactionLogics.find(l=>l.id===selectedLogic)?.humanMachineRole }}</div>
                <div style="font-size:11px; color:#7aadcc; margin-top:4px; line-height:1.5">{{ roleExplain(interactionLogics.find(l=>l.id===selectedLogic)?.humanMachineRole) }}</div>
              </div>
            </div>
            <div v-else style="flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; color:#4a7a9b; font-size:12px; gap:8px; min-height:200px">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.3"><line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>
              点击左侧逻辑条目 查看模态分配与人机功能分配详情
            </div>
          </div>
        </div>

        <div class="card">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="font-size:12px; color:#00b4d8">多模态交互状态机逻辑模型</div>
            <div style="font-size:11px; color:#4a7a9b">语音交互(蓝) 触控交互(紫) 视觉交互(绿)</div>
          </div>
          <svg width="100%" height="220" viewBox="0 0 860 220">
            <defs>
              <marker v-for="i in 11" :key="i" :id="'a'+i" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="rgba(0,180,216,0.5)"/></marker>
            </defs>
            <line v-for="(e,i) in edges" :key="i" :x1="nodeCenter(e.from).x" :y1="nodeCenter(e.from).y" :x2="nodeCenter(e.to).x" :y2="nodeCenter(e.to).y" stroke="rgba(0,180,216,0.3)" stroke-width="1.5" :marker-end="'url(#a'+i+')'" :stroke-dasharray="i%2===0?'none':'4,3'"/>
            <g v-for="n in stateNodes" :key="n.id">
              <rect :x="n.x" :y="n.y" width="84" height="36" rx="8" :fill="n.active?'rgba(0,180,216,0.15)':'rgba(0,40,70,0.8)'" :stroke="n.active?'#00b4d8':'rgba(0,180,216,0.3)'" :stroke-width="n.active?1.5:1"/>
              <text :x="n.x+42" :y="n.y+22" text-anchor="middle" :fill="n.active?'#00b4d8':'#7aadcc'" font-size="12">{{ n.label }}</text>
              <circle v-if="n.active" :cx="n.x+74" :cy="n.y+8" r="4" fill="#06d6a0"><animate attributeName="opacity" values="1;0.3;1" dur="1.5s" repeatCount="indefinite"/></circle>
            </g>
          </svg>
        </div>
      </div>
      <!-- TAB 3: 人机功能分配方案 -->
      <div v-if="activeTab===3" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div style="font-size:12px; color:#00b4d8; display:flex; align-items:center; gap:8px">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
            人机功能分配方案 — 各飞行阶段机组与智能系统的职责划分
          </div>
          <div style="display:flex; gap:8px">
            <span class="badge" style="background:rgba(0,180,216,0.15); color:#00b4d8">单人巡航 (SPO) 模式</span>
            <span class="badge" style="background:rgba(114,9,183,0.15); color:#b48aea">参考 A24C23</span>
          </div>
        </div>

        <div class="card" style="overflow-x:auto">
          <div style="font-size:12px; color:#00b4d8; margin-bottom:10px">飞行阶段 — 人机功能分配矩阵</div>
          <table class="data-table" style="font-size:12px">
            <thead>
              <tr>
                <th style="min-width:80px">飞行阶段</th>
                <th style="min-width:120px">核心任务</th>
                <th style="min-width:180px">机组职责（人）</th>
                <th style="min-width:180px">系统职责（机）</th>
                <th style="min-width:120px">交互模态</th>
                <th style="min-width:90px">角色定位</th>
                <th style="min-width:80px">安全等级</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in hmiAllocations" :key="row.phase">
                <td><span class="cell-tag">{{ row.phase }}</span></td>
                <td style="color:#cc9955; font-size:11px">{{ row.coreTask }}</td>
                <td style="color:#00b4d8; font-size:11px; line-height:1.5">{{ row.humanRole }}</td>
                <td style="color:#b48aea; font-size:11px; line-height:1.5">{{ row.systemRole }}</td>
                <td>
                  <div style="display:flex; flex-wrap:wrap; gap:3px">
                    <span v-for="m in row.modalities" :key="m" class="modality-tag" :style="modalityStyle(m)">{{ m }}</span>
                  </div>
                </td>
                <td>
                  <span class="badge" :style="{background: roleBg(row.hmiRole), color: roleColor(row.hmiRole)}">{{ row.hmiRole }}</span>
                </td>
                <td>
                  <span class="badge" :style="{background: row.safetyLevel==='高'?'rgba(239,35,60,0.15)':'rgba(6,214,160,0.15)', color: row.safetyLevel==='高'?'#ef233c':'#06d6a0'}">{{ row.safetyLevel }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="card" style="background:rgba(0,30,50,0.5); border:1px solid rgba(255,255,255,0.06)">
          <div style="font-size:12px; color:#00b4d8; margin-bottom:10px">人机功能分配原则说明</div>
          <div style="display:grid; grid-template-columns: repeat(2,1fr); gap:12px">
            <div style="padding:12px; border-radius:8px; background:rgba(0,40,70,0.6); border:1px solid rgba(0,180,216,0.1)">
              <div style="font-size:12px; font-weight:600; color:#00b4d8; margin-bottom:6px">人在环主导原则</div>
              <div style="font-size:12px; color:#7aadcc; line-height:1.6">
                起飞、进近、着陆、复飞等关键安全阶段，机组必须保持最终决策权和操作权。智能系统仅提供信息辅助，不得替代机组做出关键飞行决策。
              </div>
            </div>
            <div style="padding:12px; border-radius:8px; background:rgba(0,40,70,0.6); border:1px solid rgba(114,9,183,0.1)">
              <div style="font-size:12px; font-weight:600; color:#b48aea; margin-bottom:6px">机辅助人原则</div>
              <div style="font-size:12px; color:#7aadcc; line-height:1.6">
                巡航、航后等低风险阶段，智能系统可承担监测、数据记录、自动告警等任务。机组负责监督和必要时的异常接管。
              </div>
            </div>
            <div style="padding:12px; border-radius:8px; background:rgba(0,40,70,0.6); border:1px solid rgba(6,214,160,0.1)">
              <div style="font-size:12px; font-weight:600; color:#06d6a0; margin-bottom:6px">多模态冗余原则</div>
              <div style="font-size:12px; color:#7aadcc; line-height:1.6">
                关键交互须配置至少两种模态（主模态+备用模态），确保单一模态失效时仍可完成交互。语音+触控组合为推荐主备配置。
              </div>
            </div>
            <div style="padding:12px; border-radius:8px; background:rgba(0,40,70,0.6); border:1px solid rgba(247,127,0,0.1)">
              <div style="font-size:12px; font-weight:600; color:#f77f00; margin-bottom:6px">工作负荷平衡原则</div>
              <div style="font-size:12px; color:#7aadcc; line-height:1.6">
                根据飞行阶段风险等级动态调整人与机的任务分配。高风险阶段系统承担更多辅助以减轻机组工作负荷，但关键决策权始终在机组。
              </div>
            </div>
          </div>
        </div>
      </div>
      <!-- TAB 4: 分析报告 -->
      <div v-if="activeTab===4" class="grid-3">
        <div class="card" style="grid-column: span 2; display:flex; flex-direction:column; gap:12px">
          <div style="display:flex; justify-content:space-between; align-items:center">
            <div style="display:flex; align-items:center; gap:8px; color:#00b4d8; font-size:12px">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>
              综合分析报告 — 多模态交互逻辑建模与人机功能分配
            </div>
            <button class="btn" style="background:rgba(0,180,216,0.12); color:#00b4d8; border-color:rgba(0,180,216,0.3)">导出 PDF</button>
          </div>
          <div v-for="sec in reportSections" :key="sec.title" style="padding:14px; border-radius:8px; background:rgba(0,30,50,0.5); border:1px solid rgba(255,255,255,0.06)">
            <div style="font-size:12px; font-weight:600; color:#00b4d8; margin-bottom:6px">{{ sec.title }}</div>
            <div style="font-size:12px; color:#7aadcc; line-height:1.7; white-space:pre-line">{{ sec.content }}</div>
          </div>
        </div>
        <div style="display:flex; flex-direction:column; gap:12px">
          <div class="card" style="text-align:center">
            <div style="font-size:12px; color:#00b4d8; margin-bottom:8px">验证结论评级</div>
            <div style="font-size:48px; font-weight:700; color:#06d6a0">A-</div>
            <div style="font-size:12px; color:#7aadcc; margin:4px 0">多模态交互逻辑建模质量</div>
            <div class="progress-bar" style="margin:8px 0"><div style="width:83%; background:linear-gradient(90deg,#00b4d8,#06d6a0)"></div></div>
            <div style="font-size:11px; color:#4a7a9b">得分：83/100</div>
          </div>
          <div v-for="m in reportMetrics" :key="m.label" class="card">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:6px"><span style="color:#7aadcc">{{ m.label }}</span><span :style="{color:m.color}">{{ m.value }}%</span></div>
            <div class="progress-bar"><div :style="{width: m.value+'%', background: m.color}"></div></div>
          </div>
        </div>
      </div>
      <!-- TAB 5: 模态协作时序 -->
      <div v-if="activeTab===5" style="display:flex; flex-direction:column; gap:14px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div style="display:flex; align-items:center; gap:8px; color:#00b4d8; font-size:12px">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            模态协作时序分析 — 各模态事件序列随时间的协同分布
          </div>
          <div style="display:flex; gap:8px">
            <select v-model="timelineScenarioId" @change="loadTimeline" style="background:rgba(0,100,160,0.3); border:1px solid rgba(0,180,216,0.3); color:#00b4d8; padding:5px 10px; border-radius:6px; font-size:12px">
              <option v-for="s in scenarios" :key="s.id" :value="s.id">场景 #{{ s.id }} — {{ s.flightPhase }}</option>
            </select>
          </div>
        </div>
        <div class="card">
          <div v-if="timelineLoading" style="text-align:center; padding:40px; color:#4a7a9b; font-size:12px">加载时序数据...</div>
          <svg v-else width="100%" height="240" viewBox="0 0 500 240">
            <line v-for="t in yTicks" :key="'yg'+t" x1="32" :y1="yPos(t)" x2="480" :y2="yPos(t)" stroke="rgba(255,255,255,0.04)" stroke-width="1"/>
            <text v-for="t in yTicks" :key="'yl'+t" x="28" :y="yPos(t)+4" text-anchor="end" font-size="9" fill="#4a7a9b">{{ t }}</text>
            <text v-for="(t,i) in xTicks" :key="'xl'+i" :x="xPos(t)" y="220" text-anchor="middle" font-size="9" fill="#4a7a9b">{{ t }}s</text>
            <line x1="32" y1="200" x2="480" y2="200" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>
            <text x="12" y="110" text-anchor="middle" font-size="9" fill="#4a7a9b" transform="rotate(-90,12,110)">事件数</text>
            <text x="250" y="236" text-anchor="middle" font-size="9" fill="#4a7a9b">时间 (秒)</text>
            <g v-for="(line,idx) in chartSeries" :key="idx" style="cursor:pointer" @click="openTimelineDetail(line.modality)">
              <polyline :points="line.points" :stroke="line.color" fill="none" stroke-width="2.5" opacity="0.85"/>
              <circle v-for="(pt,pi) in line.dataPoints" :key="pi" :cx="pt.x" :cy="pt.y" r="3" :fill="line.color" opacity="0.7"/>
            </g>
            <g v-for="(line,idx) in chartLegend" :key="'lg'+idx" style="cursor:pointer" @click="openTimelineDetail(line.modality)">
              <rect :x="360" :y="8+idx*18" width="12" height="3" rx="1.5" :fill="line.color"/>
              <text :x="376" :y="13+idx*18" font-size="10" :fill="line.color">{{ line.label }}</text>
            </g>
          </svg>
        </div>
        <div v-if="timelineModal" class="timeline-modal-overlay" @click.self="timelineModal=null">
          <div class="timeline-modal">
            <div class="timeline-modal-header">
              <div>
                <div style="font-size:11px; color:#64a8d1">交互序列时序明细</div>
                <div style="font-size:14px; color:#e2e8f0; margin-top:2px">
                  <span :style="{color: modalModalityColor}">{{ modalModality }}模态</span>
                  <span style="color:#4a7a9b; margin:0 6px">|</span>
                  <span style="color:#7aadcc">场景 #{{ timelineScenarioId }}</span>
                </div>
              </div>
              <button class="btn" style="background:rgba(255,255,255,0.04); color:#7aadcc; border-color:rgba(255,255,255,0.08)" @click="timelineModal=null">关闭 x</button>
            </div>
            <div class="timeline-modal-body">
              <table class="data-table">
                <thead><tr><th>时间偏移</th><th>事件类型</th><th>累计事件数</th><th>描述</th></tr></thead>
                <tbody>
                  <tr v-for="row in modalTimelineData" :key="row.id">
                    <td style="color:#00b4d8; font-family:monospace">{{ row.timeOffset }}s</td>
                    <td>{{ row.eventType }}</td>
                    <td style="text-align:center; color:#e2e8f0">{{ row.eventCount }}</td>
                    <td style="color:#7aadcc; max-width:320px">{{ row.description }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
<script setup lang="ts">
import {ref, computed, onMounted, watch} from 'vue'
import {api} from '@/api/modules'
import {importFile, getImportFormatInfo, type ImportResult, type Scenario} from '@/utils/fileImporter'
import SceneScoringEntry from '@/components/SceneScoringEntry.vue'

// ─── tabs ───
const tabs = ['任务场景导入', '交互指令映射', '多模态交互逻辑建模', '人机功能分配方案', '分析报告', '模态协作时序']
const activeTab = ref(0)

// ─── data refs ───
const scenarios = ref<any[]>([])
const commandMappings = ref<any[]>([])
const interactionLogics = ref<any[]>([])
const timelineData = ref<any[]>([])
const reportSections = ref<any[]>([])
const reportMetrics = ref<any[]>([])

// ─── UI state ───
const simRunning = ref(false)
const progress = ref(0)
const selectedScenario = ref<any>(null)
const editForm = ref<any>({})
const saving = ref(false)
const selectedCmd = ref<number|null>(null)
const selectedLogic = ref<number|null>(null)
const timelineScenarioId = ref(1)
const timelineLoading = ref(false)
const timelineModal = ref<string|null>(null)

// ─── file import state ───
const fileInputRef = ref<HTMLInputElement | null>(null)
const dragOver = ref(false)
const importing = ref(false)
const currentFileName = ref<string | null>(null)
const importError = ref<string | null>(null)
const importSuccess = ref(false)
const importWarnings = ref<string[]>([])
const importSummary = ref<ImportResult['summary'] | null>(null)
const showFormatHelp = ref(false)

// ─── table metrics for tab 0 ───
const tableMetrics = computed(() => [
  {label: '总场景数量', value: scenarios.value.length, sub: '条记录'},
  {label: '平均语音交互指令响应', value: avg('cmdResponseTime'), sub: '秒'},
  {label: '平均语音交互准确率', value: avg('cmdAccuracy'), sub: '%'},
])

function avg(key: string) {
  const vals = scenarios.value.filter(s => s[key] != null).map(s => Number(s[key]))
  if (!vals.length) return '0.00'
  const v = vals.reduce((a: number, b: number) => a + b, 0) / vals.length
  return Number.isInteger(v) ? String(v) : v.toFixed(2)
}

// ─── modality colors ───
const modalityColors: Record<string, string> = {
  '语音': '#00b4d8',
  '触控': '#b48aea',
  '感知': '#06d6a0',
  '视觉': '#06d6a0',
}

function modalityStyle(modal: string) {
  const c = modalityColors[modal] || '#7aadcc'
  return {color: c, background: c + '18'}
}

// ─── role colors ───
function roleColor(role: string) {
  if (role?.includes('人主导')) return '#00b4d8'
  if (role?.includes('机辅助')) return '#06d6a0'
  if (role?.includes('协同')) return '#f77f00'
  if (role?.includes('机主导')) return '#b48aea'
  return '#7aadcc'
}

function roleBg(role: string) {
  const c = roleColor(role)
  return c + '20'
}

function roleExplain(role?: string) {
  if (!role) return ''
  if (role.includes('人主导')) return '机组人员主导决策，智能系统提供信息辅助，人在环内完成关键判断。'
  if (role.includes('机辅助')) return '智能系统承担监测与提示任务，机组人员在必要时介入修正。'
  if (role.includes('协同')) return '人机协同完成复杂任务，双方共享信息并相互校验输出。'
  if (role.includes('机主导')) return '智能系统主导执行，机组人员负责监督与异常接管。'
  return '未定义的人机功能分配角色。'
}

function logicDetail(id: number) {
  const item = interactionLogics.value.find((l: any) => l.id === id)
  if (!item) return []
  return [
    {label: '语音交互逻辑', color: '#00b4d8', bg: 'rgba(0,180,216,0.08)', border: 'rgba(0,180,216,0.15)', content: item.voiceLogic},
    {label: '触控交互逻辑', color: '#b48aea', bg: 'rgba(114,9,183,0.08)', border: 'rgba(114,9,183,0.15)', content: item.touchLogic},
    {label: '感知交互逻辑', color: '#06d6a0', bg: 'rgba(6,214,160,0.08)', border: 'rgba(6,214,160,0.15)', content: item.perceptionLogic},
    {label: '统一指令映射', color: '#cc9955', bg: 'rgba(204,153,85,0.08)', border: 'rgba(204,153,85,0.15)', content: item.unifiedCommand},
  ]
}

// ─── state machine nodes ───
const stateNodes = computed(() => {
  const baseY = 92
  return [
    {id: 'S0', x: 10,  y: baseY, label: 'S0 场景触发', active: true},
    {id: 'S1', x: 130, y: 10,  label: 'S1 语音处理', active: false},
    {id: 'S2', x: 130, y: baseY, label: 'S2 触控处理', active: false},
    {id: 'S3', x: 130, y: 174, label: 'S3 感知处理', active: false},
    {id: 'S4', x: 310, y: baseY, label: 'S4 模态协同', active: false},
    {id: 'S5', x: 490, y: baseY, label: 'S5 统一指令', active: false},
    {id: 'S6', x: 660, y: 10,  label: 'S6 执行输出', active: false},
    {id: 'S7', x: 660, y: 174, label: 'S7 反馈确认', active: false},
  ]
})

function nodeCenter(id: string) {
  const n = stateNodes.value.find(s => s.id === id)
  if (!n) return {x: 0, y: 0}
  return {x: n.x + 42, y: n.y + 18}
}

const edges = [
  {from: 'S0', to: 'S1'},
  {from: 'S0', to: 'S2'},
  {from: 'S0', to: 'S3'},
  {from: 'S1', to: 'S4'},
  {from: 'S2', to: 'S4'},
  {from: 'S3', to: 'S4'},
  {from: 'S4', to: 'S5'},
  {from: 'S5', to: 'S6'},
  {from: 'S5', to: 'S7'},
  {from: 'S7', to: 'S0'},
  {from: 'S6', to: 'S0'},
]

// ─── HMI allocation data ───
const hmiAllocations = ref([
  { phase: '航前', coreTask: '系统检查与程序确认', humanRole: '逐项完成航前检查单；确认系统初始化状态', systemRole: '自动检测系统状态；标记异常项并提示', modalities: ['触控','语音'], hmiRole: '人主导', safetyLevel: '中' },
  { phase: '推出', coreTask: '地面滑行协调', humanRole: '与地面人员/ATC语音协调；确认推出指令', systemRole: '记录语音交互；监控滑行路径异常', modalities: ['语音','触控'], hmiRole: '人主导', safetyLevel: '中' },
  { phase: '滑行', coreTask: '地面移动导航', humanRole: '观察地面标志；操纵方向与速度', systemRole: '导航引导；冲突告警（地面障碍物）', modalities: ['视觉','触控'], hmiRole: '人主导', safetyLevel: '中' },
  { phase: '起飞', coreTask: '起飞性能与姿态控制', humanRole: '掌控操纵杆；做最终起飞决策', systemRole: '性能计算辅助；近地告警提示', modalities: ['触控','语音','视觉'], hmiRole: '人主导', safetyLevel: '高' },
  { phase: '爬升', coreTask: '航路爬升管理', humanRole: '监控爬升剖面；按需调整航路', systemRole: '自动驾驶维持爬升；高度告警', modalities: ['触控','视觉'], hmiRole: '协同', safetyLevel: '中' },
  { phase: '巡航', coreTask: '航路管理与系统监控', humanRole: '航路规划与调整；监督自动驾驶', systemRole: '自动驾驶执行；气象/燃油监测', modalities: ['触控','视觉','语音'], hmiRole: '协同', safetyLevel: '低' },
  { phase: '下降', coreTask: '下降剖面管理', humanRole: '监控下降路径；配置进近参数', systemRole: '计算最优下降剖面；高度层告警', modalities: ['触控','视觉'], hmiRole: '协同', safetyLevel: '中' },
  { phase: '进近', coreTask: '精密进近引导', humanRole: '操纵飞机对准下滑道；做复飞决策', systemRole: 'ILS/GNSS引导；近地告警；风切变告警', modalities: ['触控','视觉','语音'], hmiRole: '人主导', safetyLevel: '高' },
  { phase: '着陆', coreTask: '接地与滑跑控制', humanRole: '操控飞机接地姿态；刹车操控', systemRole: '自动刹车辅助；跑道剩余距离提示', modalities: ['触控','视觉'], hmiRole: '人主导', safetyLevel: '高' },
  { phase: '复飞', coreTask: '中断进近复爬', humanRole: '决策复飞并执行标准复飞程序', systemRole: '自动油门复飞推力；航向引导', modalities: ['触控','语音','视觉'], hmiRole: '人主导', safetyLevel: '高' },
  { phase: '航后', coreTask: '数据记录与交接', humanRole: '确认飞行数据；填写航后报告', systemRole: '自动记录飞行日志；异常事件摘要', modalities: ['触控','视觉'], hmiRole: '机辅助', safetyLevel: '低' },
])

// ─── timeline chart helpers ───
function yPos(v: number) {
  return 200 - (v / 8) * 180
}

function xPos(t: number) {
  return 32 + (t / 40) * 448
}

const yTicks = [0, 2, 4, 6, 8]
const xTicks = [0, 5, 10, 15, 20, 25, 30, 35, 40]

const chartSeries = computed(() => {
  if (!timelineData.value.length) return []
  const byModality: Record<string, any[]> = {voice: [], touch: [], perception: []}
  timelineData.value.forEach((d: any) => {
    const m = (d.modality || 'voice').toLowerCase()
    if (byModality[m]) byModality[m].push(d)
    else byModality[m] = [d]
  })
  const colors: Record<string, string> = {voice: '#00b4d8', touch: '#b48aea', perception: '#06d6a0'}
  return Object.entries(byModality).map(([modality, data]) => {
    const points = data.sort((a: any, b: any) => a.timeOffset - b.timeOffset)
      .map((d: any) => `${xPos(d.timeOffset)},${yPos(d.eventCount)}`).join(' ')
    const dataPoints = data.sort((a: any, b: any) => a.timeOffset - b.timeOffset)
      .map((d: any) => ({x: xPos(d.timeOffset), y: yPos(d.eventCount)}))
    return {
      modality,
      label: modality === 'voice' ? '语音事件' : modality === 'touch' ? '触控事件' : '感知事件',
      color: colors[modality] || '#7aadcc',
      points,
      dataPoints,
    }
  })
})

const chartLegend = computed(() => chartSeries.value.map(s => ({modality: s.modality, label: s.label, color: s.color})))

const modalModality = computed(() => {
  if (timelineModal.value === 'voice') return '语音'
  if (timelineModal.value === 'touch') return '触控'
  if (timelineModal.value === 'perception') return '视觉'
  return ''
})

const modalModalityColor = computed(() => {
  if (timelineModal.value === 'voice') return '#00b4d8'
  if (timelineModal.value === 'touch') return '#b48aea'
  if (timelineModal.value === 'perception') return '#06d6a0'
  return '#7aadcc'
})

const modalTimelineData = computed(() => {
  if (!timelineModal.value) return []
  return timelineData.value.filter((d: any) => (d.modality || 'voice').toLowerCase() === timelineModal.value)
})

// ─── actions ───

// 文件导入相关函数
function triggerFileSelect() {
  fileInputRef.value?.click()
}

function handleFileSelect(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  if (file) {
    processFile(file)
  }
}

function handleDrop(event: DragEvent) {
  dragOver.value = false
  const file = event.dataTransfer?.files[0]
  if (file) {
    processFile(file)
  }
}

function clearFile() {
  currentFileName.value = null
  importError.value = null
  importSuccess.value = false
  importWarnings.value = []
  importSummary.value = null
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
  }
}

async function processFile(file: File) {
  // 重置状态
  clearFile()
  currentFileName.value = file.name
  importing.value = true

  try {
    const result: ImportResult = await importFile(file)

    if (!result.success) {
      importError.value = result.error || '导入失败，请检查文件格式'
      return
    }

    // 导入成功
    if (result.data && result.data.length > 0) {
      // 去掉前端临时分配的 id，让服务器数据库自增
      const importedScenarios = result.data.map(item => {
        const {id, ...rest} = item
        return rest
      })

      // 批量保存到服务器数据库
      await api.module1.createScenarios(importedScenarios)

      // 重新从服务器加载完整列表（含自增 ID）
      await loadAll()

      importSuccess.value = true
      importWarnings.value = result.warnings || []
      importSummary.value = result.summary
    } else {
      importError.value = '文件中没有有效的数据记录'
    }
  } catch (err: any) {
    importError.value = `导入过程出错：${err.message}`
  } finally {
    importing.value = false
  }
}

// 清空所有场景数据
async function clearAllScenarios() {
  if (confirm('确定要清空所有场景数据吗？此操作不可恢复。')) {
    try {
      await api.module1.deleteAllScenarios()
      await loadAll()
      importSuccess.value = false
      importWarnings.value = []
      importSummary.value = null
    } catch (err: any) {
      importError.value = `清空失败：${err.message}`
    }
  }
}

// 下载 Excel 模板
async function downloadTemplate() {
  const XLSX = await import('xlsx')
  const worksheet = XLSX.utils.aoa_to_sheet([
    ['场景类别', '编号', '细分场景', '飞行阶段', '飞行环境', '飞机状态', '涉及机组方', '参与方', '交互指令', '语音交互指令响应时间 (s)', '语音交互准确率 (%)', '触控交互响应时间 (s)', '触控交互准确率 (%)', '视觉交互响应时间 (s)', '视觉交互准确率 (%)'],
    ['智能辅助飞行', 'SC-001', '航前系统检查', '航前', '正常', '系统初始化完成', '是', '飞行机组', '检查系统状态', '0.5', '95', '0.3', '98', '0.2', '99'],
    ['地面通讯', 'SC-002', '推出协调', '推出', '正常', '等待推出指令', '是', '飞行机组/地面人员', '请求推出许可', '0.8', '92', '0.4', '96', '0.3', '97']
  ])

  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, '飞行任务场景模板')

  // 生成文件并下载
  const excelBuffer = XLSX.write(workbook, { bookType: 'xlsx', type: 'array' })
  const blob = new Blob([excelBuffer], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '飞行任务场景导入模板.xlsx'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

function selectScenario(s: any) {
  selectedScenario.value = s
  editForm.value = {...s}
}

function closeEdit() {
  selectedScenario.value = null
}

async function saveEdit() {
  saving.value = true
  try {
    await api.module1.updateScenario(editForm.value.id, editForm.value)
    const idx = scenarios.value.findIndex((s: any) => s.id === editForm.value.id)
    if (idx >= 0) scenarios.value[idx] = {...editForm.value}
    closeEdit()
  } finally {
    saving.value = false
  }
}

async function loadTimeline() {
  timelineLoading.value = true
  try {
    const res = await api.module1.timeline(timelineScenarioId.value)
    timelineData.value = res.data || res
  } finally {
    timelineLoading.value = false
  }
}

function openTimelineDetail(modality: string) {
  timelineModal.value = modality
}

// ─── load data ───
async function loadAll() {
  const [scenariosRes, mappingsRes, logicsRes] = await Promise.all([
    api.module1.scenarios(),
    api.module1.commandMappings(),
    api.module1.interactionLogics(),
  ])

  // Handle AxiosResponse wrapper (code + data) or direct data array
  const unwrap = (r: any) => {
    if (r && r.data !== undefined && Array.isArray(r.data)) return r.data
    if (Array.isArray(r)) return r
    return []
  }

  scenarios.value = unwrap(scenariosRes)
  commandMappings.value = unwrap(mappingsRes)
  interactionLogics.value = unwrap(logicsRes)

  // Report
  const reportRes = await api.module1.report()
  if (reportRes && reportRes.data) {
    reportSections.value = reportRes.data.sections || []
    reportMetrics.value = reportRes.data.metrics || []
  }

  // Timeline for first scenario
  if (scenarios.value.length) {
    timelineScenarioId.value = scenarios.value[0].id
    await loadTimeline()
  }
}

onMounted(loadAll)
</script>
<style scoped>
.module { display:flex; flex-direction:column; gap:12px; padding:14px; background:#030911; color:#e2e8f0; }
.mod-header {
  display:flex; justify-content:space-between; align-items:center;
  padding:12px 16px; border-radius:12px; border:1px solid rgba(0,180,216,0.25);
}
.mod-header-left { display:flex; align-items:center; gap:14px; }
.mod-header-right { display:flex; align-items:center; gap:10px; }

.btn {
  display:inline-flex; align-items:center; gap:4px;
  padding:5px 12px; border-radius:6px; border:1px solid rgba(255,255,255,0.08);
  background:rgba(0,40,70,0.5); color:#7aadcc; font-size:12px; cursor:pointer;
  transition:opacity 0.2s;
}
.btn:hover { opacity:0.85; }
.btn:disabled { opacity:0.5; cursor:not-allowed; }

.tabs { display:flex; gap:6px; padding:0 2px; }
.tab {
  padding:6px 16px; border-radius:6px 6px 0 0; background:rgba(0,30,50,0.4);
  border-bottom:2px solid transparent; color:#4a7a9b; font-size:13px;
  cursor:pointer; transition:all 0.2s;
}
.tab.active { color:#00b4d8; border-bottom-color:#00b4d8; background:rgba(0,180,216,0.08); }
.tab:hover:not(.active) { color:#7aadcc; }

.tab-content { flex:1; overflow:auto; min-height:0; }

.grid-3 { display:grid; grid-template-columns:320px 1fr 1fr; gap:14px; }

.card {
  background:rgba(0,20,40,0.5); border:1px solid rgba(0,180,216,0.15);
  border-radius:10px; padding:14px;
}

.table-scroll { overflow:auto; max-height:420px; }

.scenario-table { width:100%; border-collapse:collapse; font-size:12px; }
.scenario-table th {
  position:sticky; top:0;
  background:rgba(0,40,70,0.9); color:#00b4d8;
  padding:8px 6px; text-align:left; font-size:11px; font-weight:600;
  border-bottom:1px solid rgba(0,180,216,0.25); white-space:nowrap;
}
.scenario-table td {
  padding:7px 6px; border-bottom:1px solid rgba(255,255,255,0.04);
  color:#7aadcc; line-height:1.4; white-space:nowrap;
}
.scenario-table tr { cursor:pointer; transition:background 0.15s; }
.scenario-table tbody tr:hover { background:rgba(0,180,216,0.04); }
.scenario-table tr.selected { background:rgba(0,180,216,0.08); }

.data-table { width:100%; border-collapse:collapse; }
.data-table th {
  background:rgba(0,40,70,0.7); color:#00b4d8;
  padding:8px; text-align:left; font-size:11px;
  border-bottom:1px solid rgba(0,180,216,0.2);
}
.data-table td {
  padding:7px 8px; border-bottom:1px solid rgba(255,255,255,0.03);
  color:#7aadcc; line-height:1.4;
}
.data-table tr { transition:background 0.1s; }
.data-table tbody tr:hover { background:rgba(0,180,216,0.03); }
.data-table tr.active { background:rgba(0,180,216,0.06); }

.col-fixed { min-width:28px; }
.col-wide { min-width:180px; max-width:280px; }
.text-ellipsis { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }

.cell-tag {
  display:inline-block; padding:2px 8px; border-radius:10px;
  background:rgba(0,180,216,0.1); color:#00b4d8;
  font-size:11px; white-space:nowrap;
}

.modality-tag {
  display:inline-block; padding:2px 8px; border-radius:10px;
  font-size:11px; white-space:nowrap;
}

.badge {
  display:inline-block; padding:2px 8px; border-radius:10px;
  font-size:11px; white-space:nowrap;
}

.edit-panel-overlay {
  position:fixed; top:0; left:0; right:0; bottom:0;
  background:rgba(0,0,0,0.5); z-index:100;
  display:flex; justify-content:flex-end;
}

.edit-panel {
  width:520px; height:100%;
  background:#030911; border-left:1px solid rgba(0,180,216,0.2);
  display:flex; flex-direction:column; animation:slideIn 0.25s ease;
}

@keyframes slideIn {
  from { transform:translateX(100%); opacity:0; }
  to   { transform:translateX(0);    opacity:1; }
}

.edit-panel-header {
  display:flex; justify-content:space-between; align-items:center;
  padding:14px 16px; border-bottom:1px solid rgba(255,255,255,0.06);
}
.edit-panel-header h3 { display:flex; align-items:center; gap:8px; color:#e2e8f0; font-size:14px; margin:0; }

.edit-panel-body { flex:1; overflow:auto; padding:14px 16px; }

.form-grid-edit { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.form-grid-edit .full { grid-column:span 2; }
.form-grid-edit label { display:flex; flex-direction:column; gap:4px; font-size:12px; }
.form-grid-edit label span { color:#4a7a9b; }
.form-grid-edit input,
.form-grid-edit select,
.form-grid-edit textarea {
  background:rgba(0,40,70,0.5); border:1px solid rgba(0,180,216,0.15);
  border-radius:6px; padding:6px 10px; color:#e2e8f0; font-size:12px;
  outline:none; transition:border-color 0.2s;
}
.form-grid-edit input:focus,
.form-grid-edit select:focus,
.form-grid-edit textarea:focus { border-color:rgba(0,180,216,0.4); }

.progress-bar {
  height:6px; background:rgba(0,40,70,0.6); border-radius:3px; overflow:hidden;
}
.progress-bar > div { height:100%; border-radius:3px; transition:width 0.3s; }

.file-drop-zone {
  transition: all 0.2s;
}

.file-drop-zone.drag-over {
  border-color: #00b4d8;
  background: rgba(0, 180, 216, 0.1);
  transform: scale(1.02);
}

.file-drop-zone.error {
  border-color: #ef233c;
  background: rgba(239, 35, 60, 0.05);
}

.file-drop-zone.success {
  border-color: #06d6a0;
  background: rgba(6, 214, 160, 0.05);
}

.timeline-modal-overlay {
  position:fixed; inset:0;
  background:rgba(0,0,0,0.5); z-index:100;
  display:flex; align-items:center; justify-content:center;
}

.timeline-modal {
  width:640px; max-height:80vh;
  background:#030911; border:1px solid rgba(0,180,216,0.2);
  border-radius:12px; display:flex; flex-direction:column;
}

.timeline-modal-header {
  display:flex; justify-content:space-between; align-items:center;
  padding:14px 16px; border-bottom:1px solid rgba(255,255,255,0.06);
}

.timeline-modal-body { flex:1; overflow:auto; padding:12px 16px; }

@media (max-width:1200px) {
  .grid-3 { grid-template-columns:1fr; }
}
</style>
