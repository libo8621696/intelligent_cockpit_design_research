<template>
  <div class="scoring-panel">
    <!-- 顶部工具条 -->
    <div class="scoring-toolbar">
      <div class="scoring-toolbar-left">
        <button v-if="showExitButton" class="scoring-btn" @click="requestExit">{{ exitLabel }}</button>
        <button class="scoring-btn scoring-btn-primary" @click="pickFile">直接选择文件</button>
        <div class="scoring-hotzone"
             @click="pickFile"
             @dragover.prevent
             @dragleave.prevent
             @drop.prevent="handleDrop">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
            <polyline points="17 8 12 3 7 8"/>
            <line x1="12" y1="3" x2="12" y2="15"/>
          </svg>
          <span>点击或拖拽到此处选择文件</span>
        </div>
        <span v-if="fileName" class="scoring-file-chip">已导入：{{ fileName }}（{{ rows.length }} 行）</span>
      </div>
      <div class="scoring-toolbar-center">
        <button class="scoring-btn scoring-btn-batch"
                :disabled="batchGenerating || rows.length === 0 || !criteriaReady"
                @click="runBatch">
          {{ batchGenerating ? `批量分配中 ${batchDone}/${batchTotal} …` : '批量语音视觉通道分配' }}
        </button>
        <button v-if="batchGenerating" class="scoring-btn scoring-btn-stop" @click="stopBatch">停止</button>
      </div>
      <div class="scoring-toolbar-right">
        <button class="scoring-btn" :class="{ 'scoring-btn-done': criteriaReady }" @click="openCriteria">
          {{ criteriaReady ? '通道分配准则 ✓' : '通道分配准则（待填写）' }}
        </button>
        <button class="scoring-btn" :disabled="rows.length === 0" @click="exportFile">导出 Excel</button>
        <button class="scoring-btn" :disabled="!hasAllocated" @click="pickTool2">
          {{ tool2Parsing ? '解析中…' : '其他工具分析结果上传' }}
        </button>
        <button class="scoring-btn scoring-btn-primary" :disabled="!tool2Uploaded" @click="runConsistency">
          一致性分析
        </button>
        <span v-if="tool2FileName" class="scoring-file-chip">已上传：{{ tool2FileName }}</span>
        <button class="scoring-btn scoring-btn-danger" @click="requestClearAll">全部清空</button>
      </div>
    </div>

    <!-- 全局状态/错误提示条 -->
    <div v-if="error && !generating" class="scoring-status-bar">{{ error }}</div>

    <!-- 主体：左数据 / 右评分 -->
    <div class="scoring-body">
      <!-- 左面板 -->
      <div class="scoring-left">
        <div v-if="rows.length === 0" class="scoring-empty">
          请先在左上角导入《整体表格_20260702.xlsx》
        </div>
        <template v-else>
          <div class="scoring-table-wrap">
            <table class="scoring-table">
              <thead>
                <tr>
                  <th v-for="c in DISPLAY_COLUMNS" :key="c">{{ c }}</th>
                  <th class="th-op">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in pagedRows" :key="rowNo(row)" :class="{ 'is-selected': rowNo(row) === selectedNo }">
                  <td v-for="c in DISPLAY_COLUMNS" :key="c" :title="String(row[c] || '')">{{ row[c] }}</td>
                  <td class="td-op">
                    <button class="scoring-assign"
                            :disabled="!criteriaReady"
                            @click="selectRow(row)">
                      {{ rowNo(row) === selectedNo ? '已选中' : '语音视觉通道分配' }}
                    </button>
                    <span v-if="results[rowNo(row)]" class="scoring-score-badge">{{ scoreBadge(rowNo(row)) }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="scoring-pagination">
            <button class="scoring-btn" :disabled="page <= 1" @click="page--">上一页</button>
            <span class="scoring-page-info">第 {{ page }} / {{ totalPages }} 页 · 共 {{ rows.length }} 行</span>
            <button class="scoring-btn" :disabled="page >= totalPages" @click="page++">下一页</button>
          </div>
        </template>
      </div>

      <!-- 右面板 -->
      <div class="scoring-right">
        <div v-if="!selectedRow" class="scoring-empty">
          点击左侧某行的「语音视觉通道分配」查看并编辑评分
        </div>
        <template v-else>
          <div class="scoring-row-info">
            <div class="scoring-row-no">{{ selectedNo }}</div>
            <div class="scoring-row-name">{{ selectedRow['细分名称'] }} · {{ selectedRow['运行阶段'] }} · {{ selectedRow['运行环境'] }}</div>
            <div class="scoring-row-cmd">{{ selectedRow['交互指令文本'] }}</div>
          </div>

          <div v-if="generating" class="scoring-gen-hint">正在生成评分建议…</div>
          <div v-else-if="error" class="scoring-gen-error">{{ error }}</div>

          <div class="scoring-form">
            <div class="scoring-score-row">
              <div class="scoring-score-group">
                <label class="scoring-label">视觉评分</label>
                <div class="scoring-radio-group">
                  <label v-for="s in [0, 1, 2]" :key="'v' + s" class="scoring-radio">
                    <input type="radio" name="visualScore" :checked="form.visualScore === s" @change="form.visualScore = s" />
                    <span>{{ s }}</span>
                  </label>
                </div>
              </div>
              <div class="scoring-score-group">
                <label class="scoring-label">语音评分</label>
                <div class="scoring-radio-group">
                  <label v-for="s in [0, 1, 2]" :key="'a' + s" class="scoring-radio">
                    <input type="radio" name="voiceScore" :checked="form.voiceScore === s" @change="form.voiceScore = s" />
                    <span>{{ s }}</span>
                  </label>
                </div>
              </div>
            </div>

            <label class="scoring-label">任务类型</label>
            <input class="scoring-input" type="text" v-model="form.taskType" placeholder="如：外部人工目视 / 多项操作 / 单项直接读取…" />

            <label class="scoring-label">逻辑叶节点</label>
            <input class="scoring-input" type="text" v-model="form.leafNode" placeholder="如：外部人员目视检查并语音报告" />

            <label class="scoring-label">简短依据</label>
            <textarea class="scoring-textarea" rows="4" v-model="form.briefBasis" placeholder="比评分准则更详细、贴近该行任务场景的具体依据…"></textarea>

            <label class="scoring-label">证据、补全依据或设计缺失</label>
            <textarea class="scoring-textarea" rows="4" v-model="form.evidence" placeholder="引用 C919-FCOM 相应章节/页码；若无直接依据说明属于上下文补全或设计缺失…"></textarea>

            <div class="scoring-form-actions">
              <button v-if="isCurrentUnsaved" class="scoring-btn scoring-btn-save" @click="saveCurrent">
                {{ saving ? '保存中…' : '保存' }}
              </button>
              <span v-else class="scoring-saved-hint">已保存</span>
            </div>
          </div>
        </template>
      </div>
    </div>

    <!-- 隐藏输入 -->
    <input ref="fileInput" type="file" accept=".xlsx,.xls,.csv" style="display:none" @change="onFilePick" />
    <input ref="tool2Input" type="file" accept=".xlsx" style="display:none" @change="onTool2Pick" />

    <!-- 通道分配准则弹窗 -->
    <div v-if="criteriaOpen" class="scoring-modal-mask" @click.self="criteriaOpen = false">
      <div class="scoring-modal">
        <h3 class="scoring-modal-title">通道分配评分准则定义</h3>
        <p class="scoring-modal-sub">填写 0/1/2 各自代表「不适合 / 部分适合 / 适合」的定义，保存后才能对数据行进行通道分配。</p>
        <div class="scoring-criteria-grid">
          <div>
            <h4>语音通道评分准则</h4>
            <label class="scoring-criteria-item">0（语音不适合）：
              <textarea v-model="criteriaDraft.voice.zero" rows="2" placeholder="语音不适合的定义…"></textarea>
            </label>
            <label class="scoring-criteria-item">1（语音部分适合）：
              <textarea v-model="criteriaDraft.voice.one" rows="2" placeholder="语音部分适合的定义…"></textarea>
            </label>
            <label class="scoring-criteria-item">2（语音适合）：
              <textarea v-model="criteriaDraft.voice.two" rows="2" placeholder="语音适合的定义…"></textarea>
            </label>
          </div>
          <div>
            <h4>视觉通道评分准则</h4>
            <label class="scoring-criteria-item">0（视觉不适合）：
              <textarea v-model="criteriaDraft.visual.zero" rows="2" placeholder="视觉不适合的定义…"></textarea>
            </label>
            <label class="scoring-criteria-item">1（视觉部分适合）：
              <textarea v-model="criteriaDraft.visual.one" rows="2" placeholder="视觉部分适合的定义…"></textarea>
            </label>
            <label class="scoring-criteria-item">2（视觉适合）：
              <textarea v-model="criteriaDraft.visual.two" rows="2" placeholder="视觉适合的定义…"></textarea>
            </label>
          </div>
        </div>
        <div class="scoring-modal-actions">
          <button class="scoring-btn" @click="criteriaOpen = false">取消</button>
          <button class="scoring-btn scoring-btn-primary" @click="saveCriteria">保存准则</button>
        </div>
      </div>
    </div>

    <!-- 批量保存确认弹窗 -->
    <div v-if="closePrompt" class="scoring-modal-mask">
      <div class="scoring-modal">
        <h3 class="scoring-modal-title">批量保存</h3>
        <p class="scoring-modal-sub">有 {{ unsavedRows.length }} 行评分尚未保存，是否批量保存？</p>
        <div class="scoring-modal-actions">
          <button class="scoring-btn" @click="cancelClose">取消</button>
          <button class="scoring-btn" @click="discardClose">放弃修改并退出</button>
          <button class="scoring-btn scoring-btn-primary" @click="batchSaveAndClose">批量保存并退出</button>
        </div>
      </div>
    </div>

    <!-- 低峰时段提示弹窗 -->
    <div v-if="offPeakPrompt" class="scoring-modal-mask">
      <div class="scoring-modal">
        <h3 class="scoring-modal-title">低峰时段运行提示</h3>
        <p class="scoring-modal-sub">
          当前处于高峰时段（09:00 – 18:00）。批量分配会消耗大量 token，建议安排在
          <strong>晚上 18:00 至次日 09:00</strong> 的低峰时段运行以节省经费。是否仍要继续？
        </p>
        <div class="scoring-modal-actions">
          <button class="scoring-btn" @click="offPeakPrompt = false">取消</button>
          <button class="scoring-btn scoring-btn-primary" @click="confirmBatch">仍要继续</button>
        </div>
      </div>
    </div>

    <!-- 全部清空确认弹窗 -->
    <div v-if="clearPrompt" class="scoring-modal-mask">
      <div class="scoring-modal">
        <h3 class="scoring-modal-title">全部清空</h3>
        <p class="scoring-modal-sub">将清除已加载的数据与所有通道分配评分（含已保存到后端的评分），此操作不可撤销。是否继续？</p>
        <div class="scoring-modal-actions">
          <button class="scoring-btn" @click="clearPrompt = false">取消</button>
          <button class="scoring-btn scoring-btn-danger" @click="confirmClearAll">确认全部清空</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api/modules'
import { DISPLAY_COLUMNS, parseSourceFile, rowNo, type ScoringRow } from '@/utils/scoringImporter'
import { exportScoring, type ScoringResult } from '@/utils/scoringExport'
import { computeConsistency, parseTool2File, type ScorePair, type ToolMap } from '@/utils/scoringConsistency'
import { setConsistencyResult } from '@/utils/consistencyStore'

const props = defineProps<{ projectId: string; exitLabel?: string; showExitButton?: boolean }>()
const emit = defineEmits<{ (e: 'exit'): void }>()

const router = useRouter()

const exitLabel = computed(() => props.exitLabel || '← 退出')
const showExitButton = computed(() => props.showExitButton !== false)

interface CriteriaSet { zero: string; one: string; two: string }
interface Criteria { voice: CriteriaSet; visual: CriteriaSet }

const CRITERIA_KEY = 'scene_scoring_criteria'
const PAGE_SIZE = 20

const rows = ref<ScoringRow[]>([])
const fileName = ref('')
const page = ref(1)

const criteria = reactive<Criteria>(loadCriteria())
const criteriaOpen = ref(false)
const criteriaDraft = reactive<Criteria>(JSON.parse(JSON.stringify(criteria)))

const selectedNo = ref<string | null>(null)
const selectedRow = ref<ScoringRow | null>(null)
const form = ref<ScoringResult>(emptyResult())
const generating = ref(false)
const saving = ref(false)
const error = ref('')

// 工作结果（已生成/已编辑）与已保存快照
const results = reactive<Record<string, ScoringResult>>({})
const saved = reactive<Record<string, ScoringResult>>({})

const fileInput = ref<HTMLInputElement | null>(null)
const closePrompt = ref(false)
const clearPrompt = ref(false)
const offPeakPrompt = ref(false)

// 批量分配状态
const batchGenerating = ref(false)
const batchTotal = ref(0)
const batchDone = ref(0)
const stopRequested = ref(false)

// —— 其他工具分析结果上传 / 一致性分析状态 ——
const tool2Input = ref<HTMLInputElement | null>(null)
const tool2Pairs = ref<ToolMap | null>(null)
const tool2FileName = ref('')
const tool2Parsing = ref(false)

const totalPages = computed(() => Math.max(1, Math.ceil(rows.value.length / PAGE_SIZE)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return rows.value.slice(start, start + PAGE_SIZE)
})

const criteriaReady = computed(() => {
  const c = criteria
  return [c.voice.zero, c.voice.one, c.voice.two, c.visual.zero, c.visual.one, c.visual.two]
    .every((s) => s && s.trim().length > 0)
})

const unsavedRows = computed(() => Object.keys(results).filter((no) => isUnsaved(no)))
const isCurrentUnsaved = computed(() => (selectedNo.value ? isUnsaved(selectedNo.value) : false))

// 是否已完成至少一行的通道分配（视觉、语音评分均有效 0/1/2）
const hasAllocated = computed(() =>
  Object.values(results).some(
    (r) => normalizeScore(r?.visualScore) !== null && normalizeScore(r?.voiceScore) !== null,
  ),
)
// 其他工具分析结果是否已上传并解析成功
const tool2Uploaded = computed(() => tool2Pairs.value !== null)

// —— 数据源持久化（后端）：刷新/返回主控台不丢数据，其他用户登录也能看到，仅「全部清空」才清除 ——
async function saveSource() {
  try {
    await api.scoring.saveSource({
      projectId: props.projectId,
      fileName: fileName.value,
      rowsJson: JSON.stringify(rows.value),
      criteriaJson: JSON.stringify({ voice: { ...criteria.voice }, visual: { ...criteria.visual } }),
    })
  } catch (e) {
    console.error('保存数据源失败', e)
  }
}

async function loadSource() {
  try {
    const r: any = await api.scoring.source(props.projectId)
    if (r?.code === 200 && r.data) {
      const d = r.data
      if (d.fileName) fileName.value = d.fileName
      if (d.rowsJson) {
        try {
          const parsed = JSON.parse(d.rowsJson)
          if (Array.isArray(parsed)) rows.value = parsed
        } catch { /* 忽略损坏的 JSON */ }
      }
      if (d.criteriaJson) {
        try {
          const parsed = JSON.parse(d.criteriaJson)
          if (parsed?.voice) criteria.voice = { ...parsed.voice }
          if (parsed?.visual) criteria.visual = { ...parsed.visual }
        } catch { /* 忽略损坏的 JSON */ }
      }
    }
  } catch (e) {
    console.error('加载数据源失败', e)
  }
}

function loadCriteria(): Criteria {
  const empty: Criteria = { voice: { zero: '', one: '', two: '' }, visual: { zero: '', one: '', two: '' } }
  try {
    const raw = localStorage.getItem(CRITERIA_KEY)
    if (!raw) return empty
    const parsed = JSON.parse(raw)
    return {
      voice: { zero: parsed.voice?.zero || '', one: parsed.voice?.one || '', two: parsed.voice?.two || '' },
      visual: { zero: parsed.visual?.zero || '', one: parsed.visual?.one || '', two: parsed.visual?.two || '' },
    }
  } catch {
    return empty
  }
}

function emptyResult(no = ''): ScoringResult {
  return { rowNo: no, visualScore: null, voiceScore: null, briefBasis: '', taskType: '', leafNode: '', evidence: '' }
}

function normalizeScore(v: any): number | null {
  const n = Number(v)
  return n === 0 || n === 1 || n === 2 ? n : null
}

function isUnsaved(no: string): boolean {
  const w = results[no]
  if (!w) return false
  const s = saved[no]
  if (!s) return true
  return (
    w.visualScore !== s.visualScore ||
    w.voiceScore !== s.voiceScore ||
    w.briefBasis !== s.briefBasis ||
    w.taskType !== s.taskType ||
    w.leafNode !== s.leafNode ||
    w.evidence !== s.evidence
  )
}

function scoreBadge(no: string): string {
  const r = results[no]
  if (!r) return ''
  return `视${r.visualScore ?? '-'} / 语${r.voiceScore ?? '-'}`
}

// 表单改动同步回 results
watch(form, (v) => {
  if (selectedNo.value) results[selectedNo.value] = { ...v }
}, { deep: true })

async function loadSaved() {
  try {
    const r: any = await api.scoring.list(props.projectId)
    if (r?.code === 200 && Array.isArray(r.data)) {
      for (const s of r.data) {
        const res: ScoringResult = {
          rowNo: s.rowNo,
          visualScore: normalizeScore(s.visualScore),
          voiceScore: normalizeScore(s.voiceScore),
          briefBasis: s.briefBasis ?? '',
          taskType: s.taskType ?? '',
          leafNode: s.leafNode ?? '',
          evidence: s.evidence ?? '',
        }
        saved[res.rowNo] = { ...res }
        // 仅当本地没有该行结果时回填，避免覆盖未保存的本地改动
        if (!results[res.rowNo]) results[res.rowNo] = { ...res }
      }
    }
  } catch (e) {
    console.error('加载已保存评分失败', e)
  }
}

function pickFile() {
  fileInput.value?.click()
}

function onFilePick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) loadFile(file)
  input.value = ''
}

