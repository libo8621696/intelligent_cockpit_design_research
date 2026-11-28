<template>
  <div class="tn-page">
    <div class="tn-header">
      <div>
        <h2>基于需求文本的驾驶舱噪声生成</h2>
        <p>输入一段任务场景需求文字，由 ONNX 文本条件模型生成 5 s 双通道驾驶舱噪声音频及其实测声谱图 / A 计权 1/3 倍频程谱。</p>
      </div>
      <div class="tn-status" :class="statusClass">
        <span class="dot"></span>{{ statusText }}
      </div>
    </div>

    <div class="tn-card">
      <div class="tn-label">任务场景需求文字</div>
      <textarea v-model="text" class="tn-textarea" rows="3" maxlength="600"
        placeholder="现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节"></textarea>
      <div class="tn-examples">
        <span>示例：</span>
        <button v-for="(ex, i) in examples" :key="i" class="tn-chip" @click="text = ex">{{ ex }}</button>
      </div>
      <div class="tn-controls">
        <label>时长
          <select v-model.number="duration">
            <option :value="3">3 s</option>
            <option :value="5">5 s</option>
            <option :value="10">10 s</option>
            <option :value="20">20 s</option>
          </select>
        </label>
        <label>相位种子
          <input v-model.number="seed" type="number" min="0" max="999999" />
        </label>
        <span class="tn-hint">同一种子 + 同一段文字 → 完全可复现的噪声纹理</span>
        <button class="tn-primary" :disabled="loading || !text.trim()" @click="generate">
          {{ loading ? '生成中…' : '生成噪声音频与频谱' }}
        </button>
      </div>
      <div v-if="error" class="tn-error">{{ error }}</div>
    </div>

    <div v-if="result" class="tn-results">
      <div class="tn-card">
        <div class="tn-section-title">
          <span>生成结果</span>
          <span class="tn-meta">{{ result.sample_rate }} Hz · 24 bit · 2 ch · {{ result.duration_sec?.toFixed(2) }} s · {{ result.elapsed_ms?.toFixed(0) }} ms · {{ result.model }}</span>
        </div>
        <div class="tn-summary">
          <div class="tn-kpi"><span>飞行阶段</span><b>{{ stageLabel(result.stage) }}</b></div>
          <div class="tn-kpi"><span>混合 LAeq</span><b>{{ result.leq.total.toFixed(2) }} dB(A)</b></div>
          <div class="tn-kpi"><span>气动 / 发动机 / 环控</span><b>{{ result.leq.aero.toFixed(1) }} / {{ result.leq.engine.toFixed(1) }} / {{ result.leq.hvac.toFixed(1) }}</b></div>
        </div>
        <div class="tn-stated">
          <b>文字中明确给出并被模型采用的字段：</b>
          <span v-if="!stated.length" class="tn-muted">（无，全部由模型按场景语义推断）</span>
          <span v-for="(v, k) in statedObj" :key="k" class="tn-tag">{{ keyLabel(String(k)) }} = {{ Number(v).toFixed(Number(v) > 1000 ? 0 : 2) }}</span>
        </div>
        <div class="tn-player">
          <audio v-if="audioUrl" :src="audioUrl" controls preload="auto" style="width:100%"></audio>
          <div class="tn-downloads">
            <button class="tn-btn" @click="download('wav')">下载 WAV</button>
            <button class="tn-btn" @click="download('spectrogram')">下载声谱图</button>
            <button class="tn-btn" @click="download('third_octave')">下载 1/3 倍频程图</button>
            <button class="tn-btn" @click="download('json')">下载参数 JSON</button>
          </div>
        </div>
      </div>

      <div class="tn-grid">
        <div class="tn-card">
          <div class="tn-section-title">声谱图（Spectrogram）</div>
          <img v-if="result.spectrogram_png_base64" class="tn-img" :src="pngSrc(result.spectrogram_png_base64)" alt="声谱图" />
        </div>
        <div class="tn-card">
          <div class="tn-section-title">A 计权 1/3 倍频程谱</div>
          <img v-if="result.third_octave_png_base64" class="tn-img" :src="pngSrc(result.third_octave_png_base64)" alt="1/3 倍频程谱" />
          <div class="tn-band-table">
            <span v-for="(c, i) in result.third_octave_centers" :key="i" class="tn-band">
              {{ c >= 1000 ? (c / 1000) + 'k' : c }}Hz <em>{{ Number(result.third_octave_db[i]).toFixed(1) }}</em>
            </span>
          </div>
        </div>
      </div>

      <div class="tn-card">
        <div class="tn-section-title">融合后的 12 维飞行 / 声学参数</div>
        <div class="tn-param-grid">
          <div v-for="(v, k) in result.params" :key="k" class="tn-param">
            <span>{{ keyLabel(String(k)) }}</span><b>{{ Number(v).toFixed(2) }}</b>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import request from '@/api/request'

