<template>
  <div class="module">
    <div class="mod-header" style="background: linear-gradient(135deg, #062a3a 0%, #04141d 100%); border-color: #3a6ea5;">
      <div class="mod-header-left">
        <button class="btn" @click="$router.push('/project/' + $route.params.projectId)" style="background:rgba(88,166,255,0.12); color:#58a6ff; border-color:rgba(88,166,255,0.3)">← 返回主控台</button>
        <div>
          <div style="font-size:11px; color:#3d6ea5">MODULE 07 · COCKPIT NOISE LIBRARY</div>
          <div style="font-size:14px; color:#e2e8f0">驾驶舱噪声库软件工具</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#58a6ff">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 8a5 5 0 0 0-5 5v5a5 5 0 0 0 10 0v-5a5 5 0 0 0-5-5z"/><path d="M12 8V3"/><path d="M6 20h12"/></svg>
          数据存于后端 SQLite · 音频片段本地播放
        </div>
      </div>
    </div>

    <!-- 检索工具栏：最左侧为飞行阶段/状态选择，中间为选择噪声文件 -->
    <div class="selector-bar">
      <div class="selector-group">
        <label class="selector-label">飞行阶段/状态选择</label>
        <select class="selector" :value="selectedPhase" @change="onPhaseChange" :disabled="loading">
          <option value="">请选择飞行阶段/状态</option>
          <option v-for="p in flightPhases" :key="p.label" :value="p.label">{{ p.label }}</option>
        </select>
      </div>
      <div class="selector-sep">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#3d6ea5" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
      </div>
      <div class="selector-group">
        <label class="selector-label">选择噪声文件</label>
        <select
          class="selector"
          :value="selectedRecording"
          :disabled="!selectedPhase || loading"
          @change="onRecordingChange"
        >
          <option value="">{{ selectedPhase ? '请选择噪声文件' : '请先选择飞行阶段/状态' }}</option>
          <option v-for="rec in currentPhaseRecordings" :key="rec" :value="rec">{{ rec }}</option>
        </select>
      </div>
      <div v-if="selectedRecording" class="selector-status">
        <span class="badge" style="background:rgba(88,166,255,0.12); color:#58a6ff">{{ selectedRecording }}</span>
        <span class="badge" style="background:rgba(6,214,160,0.12); color:#06d6a0">{{ rows.length }} 行</span>
      </div>
    </div>

    <!-- 主界面区域：选中录音后的逐行关联表格（首列为全局唯一序号ID） -->
    <div class="tab-content">
      <div v-if="loading" class="empty-state card">
        <div style="font-size:13px; color:#7aadcc; margin-top:10px">正在从后端 SQLite 加载序号ID数据…</div>
      </div>

      <div v-else-if="!selectedRecording" class="empty-state card">
        <svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="#3d6ea5" stroke-width="1.5"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>
        <div style="font-size:13px; color:#7aadcc; margin-top:10px">请先在左侧选择「飞行阶段/状态」，再选择对应的「噪声文件」以加载序号ID飞行参数关联数据</div>
      </div>

      <div v-else class="card table-card">
        <div class="table-title-row">
          <div style="display:flex; align-items:center; gap:8px; color:#58a6ff; font-size:12px">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
            {{ selectedRecording }} · 噪声声压级·转速·飞行参数关联数据（共 {{ rows.length }} 行）
          </div>
          <div style="display:flex; align-items:center; gap:12px; font-size:11px">
            <span style="color:#3d6ea5">飞行阶段/状态：</span>
            <span class="badge" style="background:rgba(247,127,0,0.12); color:#f77f00">{{ recordingMeta.phase }}</span>
            <span style="color:#3d6ea5">对齐飞行时间窗：</span>
            <span class="badge" style="background:rgba(0,180,216,0.12); color:#00b4d8">{{ recordingMetaWindow }}</span>
            <span style="color:#3d6ea5">节距：</span>
            <span class="badge" style="background:rgba(114,9,183,0.12); color:#b48aea">5 s</span>
          </div>
        </div>
        <div class="table-scroll" @scroll="onTableScroll">
          <table class="data-table">
            <thead>
              <tr>
                <th rowspan="2">序号ID<div class="th-unit">SEQ</div></th>
                <th colspan="3">1 通道噪声</th>
                <th colspan="3">2 通道噪声</th>
                <th colspan="2">发动机低压转速</th>
                <th colspan="2">飞行姿态</th>
                <th colspan="3">空速</th>
                <th colspan="2">温度</th>
                <th colspan="2">飞行高度</th>
              </tr>
              <tr>
                <th>1通道噪声音频片段</th>
                <th>1通道等效声级<div class="th-unit">LAeq_ch1</div></th>
                <th>1通道峰值声级<div class="th-unit">LApeak_ch1</div></th>
                <th>2通道噪声音频片段</th>
                <th>2通道等效声级<div class="th-unit">LAeq_ch2</div></th>
                <th>2通道峰值声级<div class="th-unit">LApeak_ch2</div></th>
                <th>左发低压转速<div class="th-unit">N1_L %</div></th>
                <th>右发低压转速<div class="th-unit">N1_R %</div></th>
                <th>俯仰<div class="th-unit">°</div></th>
                <th>滚转<div class="th-unit">°</div></th>
                <th>修正空速<div class="th-unit">CAS kt</div></th>
                <th>真实空速<div class="th-unit">TAS kt</div></th>
                <th>马赫数<div class="th-unit">Mach</div></th>
                <th>静温<div class="th-unit">SAT ℃</div></th>
                <th>全温<div class="th-unit">TAT ℃</div></th>
                <th>气压高度<div class="th-unit">ft</div></th>
                <th>绝对高度GNSS<div class="th-unit">ft MSL</div></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in rows" :key="row.seq || i">
                <td class="cell-time">{{ row.seq }}</td>
                <td class="cell-audio">
                  <a
                    v-if="row.ch1Audio"
                    href="javascript:void(0)"
                    class="audio-link"
                    :class="{ 'audio-link-active': currentAudio === row.ch1Audio }"
                    @click.prevent="playClip(row, 'ch1')"
                    title="点击播放该行 1 通道噪声片段（5 s），并跳转到频谱分析页面"
                  >▶ {{ clipName(row.ch1Audio) }}</a>
                  <span v-else class="cell-muted">-</span>
                </td>
                <td class="cell-spl">{{ row.laeqCh1 }}</td>
                <td class="cell-spl">{{ row.lpeakCh1 }}</td>
                <td class="cell-audio">
                  <a
                    v-if="row.ch2Audio"
                    href="javascript:void(0)"
                    class="audio-link"
                    :class="{ 'audio-link-active': currentAudio === row.ch2Audio }"
                    @click.prevent="playClip(row, 'ch2')"
                    title="点击播放该行 2 通道噪声片段（5 s），并跳转到频谱分析页面"
                  >▶ {{ clipName(row.ch2Audio) }}</a>
                  <span v-else class="cell-muted">-</span>
                </td>
                <td class="cell-spl">{{ row.laeqCh2 }}</td>
                <td class="cell-spl">{{ row.lpeakCh2 }}</td>
                <td>{{ row.n1L }}</td>
                <td>{{ row.n1R }}</td>
                <td>{{ row.pitch }}</td>
                <td>{{ row.roll }}</td>
                <td>{{ row.cas }}</td>
                <td>{{ row.tas }}</td>
                <td>{{ row.mach }}</td>
                <td>{{ row.sat }}</td>
                <td>{{ row.tat }}</td>
                <td>{{ row.pressureAlt }}</td>
                <td>{{ row.absAlt }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- 底部噪声音频播放进度条由 Layout 中的全局组件 NoisePlayerBar 统一渲染（跨页面保持播放） -->
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/api/modules'
import { noiseAnalysisStore } from '@/stores/noiseAnalysis'
import { noisePlayer } from '@/stores/noisePlayer'

interface NoiseLibraryRowData {
  seq: number
  rowNo: number
  time: string
  ch1Audio: string | null
  ch1Spectrum: string | null
  laeqCh1: string
  lpeakCh1: string
  ch2Audio: string | null
  ch2Spectrum: string | null
  laeqCh2: string
  lpeakCh2: string
  n1L: string
  n1R: string
  pitch: string
  roll: string
  cas: string
  tas: string
  mach: string
  sat: string
  tat: string
  pressureAlt: string
  absAlt: string
}

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const flightPhases = ref<{ id: number; label: string; sortOrder: number; recordings: string[] }[]>([])
const selectedPhase = ref('')
const selectedRecording = ref('')

const rows = ref<NoiseLibraryRowData[]>([])
const recordingMeta = ref<{ id: string; label: string; phase: string; windowStart: string; windowEnd: string }>({
  id: '', label: '', phase: '', windowStart: '', windowEnd: '',
})

const recordingMetaWindow = computed(() =>
  recordingMeta.value.windowStart && recordingMeta.value.windowEnd
    ? recordingMeta.value.windowStart + ' ~ ' + recordingMeta.value.windowEnd
    : ''
)

/** 当前飞行阶段下的可选择噪声文件列表 */
const currentPhaseRecordings = computed(() => {
  const phase = flightPhases.value.find(p => p.label === selectedPhase.value)
  return phase ? phase.recordings : []
})

function clipName(url: string): string {
  const seg = url.split('/').pop() || url
  return seg.replace(/\.wav$/, '')
}

// ===================== 相位/录音加载 =====================

async function loadPhases() {
  loading.value = true
  try {
    const res: any = await api.noiseLibrary.phases()
    if (res && res.code === 200 && Array.isArray(res.data)) {
      flightPhases.value = res.data
    }
  } catch (e) {
    console.error('[NoiseLibrary] 加载飞行阶段失败:', e)
  } finally {
    loading.value = false
  }
}

async function loadRecording(recordingId: string) {
  loading.value = true
  try {
    const res: any = await api.noiseLibrary.recordingRows(recordingId)
    if (res && res.code === 200 && res.data) {
      const meta = res.data.recording
      recordingMeta.value = {
        id: meta.id || '',
        label: meta.label || recordingId,
        phase: meta.phase || '',
        windowStart: meta.windowStart || '',
        windowEnd: meta.windowEnd || '',
      }
      rows.value = (res.data.rows || []).map((r: any) => ({
        seq: r.seq,
        rowNo: r.rowNo,
        time: r.time,
        ch1Audio: r.ch1Audio,
        ch1Spectrum: r.ch1Spectrum,
        laeqCh1: r.laeqCh1,
        lpeakCh1: r.lpeakCh1,
        ch2Audio: r.ch2Audio,
        ch2Spectrum: r.ch2Spectrum,
        laeqCh2: r.laeqCh2,
        lpeakCh2: r.lpeakCh2,
        n1L: r.n1L,
        n1R: r.n1R,
        pitch: r.pitch,
        roll: r.roll,
        cas: r.cas,
        tas: r.tas,
        mach: r.mach,
        sat: r.sat,
        tat: r.tat,
        pressureAlt: r.pressureAlt,
        absAlt: r.absAlt,
      }))
    }
  } catch (e) {
    console.error(`[NoiseLibrary] 加载录音 ${recordingId} 失败:`, e)
    rows.value = []
  } finally {
    loading.value = false
  }
}

function onPhaseChange(e: Event) {
  selectedPhase.value = (e.target as HTMLSelectElement).value
  // 更换飞行阶段后，清空已选噪声文件
  selectedRecording.value = ''
  rows.value = []
  closePlayer()
}

function onRecordingChange(e: Event) {
  selectedRecording.value = (e.target as HTMLSelectElement).value
  closePlayer()
  if (selectedRecording.value) {
    loadRecording(selectedRecording.value)
  } else {
    rows.value = []
  }
}

// ===================== 噪声音频播放（全局播放条） =====================

/** 当前正在播放/装载的片段 URL（用于表格链接高亮） */
const currentAudio = computed(() => noisePlayer.url || null)

function playClip(row: NoiseLibraryRowData, channel: 'ch1' | 'ch2') {
  const url = channel === 'ch1' ? row.ch1Audio : row.ch2Audio
  if (!url) return
  const spectrumUrl = channel === 'ch1' ? row.ch1Spectrum : row.ch2Spectrum
  // ① 先装载到全局播放条（界面最下方出现进度条并自动播放）；
  // ② 再跳转到频谱分析新页面——播放条挂在 Layout 上，跳转后继续播放、不中断。
  noisePlayer.open(
    {
      audioUrl: url,
      title: `${selectedRecording.value} · ${channel === 'ch1' ? '1 通道' : '2 通道'}`,
      subtitle: `序号ID ${row.seq} · 时刻 ${row.time} · 片段 ${clipName(url)}`,
    },
    true,
  )
  if (spectrumUrl) {
    noiseAnalysisStore.set({
      recordingId: selectedRecording.value,
      phase: recordingMeta.value.phase,
      windowStart: recordingMeta.value.windowStart,
      windowEnd: recordingMeta.value.windowEnd,
      channel,
      seq: row.seq,
      rowNo: row.rowNo,
      time: row.time,
      audioUrl: url,
      spectrumUrl,
    })
  }
  navigateToSpectrum(url, spectrumUrl, row, channel)
}

/** 跳转到频谱分析页面；query 参数用于页面刷新后还原（未生成频谱图时也带参数，页面会提示）。 */
function navigateToSpectrum(
  url: string,
  spectrumUrl: string | null,
  row: NoiseLibraryRowData,
  channel: 'ch1' | 'ch2',
) {
  const projectId = route.params.projectId as string
  router.push({
    path: `/project/${projectId}/moduleNoise/spectrum`,
    query: {
      recording: selectedRecording.value,
      phase: recordingMeta.value.phase,
      windowStart: recordingMeta.value.windowStart,
      windowEnd: recordingMeta.value.windowEnd,
      ch: channel,
      seq: String(row.seq),
      rowNo: String(row.rowNo),
      time: row.time,
      audio: url,
      spectrum: spectrumUrl || '',
    },
  })
}

function closePlayer() {
  noisePlayer.close()
}

function onTableScroll() {
  // 预留：将来如需在滚动时同步吸顶或懒加载，可在此处理
}

// ===================== 从频谱分析页返回时恢复选中状态 =====================
// 频谱分析页「返回驾驶舱噪声库」会带 ?recording=recording_X，据此重新选中阶段并加载表格。
async function restoreFromQuery() {
  const recording = route.query.recording as string | undefined
  if (!recording) return
  if (!flightPhases.value.length) await loadPhases()
  const phase = flightPhases.value.find(p => p.recordings.includes(recording))
  if (!phase) return
  selectedPhase.value = phase.label
  selectedRecording.value = recording
  await loadRecording(recording)
}

async function init() {
  await loadPhases()
  await restoreFromQuery()
}

init()
</script>

<style scoped>
.module { display: flex; flex-direction: column; gap: 14px; }
.mod-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 20px; border-radius: 12px; border: 1px solid;
}
.mod-header-left { display: flex; align-items: center; gap: 12px; }
.mod-header-right { display: flex; align-items: center; gap: 10px; }
.tab-content { flex: 1; overflow: auto; }

