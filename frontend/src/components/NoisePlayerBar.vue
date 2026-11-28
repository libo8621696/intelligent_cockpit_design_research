<template>
  <div v-if="noisePlayer.url" class="noise-player" role="region" aria-label="噪声音频片段播放器">
    <audio
      ref="audioEl"
      :src="noisePlayer.url"
      preload="auto"
      @play="onPlay"
      @pause="noisePlayer.playing = false"
      @timeupdate="onTimeUpdate"
      @loadedmetadata="onLoadedMetadata"
      @ended="onEnded"
      @error="onAudioError"
    ></audio>

    <div class="player-info">
      <button
        class="player-toggle"
        type="button"
        :title="noisePlayer.playing ? '暂停' : '播放'"
        @click="noisePlayer.toggle()"
      >
        <svg v-if="!noisePlayer.playing" width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>
        <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg>
      </button>
      <div class="player-text">
        <div class="player-title">{{ noisePlayer.title }}</div>
        <div class="player-sub">{{ noisePlayer.subtitle }}</div>
      </div>
    </div>

    <div class="player-progress">
      <span class="player-time mono">{{ fmtPlayTime(noisePlayer.currentTime) }}</span>
      <input
        type="range"
        class="player-slider"
        min="0"
        :max="noisePlayer.duration || 5"
        step="0.01"
        :value="noisePlayer.currentTime"
        @input="onSeek"
      />
      <span class="player-time mono">{{ fmtPlayTime(noisePlayer.duration || 5) }}</span>
    </div>

    <div v-if="noisePlayer.error" class="player-error" role="alert">{{ noisePlayer.error }}</div>
    <div v-else-if="noisePlayer.notice" class="player-notice">{{ noisePlayer.notice }}</div>

    <button class="player-toggle" type="button" title="关闭播放器" @click="noisePlayer.close()">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
    </button>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import {
  attachNoisePlayerAudio, describeAudioPlayError, fmtPlayTime, noisePlayer,
} from '@/stores/noisePlayer'

const audioEl = ref<HTMLAudioElement | null>(null)

// <audio> 受 v-if 控制：首次装载片段时才有 DOM，故用 watch 而不是只在 onMounted 注册。
watch(audioEl, el => attachNoisePlayerAudio(el), { immediate: true, flush: 'post' })

onBeforeUnmount(() => {
  audioEl.value?.pause()
  attachNoisePlayerAudio(null)
  noisePlayer.close()
})

/**
 * open() 会自增 playToken；此时 <audio> 的 :src 已更新，
 * 等下一帧渲染完成后 load()，再按 autoPlay 决定是否自动播放。
 * 浏览器自动播放策略拦截时静默忽略，用户点播放键即可。
 */
watch(
  () => noisePlayer.playToken,
  async () => {
    const a = audioEl.value
    if (!a || !noisePlayer.url) return
    await nextTick()
    attachNoisePlayerAudio(a)
    a.load()
    if (noisePlayer.autoPlay) {
      a.play().catch((err) => {
        noisePlayer.playing = false
        const name = (err as { name?: string } | null)?.name
        if (name === 'NotAllowedError') {
          // 自动播放被浏览器策略拦截：不是错误，提示用户点播放即可
          noisePlayer.notice = '浏览器已阻止自动播放，请点击 ▶ 播放（与音频设备无关）'
          noisePlayer.error = ''
        } else {
          const msg = describeAudioPlayError(err)
          if (msg) {
            noisePlayer.error = msg
            noisePlayer.notice = ''
          }
        }
      })
    }
  }
)

function onPlay() {
  noisePlayer.playing = true
  noisePlayer.error = ''
  noisePlayer.notice = ''
}

function onTimeUpdate() {
  const a = audioEl.value
  if (a) noisePlayer.currentTime = a.currentTime
}

function onLoadedMetadata() {
  const a = audioEl.value
  if (a) noisePlayer.duration = Number.isFinite(a.duration) ? a.duration : 5
}

function onEnded() {
  noisePlayer.playing = false
  noisePlayer.currentTime = noisePlayer.duration || 5
}

/**
 * <audio> 的 error 事件：按 MediaError.code 给出准确原因，并异步用 HEAD
 * 探测真实 HTTP 状态（区分 404 / 502 / 代理丢响应头）。
 */
function onAudioError() {
  const code = audioEl.value?.error?.code
  const messages: Record<number, string> = {
    1: '音频播放被中止（MEDIA_ERR_ABORTED）',
    2: '音频网络加载失败（MEDIA_ERR_NETWORK），请检查 /audio 代理与后端 8081',
    3: '音频解码失败（MEDIA_ERR_DECODE），片段文件可能损坏',
    4: '音频地址无效或格式不支持（MEDIA_ERR_SRC_NOT_SUPPORTED），片段可能 404',
  }
  noisePlayer.notice = ''
  noisePlayer.error = (code && messages[code]) || '音频加载失败（未知原因）'
  // 进一步探测 HTTP 状态，覆盖上面的初始提示
  noisePlayer.diagnoseSource()
}

function onSeek(e: Event) {
  const v = Number((e.target as HTMLInputElement).value)
  if (!Number.isNaN(v)) noisePlayer.seek(v)
}
</script>

<style scoped>
.noise-player {
  position: fixed;
  left: 24px;
  right: 24px;
  bottom: 14px;
  z-index: 60;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 18px;
  background: linear-gradient(135deg, rgba(10,26,46,0.98) 0%, rgba(6,20,36,0.98) 100%);
  border: 1px solid #1a3a5c;
  border-radius: 12px;
  box-shadow: 0 -6px 24px rgba(0,0,0,0.45);
  backdrop-filter: blur(6px);
}
.player-info { display: flex; align-items: center; gap: 10px; min-width: 0; }
.player-toggle {
  flex-shrink: 0;
  width: 32px; height: 32px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%;
  border: 1px solid rgba(88,166,255,0.5);
  background: rgba(88,166,255,0.12);
  color: #58a6ff;
  cursor: pointer;
  transition: all 0.15s;
}
.player-toggle:hover { background: rgba(88,166,255,0.25); }
.player-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.player-title { font-size: 13px; color: #e2e8f0; font-weight: 500; }
.player-sub {
  font-size: 11px; color: #7aadcc;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.player-progress { display: flex; align-items: center; gap: 8px; flex: 1; max-width: 560px; }
.player-slider { flex: 1; accent-color: #58a6ff; height: 4px; cursor: pointer; }
.player-time { font-size: 11px; color: #9fc6e2; min-width: 34px; text-align: center; }
.mono { font-family: 'SFMono-Regular', Consolas, monospace; }
.player-error {
  padding: 4px 12px;
  font-size: 11px;
  color: #ff9e9e;
  background: rgba(230,57,70,0.12);
  border: 1px solid rgba(230,57,70,0.35);
  border-radius: 6px;
  white-space: nowrap;
}
.player-notice {
  padding: 4px 12px;
  font-size: 11px;
  color: #9fd8ff;
  background: rgba(88,166,255,0.10);
  border: 1px solid rgba(88,166,255,0.30);
  border-radius: 6px;
  white-space: nowrap;
}
</style>