const text = ref('现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节')
const duration = ref(5)
const seed = ref(0)
const loading = ref(false)
const error = ref('')
const result = ref<any>(null)
const audioUrl = ref('')
const healthy = ref<boolean | null>(null)

const examples = [
  '现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节',
  '巡航阶段，高度35000英尺，马赫数0.78，修正空速270节，平飞',
  '下降进近，高度3000英尺，修正空速180节，起落架放下',
  '地面滑行，发动机慢车，空速20节',
]

const KEY_LABELS: Record<string, string> = {
  leq: 'LAeq (dB)', N1: 'N1 (%)', N2: 'N2 (%)', pitch: '俯仰角 (°)', roll: '滚转角 (°)',
  ias: '修正空速 CAS (kt)', tas: '真空速 TAS (kt)', mach: '马赫数', sat: '静温 SAT (°C)',
  tat: '总温 TAT (°C)', hp: '气压高度 (ft)', alt: '绝对高度 (ft)',
}
const STAGE_LABELS: Record<string, string> = {
  ground: '地面', takeoff_climb: '起飞/大推力爬升', cruise: '巡航', descent_approach: '下降进近',
}
function keyLabel(k: string) { return KEY_LABELS[k] || k }
function stageLabel(s: string) { return STAGE_LABELS[s] || s }
function pngSrc(b64: string) { return 'data:image/png;base64,' + b64 }

const statusText = computed(() => {
  if (healthy.value === null) return '正在检测推理服务…'
  return healthy.value ? '推理服务就绪' : '推理服务未就绪'
})
const statusClass = computed(() => ({ ok: healthy.value === true, bad: healthy.value === false }))
const stated = computed(() => Object.entries(result.value?.stated_by_text || {}))
const statedObj = computed(() => Object.fromEntries(stated.value))

async function checkHealth() {
  try {
    await request.get('/textNoise/health')
    healthy.value = true
  } catch (e) {
    healthy.value = false
  }
}
checkHealth()

async function generate() {
  loading.value = true
  error.value = ''
  try {
    const res: any = await request.post('/textNoise/synthesize/json', {
      text: text.value.trim(), duration_sec: Number(duration.value), seed: Number(seed.value),
    })
    if (res && res.audio_wav_base64) {
      result.value = res
      setAudio(res.audio_wav_base64)
      healthy.value = true
    } else {
      error.value = '返回结果缺少音频数据：' + JSON.stringify(res).slice(0, 200)
    }
  } catch (e: any) {
    const msg = e?.response?.data?.msg || e?.response?.data?.error || e?.message || '未知错误'
    error.value = '生成失败：' + msg + '。若提示 503，请在部署机执行 bash /opt/cockpit-text-noise/start.sh'
  } finally {
    loading.value = false
  }
}

function setAudio(b64: string) {
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  const bin = atob(b64)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  audioUrl.value = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' }))
}

function download(kind: string) {
  if (!result.value) return
  const map: Record<string, { b64: string; name: string; mime: string }> = {
    wav: { b64: result.value.audio_wav_base64, name: 'cockpit_noise.wav', mime: 'audio/wav' },
    spectrogram: { b64: result.value.spectrogram_png_base64, name: 'spectrogram.png', mime: 'image/png' },
    third_octave: { b64: result.value.third_octave_png_base64, name: 'third_octave.png', mime: 'image/png' },
  }
  let href = ''
  if (kind === 'json') {
    const payload = { ...result.value }
    delete payload.audio_wav_base64
    delete payload.spectrogram_png_base64
    delete payload.third_octave_png_base64
    href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' }))
    saveLink(href, 'cockpit_noise_params.json')
    return
  }
  const item = map[kind]
  if (!item) return
  href = 'data:' + item.mime + ';base64,' + item.b64
  saveLink(href, item.name)
}
function saveLink(href: string, name: string) {
  const a = document.createElement('a')
  a.href = href
  a.download = name
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}
onBeforeUnmount(() => { if (audioUrl.value) URL.revokeObjectURL(audioUrl.value) })
</script>

