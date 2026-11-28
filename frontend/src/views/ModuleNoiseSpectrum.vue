<template>
  <div class="module">
    <div class="mod-header">
      <div class="mod-header-left">
        <button class="btn" @click="goBack" style="background:rgba(88,166,255,0.12); color:#58a6ff; border-color:rgba(88,166,255,0.3)">← 返回驾驶舱噪声库</button>
        <div>
          <div style="font-size:11px; color:#3d6ea5">MODULE 07 · COCKPIT NOISE SPECTRUM ANALYSIS</div>
          <div style="font-size:14px; color:#e2e8f0">噪声音频片段频谱分析</div>
        </div>
      </div>
      <div class="mod-header-right">
        <div style="display:flex; align-items:center; gap:6px; font-size:12px; color:#58a6ff">
          频谱图口径：《驾驶舱噪声频谱分析与飞行参数对齐分析报告-20260923》
        </div>
      </div>
    </div>

    <div v-if="!target" class="empty-state card">
      <div style="font-size:13px; color:#7aadcc">缺少片段参数：请从「驾驶舱噪声库」表格中点击「噪声音频片段」链接进入本页。</div>
    </div>

    <template v-else>
      <!-- 片段信息条 -->
      <div class="info-bar card">
        <div class="info-item">
          <span class="info-label">噪声文件</span>
          <span class="badge" style="background:rgba(88,166,255,0.12); color:#58a6ff">{{ target.recordingId }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">飞行阶段/状态</span>
          <span class="badge" style="background:rgba(247,127,0,0.12); color:#f77f00">{{ target.phase || '-' }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">通道</span>
          <span class="badge" style="background:rgba(6,214,160,0.12); color:#06d6a0">{{ target.channel === 'ch1' ? '1 通道' : '2 通道' }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">序号ID</span>
          <span class="badge" style="background:rgba(114,9,183,0.14); color:#b48aea">{{ target.seq }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">时刻</span>
          <span class="mono" style="color:#9fc6e2">{{ target.time }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">对齐时间窗</span>
          <span class="mono" style="color:#9fc6e2">{{ target.windowStart }} ~ {{ target.windowEnd }}</span>
        </div>
        <div class="info-item">
          <span class="info-label">片段</span>
          <span class="mono" style="color:#4cc9f0">{{ clipName }}</span>
        </div>
        <div class="info-item info-actions">
          <button class="btn" @click="noisePlayer.toggle()">{{ noisePlayer.playing ? '暂停 ❚❚' : '播放 ▶' }}</button>
        </div>
      </div>

      <!-- 三张频谱图 -->
      <div class="figure-list">
        <figure v-for="fig in figures" :key="fig.name" class="figure-card card">
          <figcaption class="figure-caption">
            <div class="figure-title">{{ fig.title }}</div>
            <div class="figure-desc">{{ fig.desc }}</div>
          </figcaption>
          <div class="figure-body" :class="{ 'figure-loading': figStates[fig.name] === 'loading' }">
            <img
              v-show="figStates[fig.name] !== 'error'"
              :src="fig.url"
              :alt="fig.title"
              @load="onImgLoad(fig.name)"
              @error="onImgError(fig.name)"
            />
            <div v-if="figStates[fig.name] === 'loading'" class="figure-placeholder">正在加载频谱图…</div>
            <div v-else-if="figStates[fig.name] === 'error'" class="figure-placeholder figure-error">
              频谱图不存在：{{ fig.url }}<br />
              请在后端运行 <code>python3 tools/noise_spectrum/plot_noise_clip.py --all</code> 生成后刷新。
            </div>
          </div>
        </figure>
      </div>

      <!-- 底部噪声音频播放进度条由 Layout 中的全局组件 NoisePlayerBar 统一渲染：
           从噪声库跳转而来时沿用同一条播放器继续播放，刷新本页时按 URL 参数重新装载。 -->
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { noiseAnalysisStore, SPECTRUM_FIGURES, type NoiseAnalysisTarget } from '@/stores/noiseAnalysis'
import { noisePlayer } from '@/stores/noisePlayer'

const route = useRoute()
const router = useRouter()

/** 页面入参：优先内存 store；刷新后从 URL query 还原 */
const target = computed<NoiseAnalysisTarget | null>(() => {
  if (noiseAnalysisStore.target) return noiseAnalysisStore.target
  const q = route.query
  if (!q.audio || !q.spectrum) return null
  return {
    recordingId: String(q.recording || ''),
    phase: String(q.phase || ''),
    windowStart: String(q.windowStart || ''),
    windowEnd: String(q.windowEnd || ''),
    channel: q.ch === 'ch2' ? 'ch2' : 'ch1',
    seq: Number(q.seq || 0),
    rowNo: Number(q.rowNo || 0),
    time: String(q.time || ''),
    audioUrl: String(q.audio),
    spectrumUrl: String(q.spectrum),
  }
})

const clipName = computed(() => {
  const url = target.value?.audioUrl || ''
  return (url.split('/').pop() || '').replace(/\.wav$/, '')
})

interface FigureDef {
  name: string
  title: string
  desc: string
  url: string
}

/** 三张图与《报告》图 2/3/4 对应：时间历程 / LAmax 1/3 倍频程谱 / LAmax 窄带 FFT 谱 */
const figures = computed<FigureDef[]>(() => {
  const base = target.value?.spectrumUrl || ''
  const defs = [
    {
      title: 'A 计权声压级时间历程图',
      desc: '横轴时间（0~5 s），纵轴 A 计权声压级 dB(A)；蓝线为 LA(t)，红点标注 LAmax（数值与时刻），灰线为 LAmin，橙色框为 LAmax 时刻 0.5 s 频谱分析窗。',
    },
    {
      title: 'LAmax 时刻的 1/3 倍频程 A 计权声压级谱',
      desc: '横轴频率（对数 20 Hz~20 kHz），纵轴 dB；蓝色带圆点曲线为 LAmax 时刻 0.5 s 分析窗内 31 个标准 1/3 倍频程频带的 A 计权声压级（矩形窗 FFT，频带能量求和）。',
    },
    {
      title: 'LAmax 时刻的窄带（FFT）A 计权声压级谱',
      desc: '横轴频率（对数 20~10000 Hz），纵轴 dB；橙色曲线为 LAmax 时刻汉宁窗 FFT、频率分辨率 2 Hz 的逐频点谱，用于辨识旋转机械的离散线谱/谐波。',
    },
  ]
  return defs.map((d, i) => ({
    ...d,
    name: SPECTRUM_FIGURES[i],
    url: `${base}/${SPECTRUM_FIGURES[i]}`,
  }))
})

const figStates = ref<Record<string, 'loading' | 'ok' | 'error'>>(
  Object.fromEntries(SPECTRUM_FIGURES.map(n => [n, 'loading']))
)

function onImgLoad(name: string) {
  figStates.value[name] = 'ok'
}

function onImgError(name: string) {
  figStates.value[name] = 'error'
}

// ===================== 片段播放（全局播放条） =====================

/**
 * 从噪声库跳转而来时，全局播放条已经在播放同一片段，保持现状即可（不重头播）；
 * 直接刷新本页 / 从 URL 还原时，则把片段装载到全局播放条并自动播放。
 */
function ensurePlayer() {
  const t = target.value
  if (!t || noisePlayer.url === t.audioUrl) return
  // 只有从噪声库表格点进来（内存 store 中有同一片段）才自动播放；
  // 直接输入 URL / 刷新页面时没有用户手势，浏览器会拦截自动播放，
  // 因此只装载片段，提示用户点击 ▶（避免误报“音频设备不可用”）。
  const fromLibraryClick = noiseAnalysisStore.target?.audioUrl === t.audioUrl
  noisePlayer.open(
    {
      audioUrl: t.audioUrl,
      title: `${t.recordingId} · ${t.channel === 'ch1' ? '1 通道' : '2 通道'} · 序号ID ${t.seq}`,
      subtitle: `片段 ${clipName.value} · 时刻 ${t.time}`,
    },
    fromLibraryClick,
  )
}

onMounted(ensurePlayer)
watch(() => target.value?.audioUrl, ensurePlayer)

function goBack() {
  const projectId = route.params.projectId as string
  // 带回录音编号：返回后可自动恢复「飞行阶段 + 噪声文件」的选中状态与表格数据
  router.push({
    path: `/project/${projectId}/moduleNoise`,
    query: target.value?.recordingId ? { recording: target.value.recordingId } : {},
  })
}
</script>

<style scoped>
.module { display: flex; flex-direction: column; gap: 14px; }
.mod-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 20px; border-radius: 12px;
  background: linear-gradient(135deg, #062a3a 0%, #04141d 100%);
  border: 1px solid #3a6ea5;
}
.mod-header-left { display: flex; align-items: center; gap: 12px; }
.mod-header-right { display: flex; align-items: center; gap: 10px; }

.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 4px; padding: 60px 20px;
  border-style: dashed;
}

.info-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 10px 22px;
  padding: 12px 20px;
}
.info-item { display: flex; align-items: center; gap: 6px; }
.info-label { font-size: 12px; color: #3d6ea5; }
.info-actions { margin-left: auto; }
.mono { font-family: 'SFMono-Regular', Consolas, monospace; font-size: 12px; }

.figure-list { display: flex; flex-direction: column; gap: 14px; }
.figure-card { margin: 0; padding: 14px 18px 18px; }
.figure-caption { margin-bottom: 10px; }
.figure-title { font-size: 14px; font-weight: 600; color: #c9dff1; }
.figure-desc { margin-top: 4px; font-size: 12px; line-height: 1.6; color: #7aadcc; }
.figure-body {
  position: relative;
  min-height: 120px;
  display: flex; align-items: center; justify-content: center;
  background: #ffffff;
  border: 1px solid rgba(26,58,92,0.5);
  border-radius: 8px;
  overflow: hidden;
}
.figure-body img { display: block; width: 100%; height: auto; }
.figure-placeholder {
  padding: 24px;
  font-size: 12px;
  color: #4a7a9b;
  background: #f5f8fb;
  text-align: center;
  width: 100%;
}
.figure-error { color: #b3261e; word-break: break-all; }
.figure-error code { font-size: 11px; background: rgba(0,0,0,0.05); padding: 1px 4px; border-radius: 3px; }

</style>
