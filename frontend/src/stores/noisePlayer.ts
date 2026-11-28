import { reactive } from 'vue'

/**
 * 噪声音频片段全局播放器（单例）。
 *
 * 需求（2026-10-26）：点击「驾驶舱噪声库」表格中的噪声音频片段链接后，
 *   ① 界面最下方出现可播放/可拖拽的进度条；
 *   ② 同时跳转到「噪声音频片段频谱分析」新页面。
 * 若播放器放在模块页面内部，路由跳转时组件被卸载，进度条与播放都会中断。
 * 因此把 <audio> 与进度条抽成全局组件（components/NoisePlayerBar.vue，挂在 Layout.vue），
 * 播放状态放本 store：跨页面保持播放，两个页面共用同一条进度条。
 */

export interface NoisePlayerSource {
  /** wav 片段地址，如 /audio/noise/recording_4_ch1/recording_4_ch1_seg0001.wav */
  audioUrl: string
  /** 主标题，如 "recording_4 · 1 通道" */
  title: string
  /** 副标题，如 "序号ID 1 · 时刻 10:04:00 · 片段 recording_4_ch1_seg0001" */
  subtitle?: string
}

/** 由 NoisePlayerBar.vue 注册的 <audio> 元素（非响应式，避免被 Vue 代理） */
let audioEl: HTMLAudioElement | null = null

/**
 * 把浏览器的播放失败原因翻译成可操作的提示。
 *
 * 注意：`HTMLMediaElement.play()` 的拒绝原因通常**与本地声卡无关**：
 * - NotAllowedError   → 浏览器自动播放策略拦截（需要用户点击）；
 * - NotSupportedError → 片段地址 404 / 代理失效 / 格式不支持；
 * - AbortError        → 用户暂停/切换片段导致的正常中止，无需提示。
 */
export function describeAudioPlayError(err: unknown): string {
  const e = err as { name?: string; message?: string } | null
  switch (e?.name) {
    case 'NotAllowedError':
      return '浏览器已阻止自动播放，请点击 ▶ 播放（与音频设备无关）'
    case 'NotSupportedError':
      return '音频片段无法播放：地址无效（404）或格式不支持，请检查后端 /audio/noise/** 是否可访问'
    case 'AbortError':
      return ''
    default:
      return `音频播放失败${e?.name ? '（' + e.name + '）' : ''}${e?.message ? '：' + e.message : ''}`
  }
}

export function attachNoisePlayerAudio(el: HTMLAudioElement | null) {
  audioEl = el
}

export const noisePlayer = reactive({
  url: '',
  title: '',
  subtitle: '',
  playing: false,
  currentTime: 0,
  duration: 0,
  /** 真正的错误（红字） */
  error: '',
  /** 非错误提示（蓝字），如“点击播放”“浏览器阻止自动播放” */
  notice: '',
  /** 每次 open() 自增，NoisePlayerBar 监听它来执行 load()+play() */
  playToken: 0,
  autoPlay: true,

  /** 装载并（可选）自动播放一个片段；同一片段重复点击只重新播放，不重置元信息。 */
  open(src: NoisePlayerSource, autoPlay = true) {
    const same = this.url === src.audioUrl
    this.url = src.audioUrl
    this.title = src.title
    this.subtitle = src.subtitle || ''
    this.error = ''
    this.notice = autoPlay ? '' : '片段已装载，点击 ▶ 开始播放'
    if (!same) {
      this.currentTime = 0
      this.duration = 0
    }
    this.autoPlay = autoPlay
    this.playToken += 1
  },

  toggle() {
    const a = audioEl
    if (!a || !this.url) return
    if (a.paused) {
      a.play().then(() => {
        this.notice = ''
        this.error = ''
      }).catch((err) => {
        const msg = describeAudioPlayError(err)
        if (!msg) return
        if ((err as { name?: string } | null)?.name === 'NotAllowedError') {
          // 自动播放/手势判定问题：提示而非报错
          this.notice = msg
          this.error = ''
        } else {
          this.error = msg
          this.notice = ''
        }
      })
    } else {
      a.pause()
    }
  },

  /**
   * 音频元素报错时进一步区分原因：用 HEAD 探测片段 URL 的真实 HTTP 状态，
   * 避免把“404 / 代理没生效”误报成“声卡/耳机没接”。
   */
  async diagnoseSource() {
    if (!this.url) return
    const url = this.url
    try {
      const res = await fetch(url, { method: 'HEAD', cache: 'no-store' })
      if (this.url !== url) return // 诊断期间用户已切换片段
      if (res.ok) {
        this.error = `音频元素加载失败，但片段地址可访问（HTTP ${res.status}）；`
          + '若使用 5173 端口访问，请确认已更新 serve-dist.mjs（需转发 Range/Content-Range 响应头）'
      } else {
        this.error = `音频片段不可访问（HTTP ${res.status} ${res.statusText}）：${url}`
      }
    } catch {
      if (this.url !== url) return
      this.error = `音频片段无法加载（网络错误 / 后端 8081 未启动）：${url}`
    }
  },

  seek(sec: number) {
    const a = audioEl
    if (!a) return
    const v = Math.max(0, Math.min(sec, this.duration || sec))
    a.currentTime = v
    this.currentTime = v
  },

  /** 关闭播放器：停止播放并清空底部进度条。 */
  close() {
    const a = audioEl
    if (a) {
      a.pause()
      a.removeAttribute('src')
      a.load()
    }
    this.url = ''
    this.title = ''
    this.subtitle = ''
    this.playing = false
    this.currentTime = 0
    this.duration = 0
    this.error = ''
    this.notice = ''
  },
})

/** 秒 → mm:ss */
export function fmtPlayTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) sec = 0
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(1, '0')}:${String(s).padStart(2, '0')}`
}