.selector-bar {
  display: flex; align-items: flex-end; gap: 14px;
  padding: 14px 20px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: 12px;
}
.selector-group { display: flex; flex-direction: column; gap: 6px; min-width: 280px; }
.selector-label {
  font-size: 12px; color: #7aadcc;
  letter-spacing: 0.02em;
}
.selector {
  height: 36px;
  padding: 0 10px;
  border-radius: 8px;
  font-size: 13px;
  color: #e2e8f0;
  background: rgba(0,20,40,0.7);
  border: 1px solid #1a3a5c;
  cursor: pointer;
  transition: all 0.2s;
  appearance: none;
  background-image: linear-gradient(45deg, transparent 50%, #58a6ff 50%), linear-gradient(135deg, #58a6ff 50%, transparent 50%);
  background-position: calc(100% - 16px) 50%, calc(100% - 11px) 50%;
  background-size: 5px 5px;
  background-repeat: no-repeat;
  padding-right: 28px;
}
.selector:hover:not(:disabled) { border-color: rgba(88,166,255,0.5); }
.selector:focus { outline: none; border-color: #58a6ff; box-shadow: 0 0 0 3px rgba(88,166,255,0.15); }
.selector:disabled {
  color: #4a7a9b; cursor: not-allowed; opacity: 0.6;
  border-color: rgba(26,58,92,0.5);
}
.selector option { background: #0a1628; color: #e2e8f0; }
.selector-sep { display: flex; align-items: center; padding-bottom: 6px; }
.selector-status { display: flex; align-items: center; gap: 8px; padding-bottom: 6px; }

.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 4px; padding: 60px 20px;
  border-style: dashed;
}
.table-card { display: flex; flex-direction: column; gap: 12px; }
.table-title-row {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
}
.table-scroll {
  max-height: 560px;
  overflow: auto;
  border: 1px solid rgba(26,58,92,0.5);
  border-radius: 8px;
}
table.data-table { width: 100%; border-collapse: collapse; font-size: 12px; }
table.data-table th {
  text-align: center;
  padding: 6px 10px;
  background: #0a2033;
  color: #9fc6e2;
  border-bottom: 1px solid #1a3a5c;
  border-right: 1px solid rgba(26,58,92,0.35);
  white-space: nowrap;
}
table.data-table th:last-child { border-right: none; }
table.data-table thead tr:first-child th {
  position: static;
  background: #0c2440;
  color: #c9dff1;
  font-size: 11px;
  letter-spacing: 0.02em;
  border-bottom: 1px solid #1a3a5c;
}
table.data-table thead tr:last-child th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #0a2033;
  color: #9fc6e2;
  font-size: 12px;
}
table.data-table td {
  text-align: center;
  padding: 6px 10px;
  border-bottom: 1px solid rgba(26,58,92,0.4);
  border-right: 1px solid rgba(26,58,92,0.2);
  color: #c9dff1;
  white-space: nowrap;
}
table.data-table td:last-child { border-right: none; }
table.data-table tbody tr:hover td { background: rgba(88,166,255,0.05); }
.cell-time { font-family: 'SFMono-Regular', Consolas, monospace; color: #58a6ff; }
.cell-spl { font-family: 'SFMono-Regular', Consolas, monospace; color: #06d6a0; }
.cell-muted { color: #4a7a9b; }
.cell-audio { padding: 4px 6px; }
.audio-link {
  display: inline-flex; align-items: center; gap: 4px;
  color: #4cc9f0;
  font-size: 11px;
  font-family: 'SFMono-Regular', Consolas, monospace;
  text-decoration: none;
  cursor: pointer;
  padding: 2px 8px;
  border: 1px solid rgba(76,201,240,0.35);
  border-radius: 10px;
  white-space: nowrap;
  transition: all 0.15s;
}
.audio-link:hover { background: rgba(76,201,240,0.12); border-color: rgba(76,201,240,0.7); }
.audio-link-active { background: rgba(76,201,240,0.18); border-color: #4cc9f0; color: #e0fbff; }
.th-unit { font-size: 9px; color: #3d6ea5; font-weight: 400; margin-top: 1px; }

</style>