<style scoped>
.tn-page { padding: 20px 24px 40px; color: #cfe3f7; display: flex; flex-direction: column; gap: 16px; }
.tn-header { display: flex; justify-content: space-between; align-items: flex-start; gap: 20px; }
.tn-header h2 { margin: 0 0 6px; font-size: 20px; color: #e8f4ff; font-weight: 600; }
.tn-header p { margin: 0; font-size: 13px; color: #8aa8c6; max-width: 900px; line-height: 1.7; }
.tn-status { white-space: nowrap; font-size: 12px; padding: 6px 12px; border-radius: 20px; border: 1px solid #2a4a6b; background: #0d2036; }
.tn-status .dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 6px; background: #f7c948; }
.tn-status.ok { color: #06d6a0; border-color: #067a5f; }
.tn-status.ok .dot { background: #06d6a0; }
.tn-status.bad { color: #ff8a8a; border-color: #7a3030; }
.tn-status.bad .dot { background: #ff6b6b; }
.tn-card { background: linear-gradient(180deg, #0c1e33 0%, #0a1828 100%); border: 1px solid #1d3a58; border-radius: 12px; padding: 16px 18px; }
.tn-label { font-size: 13px; color: #9fc3e6; margin-bottom: 8px; }
.tn-textarea { width: 100%; box-sizing: border-box; background: #071524; border: 1px solid #24527c; border-radius: 8px; color: #e8f4ff; padding: 12px; font-size: 14px; line-height: 1.6; resize: vertical; font-family: inherit; }
.tn-textarea:focus { outline: none; border-color: #00b4d8; }
.tn-examples { margin-top: 10px; font-size: 12px; color: #6f90ad; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.tn-chip { background: #10263e; border: 1px solid #27486b; color: #9fc3e6; border-radius: 14px; padding: 4px 10px; font-size: 11px; cursor: pointer; max-width: 520px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tn-chip:hover { border-color: #00b4d8; color: #fff; }
.tn-controls { display: flex; align-items: center; gap: 16px; margin-top: 16px; flex-wrap: wrap; font-size: 12px; color: #9fc3e6; }
.tn-controls label { display: flex; align-items: center; gap: 6px; }
.tn-controls select, .tn-controls input { background: #071524; border: 1px solid #24527c; color: #e8f4ff; border-radius: 6px; padding: 6px 8px; font-size: 12px; }
.tn-controls input { width: 90px; }
.tn-hint { color: #6f90ad; }
.tn-primary { margin-left: auto; background: linear-gradient(90deg, #0077b6, #00b4d8); color: #fff; border: none; border-radius: 8px; padding: 9px 20px; font-size: 13px; cursor: pointer; }
.tn-primary:disabled { opacity: .5; cursor: not-allowed; }
.tn-error { margin-top: 12px; background: #35171c; border: 1px solid #7a3030; color: #ffb3b3; border-radius: 8px; padding: 10px 12px; font-size: 12px; }
.tn-section-title { display: flex; justify-content: space-between; align-items: baseline; font-size: 14px; color: #e8f4ff; margin-bottom: 12px; font-weight: 600; }
.tn-meta { font-size: 11px; color: #6f90ad; font-weight: 400; }
.tn-summary { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.tn-kpi { flex: 1; min-width: 180px; background: #071524; border: 1px solid #1d3a58; border-radius: 8px; padding: 10px 12px; }
.tn-kpi span { display: block; font-size: 11px; color: #6f90ad; margin-bottom: 6px; }
.tn-kpi b { font-size: 15px; color: #48c9f0; }
.tn-stated { font-size: 12px; color: #9fc3e6; margin-bottom: 14px; line-height: 2; }
.tn-tag { display: inline-block; background: #0b3a3a; border: 1px solid #0a6b6b; color: #5ee0c8; border-radius: 4px; padding: 2px 8px; margin: 0 4px; font-family: monospace; }
.tn-muted { color: #6f90ad; }
.tn-player audio { margin-bottom: 10px; }
.tn-downloads { display: flex; gap: 8px; flex-wrap: wrap; }
.tn-btn { background: #10263e; border: 1px solid #27486b; color: #9fc3e6; border-radius: 6px; padding: 6px 12px; font-size: 11px; cursor: pointer; }
.tn-btn:hover { border-color: #00b4d8; color: #fff; }
.tn-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.tn-img { width: 100%; border-radius: 6px; border: 1px solid #1d3a58; display: block; background: #071524; }
.tn-band-table { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 4px; max-height: 92px; overflow: auto; }
.tn-band { font-size: 10px; color: #7fa6c8; background: #071524; border: 1px solid #16324d; border-radius: 3px; padding: 2px 5px; font-family: monospace; }
.tn-band em { color: #48c9f0; font-style: normal; }
.tn-param-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
.tn-param { background: #071524; border: 1px solid #16324d; border-radius: 6px; padding: 8px 10px; }
.tn-param span { display: block; font-size: 10px; color: #6f90ad; margin-bottom: 4px; }
.tn-param b { font-size: 13px; color: #cfe3f7; font-family: monospace; }
@media (max-width: 1100px) { .tn-grid { grid-template-columns: 1fr; } .tn-param-grid { grid-template-columns: repeat(2, 1fr); } }
</style>