function handleDrop(e: DragEvent) {
  const file = e.dataTransfer?.files?.[0]
  if (file && /\.(xlsx|xls|csv)$/i.test(file.name)) {
    loadFile(file)
  }
}

async function loadFile(file: File) {
  error.value = ''
  try {
    const data = await parseSourceFile(file)
    if (data.length === 0) {
      error.value = '文件为空或没有可解析的数据'
      return
    }
    rows.value = data
    fileName.value = file.name
    page.value = 1
    selectedNo.value = null
    selectedRow.value = null
    form.value = emptyResult()
    await saveSource()
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

async function selectRow(row: ScoringRow) {
  const no = rowNo(row)
  selectedNo.value = no
  selectedRow.value = row
  error.value = ''
  if (results[no]) {
    form.value = { ...results[no] }
    return
  }
  await generate(no, row)
}

// 调后端生成单行评分字段（不触碰表单/选中状态，供单选与批量共用）
async function fetchGenerate(no: string, row: ScoringRow): Promise<ScoringResult> {
  const r: any = await api.scoring.generate({
    row,
    voiceCriteria: criteria.voice,
    visualCriteria: criteria.visual,
  })
  if (r?.code === 200 && r.data) {
    return {
      rowNo: no,
      visualScore: normalizeScore(r.data.visualScore),
      voiceScore: normalizeScore(r.data.voiceScore),
      briefBasis: r.data.briefBasis ?? '',
      taskType: r.data.taskType ?? '',
      leafNode: r.data.leafNode ?? '',
      evidence: r.data.evidence ?? '',
    }
  }
  throw new Error(r?.msg || '生成失败')
}

async function generate(no: string, row: ScoringRow) {
  generating.value = true
  error.value = ''
  try {
    const res = await fetchGenerate(no, row)
    results[no] = res
    form.value = { ...res }
  } catch (e: any) {
    error.value = (e?.response?.data?.msg) || e?.message || String(e)
    // 降级：空白可编辑表单
    const blank = emptyResult(no)
    results[no] = blank
    form.value = { ...blank }
  } finally {
    generating.value = false
  }
}

async function saveCurrent() {
  const no = selectedNo.value
  if (!no) return
  saving.value = true
  try {
    await persist([no])
    error.value = ''
  } catch (e: any) {
    error.value = e?.response?.data?.msg || e?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

async function batchSave() {
  await persist(unsavedRows.value)
}

async function persist(nos: string[]) {
  const payload = nos.map((no) => {
    const w = results[no]
    return {
      projectId: props.projectId,
      rowNo: no,
      visualScore: w.visualScore,
      voiceScore: w.voiceScore,
      briefBasis: w.briefBasis,
      taskType: w.taskType,
      leafNode: w.leafNode,
      evidence: w.evidence,
    }
  })
  if (payload.length === 0) return
  await api.scoring.saveBatch(payload)
  for (const no of nos) {
    saved[no] = { ...results[no] }
  }
}

// —— 批量语音视觉通道分配：分批提交后端并发生成 ——
// 背景：网关单行生成耗时波动大（实测 10s~70s+），一次提交全部行会撑爆
// 单次 HTTP 请求（前端 300s / 服务器 300s 超时），导致整批失败且无进度反馈。
// 改为按 BATCH_CHUNK_SIZE 分批串行提交：每批只发一小撮行，单请求在超时内
// 必然返回，逐批更新进度；任一行失败仅记录，不中断其它行。
function runBatch() {
  if (!criteriaReady.value) {
    error.value = '请先填写完整的通道分配准则'
    return
  }
  if (rows.value.length === 0) {
    error.value = '请先导入数据'
    return
  }
  const h = new Date().getHours()
  const offPeak = h >= 18 || h < 9
  if (!offPeak) {
    offPeakPrompt.value = true
    return
  }
  startBatch()
}

function confirmBatch() {
  offPeakPrompt.value = false
  startBatch()
}

// 每批行数：配合并发度 4，单批最坏耗时≈(8/4)×180s=360s，仍低于前端 600s 超时
const BATCH_CHUNK_SIZE = 8

async function startBatch() {
  batchGenerating.value = true
  stopRequested.value = false
  error.value = ''
  // 仅处理尚未生成评分的行，避免重复消耗 token
  const todo = rows.value.filter((r) => !results[rowNo(r)])
  batchTotal.value = todo.length
  batchDone.value = 0
  let okCount = 0
  let failCount = 0
  if (todo.length === 0) {
    batchGenerating.value = false
    return
  }
  try {
    for (let start = 0; start < todo.length && !stopRequested.value; start += BATCH_CHUNK_SIZE) {
      const chunk = todo.slice(start, start + BATCH_CHUNK_SIZE)
      const r: any = await api.scoring.generateBatch({
        rows: chunk,
        voiceCriteria: criteria.voice,
        visualCriteria: criteria.visual,
        concurrency: 4,
      }, 1200000) // 单批 20 分钟上限兜底（正常远达不到）
      const list: any[] = Array.isArray(r) ? r : r?.data
      if (!Array.isArray(list) || list.length === 0) {
        throw new Error('批量生成未返回结果')
      }
      const chunkNos: string[] = []
      for (const item of list) {
        if (stopRequested.value) break
        const idx = Number(item?.index)
        const row = chunk[idx]
        if (!row) continue
        const no = rowNo(row)
        if (item?.error) {
          // 单行失败不中断整批，仅记录错误，其余行继续
          failCount++
          console.error('批量分配失败行', no, item.error)
          if (!error.value) error.value = '部分行分配失败：' + item.error
          continue
        }
        const res: ScoringResult = {
          rowNo: no,
          visualScore: normalizeScore(item?.visualScore),
          voiceScore: normalizeScore(item?.voiceScore),
          briefBasis: item?.briefBasis ?? '',
          taskType: item?.taskType ?? '',
          leafNode: item?.leafNode ?? '',
          evidence: item?.evidence ?? '',
        }
        results[no] = res
        chunkNos.push(no)
        okCount++
        batchDone.value++
      }
      // 每批结束后统一持久化一次，减少请求次数
      if (chunkNos.length > 0) {
        try {
          await persist(chunkNos)
        } catch (e) {
          console.error('分批评分保存失败', e)
        }
      }
    }
  } catch (e: any) {
    error.value = '批量分配已停止：' + (e?.response?.data?.msg || e?.message || String(e))
  }
  const summary = `批量分配完成：成功 ${okCount} 行${failCount ? `，失败 ${failCount} 行` : ''}`
  if (!error.value) error.value = summary
  else error.value += '。' + summary
  batchGenerating.value = false
}

function stopBatch() {
  stopRequested.value = true
}

// —— 全部清空：仅用户主动触发，清除已加载数据与所有评分（含后端已保存） ——
function requestClearAll() {
  if (rows.value.length === 0 && Object.keys(results).length === 0) {
    error.value = '当前没有可清空的数据'
    return
  }
  clearPrompt.value = true
}

async function confirmClearAll() {
  clearPrompt.value = false
  rows.value = []
  fileName.value = ''
  page.value = 1
  selectedNo.value = null
  selectedRow.value = null
  form.value = emptyResult()
  Object.keys(results).forEach((k) => delete results[k])
  Object.keys(saved).forEach((k) => delete saved[k])
  tool2Pairs.value = null
  tool2FileName.value = ''
  error.value = ''
  try {
    await api.scoring.clear(props.projectId)
  } catch (e) {
    console.error('清空后端数据失败', e)
  }
}

function exportFile() {
  const map = new Map(Object.entries(results).map(([k, v]) => [k, v]))
  exportScoring(rows.value, map)
}

// —— 其他工具分析结果上传 / 一致性分析 ——
function pickTool2() {
  tool2Input.value?.click()
}

function onTool2Pick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) uploadTool2(file)
  input.value = ''
}

async function uploadTool2(file: File) {
  tool2Parsing.value = true
  error.value = ''
  try {
    const map = await parseTool2File(file)
    if (map.size === 0) {
      error.value = '上传文件中没有可解析的有效评分数据（序号/视觉评分/语音评分）'
      tool2Pairs.value = null
      tool2FileName.value = ''
      return
    }
    tool2Pairs.value = map
    tool2FileName.value = file.name
  } catch (e: any) {
    error.value = e?.message || String(e)
    tool2Pairs.value = null
    tool2FileName.value = ''
  } finally {
    tool2Parsing.value = false
  }
}

function buildTool1Map(): ToolMap {
  const m = new Map<string, ScorePair>()
  for (const [no, r] of Object.entries(results)) {
    const v = normalizeScore(r?.visualScore)
    const s = normalizeScore(r?.voiceScore)
    if (v !== null && s !== null) m.set(no, [v, s])
  }
  return m
}

function runConsistency() {
  if (!tool2Pairs.value) return
  const tool1 = buildTool1Map()
  if (tool1.size === 0) {
    error.value = '尚未完成任何有效的通道分配评分'
    return
  }
  try {
    const result = computeConsistency(tool1, tool2Pairs.value)
    setConsistencyResult(result)
    router.push('/project/' + props.projectId + '/module6/result')
  } catch (e: any) {
    error.value = e?.message || String(e)
  }
}

function openCriteria() {
  criteriaDraft.voice = { ...criteria.voice }
  criteriaDraft.visual = { ...criteria.visual }
  criteriaOpen.value = true
}

function saveCriteria() {
  const v = criteriaDraft
  const allFilled = [v.voice.zero, v.voice.one, v.voice.two, v.visual.zero, v.visual.one, v.visual.two]
    .every((s) => s && s.trim().length > 0)
  if (!allFilled) {
    error.value = '请完整填写语音 0/1/2 与视觉 0/1/2 共 6 项准则定义'
    return
  }
  criteria.voice = { ...v.voice }
  criteria.visual = { ...v.visual }
  localStorage.setItem(CRITERIA_KEY, JSON.stringify(criteria))
  saveSource()
  criteriaOpen.value = false
  error.value = ''
}

// 退出：若存在未保存改动，弹出「批量保存」对话框；否则直接通知父组件离开。
function requestExit() {
  if (unsavedRows.value.length > 0) {
    closePrompt.value = true
  } else {
    emit('exit')
  }
}

async function batchSaveAndClose() {
  try {
    await batchSave()
  } catch (e: any) {
    error.value = e?.response?.data?.msg || e?.message || '批量保存失败'
    return
  }
  closePrompt.value = false
  emit('exit')
}

function discardClose() {
  Object.keys(results).forEach((k) => delete results[k])
  Object.keys(saved).forEach((k) => { results[k] = { ...saved[k] } })
  closePrompt.value = false
  emit('exit')
}

function cancelClose() {
  closePrompt.value = false
}

function onBeforeUnload(e: BeforeUnloadEvent) {
  if (unsavedRows.value.length > 0) {
    e.preventDefault()
    e.returnValue = ''
  }
}

onMounted(async () => {
  await loadSource()
  await loadSaved()
  window.addEventListener('beforeunload', onBeforeUnload)
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', onBeforeUnload)
})

// 供父组件（如 Module6 的「返回主控台」按钮）复用同一套退出校验流程
defineExpose({ requestExit })
</script>

<style scoped>
.scoring-panel {
  width: 100%;
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: linear-gradient(135deg, #050d1a 0%, #0a1628 55%, #060f1f 100%);
  color: #e2e8f0;
}
.scoring-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 18px;
  border-bottom: 1px solid #1a3a5c;
  background: linear-gradient(90deg, #050d1a 0%, #0c1f3a 50%, #050d1a 100%);
}
.scoring-toolbar-left,
.scoring-toolbar-center,
.scoring-toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.scoring-status-bar {
  margin: 0 18px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgba(239, 35, 60, 0.12);
  border: 1px solid rgba(239, 35, 60, 0.35);
  color: #ff8fa3;
  font-size: 12px;
}
.scoring-hotzone {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border: 2px dashed rgba(0, 180, 216, 0.35);
  border-radius: 8px;
  font-size: 12px;
  color: #4a7a9b;
  cursor: pointer;
  transition: all 0.2s;
  background: rgba(0, 180, 216, 0.04);
}
.scoring-hotzone:hover {
  border-color: rgba(0, 180, 216, 0.7);
  color: #00b4d8;
}
.scoring-file-chip {
  font-size: 12px;
  color: #06d6a0;
}
.scoring-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 13px;
  border-radius: 8px;
  font-size: 12px;
  cursor: pointer;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #7aadcc;
  transition: all 0.2s;
}
.scoring-btn:hover:not(:disabled) {
  color: #00b4d8;
  border-color: rgba(0, 180, 216, 0.35);
}
.scoring-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.scoring-btn-primary {
  background: linear-gradient(135deg, #00b4d8, #0077b6);
  color: #fff;
  border: none;
}
.scoring-btn-primary:hover:not(:disabled) {
  color: #fff;
  filter: brightness(1.1);
}
.scoring-btn-done {
  color: #06d6a0;
  border-color: rgba(6, 214, 160, 0.4);
  background: rgba(6, 214, 160, 0.1);
}
.scoring-btn-save {
  background: linear-gradient(135deg, #06d6a0, #04a87d);
  color: #001510;
  border: none;
}
.scoring-btn-batch {
  background: linear-gradient(135deg, #f7c948, #d9a41c);
  color: #2a1f00;
  border: none;
  font-weight: 600;
}
.scoring-btn-batch:hover:not(:disabled) {
  color: #2a1f00;
  filter: brightness(1.08);
}
.scoring-btn-stop {
  background: linear-gradient(135deg, #ef233c, #c1121f);
  color: #fff;
  border: none;
}
.scoring-btn-stop:hover:not(:disabled) {
  color: #fff;
  filter: brightness(1.08);
}
.scoring-btn-danger {
  background: rgba(239, 35, 60, 0.1);
  color: #ef233c;
  border-color: rgba(239, 35, 60, 0.4);
}
.scoring-btn-danger:hover:not(:disabled) {
  color: #ff6b7a;
  border-color: rgba(239, 35, 60, 0.6);
}

.scoring-body {
  flex: 1;
  display: flex;
  gap: 14px;
  padding: 14px 18px;
  min-height: 0;
}
.scoring-left {
  flex: 1 1 45%;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}
.scoring-right {
  flex: 1 1 55%;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  overflow: auto;
  padding: 14px;
  border: 1px solid #1a3a5c;
  border-radius: 12px;
  background: rgba(10, 22, 40, 0.5);
}
.scoring-empty {
  color: #3d6b8e;
  font-size: 13px;
  padding: 40px 20px;
  text-align: center;
}
.scoring-table-wrap {
  flex: 1;
  overflow: auto;
  border: 1px solid #1a3a5c;
  border-radius: 10px;
  background: rgba(10, 22, 40, 0.4);
}
.scoring-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.scoring-table thead th {
  position: sticky;
  top: 0;
  background: #0c1f3a;
  color: #64a8d1;
  padding: 8px 8px;
  text-align: left;
  border-bottom: 1px solid #1a3a5c;
  white-space: nowrap;
}
.scoring-table tbody td {
  padding: 7px 8px;
  border-bottom: 1px solid rgba(26, 58, 92, 0.5);
  color: #b9c9d8;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}
.scoring-table tbody tr:hover td {
  background: rgba(0, 180, 216, 0.04);
}
.scoring-table tbody tr.is-selected td {
  background: rgba(0, 180, 216, 0.1);
}
.th-op { width: 150px; }
.td-op { white-space: nowrap; }
.scoring-assign {
  padding: 5px 9px;
  border-radius: 6px;
  font-size: 11px;
  cursor: pointer;
  background: rgba(0, 180, 216, 0.12);
  color: #00b4d8;
  border: 1px solid rgba(0, 180, 216, 0.3);
  transition: all 0.2s;
}
.scoring-assign:hover:not(:disabled) {
  background: rgba(0, 180, 216, 0.24);
}
.scoring-assign:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.scoring-score-badge {
  margin-left: 6px;
  font-size: 11px;
  color: #f7c948;
}
.scoring-pagination {
  display: flex;
  align-items: center;
  gap: 12px;
  justify-content: center;
}
.scoring-page-info {
  font-size: 12px;
  color: #64a8d1;
}

.scoring-row-info {
  padding: 12px;
  border-radius: 10px;
  background: rgba(0, 180, 216, 0.06);
  border: 1px solid rgba(0, 180, 216, 0.18);
}
.scoring-row-no {
  font-family: monospace;
  font-size: 13px;
  color: #00b4d8;
}
.scoring-row-name {
  font-size: 13px;
  font-weight: 600;
  color: #e2e8f0;
  margin-top: 4px;
}
.scoring-row-cmd {
  font-size: 12px;
  color: #7aadcc;
  margin-top: 6px;
  line-height: 1.5;
}
.scoring-gen-hint {
  color: #00b4d8;
  font-size: 12px;
}
.scoring-gen-error {
  color: #ef233c;
  font-size: 12px;
  padding: 8px;
  border-radius: 6px;
  background: rgba(239, 35, 60, 0.1);
}
.scoring-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.scoring-score-row {
  display: flex;
  gap: 20px;
}
.scoring-score-group {
  flex: 1;
}
.scoring-label {
  font-size: 12px;
  color: #64a8d1;
  margin-bottom: 4px;
}
.scoring-radio-group {
  display: flex;
  gap: 8px;
  margin-top: 6px;
}
.scoring-radio {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 14px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  cursor: pointer;
  font-size: 13px;
  color: #b9c9d8;
}
.scoring-radio input {
  accent-color: #00b4d8;
}
.scoring-input {
  width: 100%;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #1a3a5c;
  background: #050d1a;
  color: #e2e8f0;
  font-size: 13px;
}
.scoring-textarea {
  width: 100%;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #1a3a5c;
  background: #050d1a;
  color: #e2e8f0;
  font-size: 13px;
  resize: vertical;
  line-height: 1.5;
}
.scoring-form-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.scoring-saved-hint {
  font-size: 12px;
  color: #06d6a0;
}

.scoring-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 10001;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
}
.scoring-modal {
  width: min(820px, 92vw);
  max-height: 88vh;
  overflow: auto;
  padding: 22px;
  border-radius: 14px;
  background: #0a1628;
  border: 1px solid #1a3a5c;
}
.scoring-modal-title {
  font-size: 16px;
  color: #e2e8f0;
  margin: 0 0 6px;
}
.scoring-modal-sub {
  font-size: 12px;
  color: #64a8d1;
  margin: 0 0 14px;
  line-height: 1.6;
}
.scoring-criteria-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.scoring-criteria-grid h4 {
  font-size: 13px;
  color: #00b4d8;
  margin: 0 0 10px;
}
.scoring-criteria-item {
  display: block;
  font-size: 12px;
  color: #b9c9d8;
  margin-bottom: 10px;
}
.scoring-criteria-item textarea {
  width: 100%;
  margin-top: 4px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #1a3a5c;
  background: #050d1a;
  color: #e2e8f0;
  font-size: 12px;
  resize: vertical;
}
.scoring-modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 16px;
}
.scoring-file-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 50vh;
  overflow: auto;
}
.scoring-file-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid #1a3a5c;
  cursor: pointer;
  font-size: 13px;
  color: #b9c9d8;
  transition: all 0.2s;
}
.scoring-file-item:hover {
  border-color: rgba(0, 180, 216, 0.5);
  background: rgba(0, 180, 216, 0.06);
}
.scoring-file-item.is-target {
  border-color: rgba(6, 214, 160, 0.5);
  background: rgba(6, 214, 160, 0.06);
}
.scoring-file-tag {
  margin-left: auto;
  font-size: 11px;
  color: #06d6a0;
  border: 1px solid rgba(6, 214, 160, 0.4);
  padding: 1px 6px;
  border-radius: 4px;
}
</style>
