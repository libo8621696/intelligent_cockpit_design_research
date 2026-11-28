import { reactive } from 'vue'

/** 噪声音频片段频谱分析页面的入参（从「驾驶舱噪声库」表格点击音频片段链接时写入） */
export interface NoiseAnalysisTarget {
  recordingId: string
  phase: string
  windowStart: string
  windowEnd: string
  channel: 'ch1' | 'ch2'
  seq: number
  rowNo: number
  time: string
  audioUrl: string
  /** 三张频谱图的前缀（后端返回），如 /spectra/noise/recording_4_ch1/recording_4_ch1_seg0001 */
  spectrumUrl: string
}

/**
 * 频谱分析页面入参在内存中传递（页面刷新时由 URL query 兜底：
 * recording / ch / seq / time / audio / spectrum 均可从路由 query 还原，见 ModuleNoiseSpectrum.vue）。
 */
export const noiseAnalysisStore = reactive({
  target: null as NoiseAnalysisTarget | null,

  set(t: NoiseAnalysisTarget) {
    this.target = t
  },

  clear() {
    this.target = null
  },
})

/** 三张频谱图的文件名（与 tools/noise_spectrum/plot_noise_clip.py 输出一致） */
export const SPECTRUM_FIGURES = [
  'LAmax_with_time.png',
  'SPLA_at_LAmax_time.png',
  'SPLA_narrowband.png',
] as const
