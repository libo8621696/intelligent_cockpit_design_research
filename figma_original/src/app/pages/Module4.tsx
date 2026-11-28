import { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import {
  Mic,
  Database,
  Play,
  Square,
  Download,
  ArrowLeft,
  RefreshCw,
  Volume2,
  FileText,
  TrendingUp,
  AlertCircle,
  CheckCircle,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
  Legend,
  ScatterChart,
  Scatter,
  AreaChart,
  Area,
} from "recharts";

const ACCENT = "#06d6a0";
const BG_CARD = "rgba(0, 30, 20, 0.65)";
const BORDER = "#003322";

const tabs = ["噪声数据库", "语音识别模型", "性能评估", "综合分析报告"];

const noiseDatabase = [
  { id: "N-001", name: "发动机噪声 (起飞)", snr: 5, freq: "80-8000Hz", samples: 340, category: "发动机", level: "高" },
  { id: "N-002", name: "舱内环境噪声 (巡航)", snr: 18, freq: "100-5000Hz", samples: 520, category: "环境", level: "中" },
  { id: "N-003", name: "气动噪声 (高速)", snr: 8, freq: "200-10000Hz", samples: 280, category: "气动", level: "高" },
  { id: "N-004", name: "PACK系统噪声", snr: 22, freq: "50-3000Hz", samples: 190, category: "系统", level: "低" },
  { id: "N-005", name: "通讯系统背景噪声", snr: 15, freq: "300-4000Hz", samples: 410, category: "通讯", level: "中" },
  { id: "N-006", name: "告警声+环境混合", snr: 3, freq: "100-12000Hz", samples: 160, category: "复合", level: "极高" },
];

const recognitionModels = [
  { id: "M-001", name: "WhisperLarge-Aviation", type: "Transformer", params: "1.5B", lang: "中/英", finetuned: true, wer: 4.2, latency: 320 },
  { id: "M-002", name: "AviationASR-LSTM", type: "LSTM+CTC", params: "180M", lang: "中文", finetuned: true, wer: 6.8, latency: 150 },
  { id: "M-003", name: "ConformerCTC-Base", type: "Conformer", params: "600M", lang: "多语言", finetuned: false, wer: 9.1, latency: 280 },
  { id: "M-004", name: "DeepSpeech2-Cockpit", type: "RNN-T", params: "350M", lang: "英文", finetuned: true, wer: 5.6, latency: 210 },
];

const snrWerData = [
  { snr: -5, WL: 22.4, AA: 35.1, CC: 42.6, DS: 28.9 },
  { snr: 0, WL: 15.2, AA: 24.8, CC: 31.4, DS: 20.1 },
  { snr: 5, WL: 9.8, AA: 16.3, CC: 22.7, DS: 13.5 },
  { snr: 10, WL: 6.1, AA: 10.4, CC: 15.2, DS: 8.9 },
  { snr: 15, WL: 4.2, AA: 7.1, CC: 10.8, DS: 6.2 },
  { snr: 20, WL: 3.1, AA: 5.4, CC: 8.2, DS: 4.7 },
  { snr: 25, WL: 2.6, AA: 4.3, CC: 6.9, DS: 3.8 },
  { snr: 30, WL: 2.2, AA: 3.8, CC: 6.1, DS: 3.2 },
];

const noiseFreqData = [
  { freq: "80Hz", energy: 85 },
  { freq: "200Hz", energy: 72 },
  { freq: "500Hz", energy: 48 },
  { freq: "1kHz", energy: 38 },
  { freq: "2kHz", energy: 55 },
  { freq: "4kHz", energy: 62 },
  { freq: "8kHz", energy: 44 },
  { freq: "12kHz", energy: 28 },
];

const evalProgressData = [
  { batch: "批次1", processed: 340, wer: 5.2, cer: 2.1, rtf: 0.32 },
  { batch: "批次2", processed: 680, wer: 4.8, cer: 1.9, rtf: 0.31 },
  { batch: "批次3", processed: 1020, wer: 4.5, cer: 1.8, rtf: 0.30 },
  { batch: "批次4", processed: 1360, wer: 4.3, cer: 1.7, rtf: 0.32 },
  { batch: "批次5", processed: 1700, wer: 4.2, cer: 1.6, rtf: 0.31 },
  { batch: "批次6", processed: 2040, wer: 4.1, cer: 1.6, rtf: 0.30 },
  { batch: "批次7", processed: 2380, wer: 3.9, cer: 1.5, rtf: 0.29 },
  { batch: "批次8", processed: 2840, wer: 3.8, cer: 1.4, rtf: 0.28 },
];

export function Module4() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(0);
  const [evaluating, setEvaluating] = useState(false);
  const [evalProgress, setEvalProgress] = useState(0);
  const [selectedNoise, setSelectedNoise] = useState<string | null>("N-001");
  const [selectedModel, setSelectedModel] = useState("M-001");
  const [audioPlaying, setAudioPlaying] = useState(false);

  const startEvaluation = () => {
    setEvaluating(true);
    setEvalProgress(0);
    const interval = setInterval(() => {
      setEvalProgress((p) => {
        if (p >= 100) { clearInterval(interval); setEvaluating(false); return 100; }
        return p + 2;
      });
    }, 100);
  };

  const levelColor = (l: string) => {
    const map: Record<string, string> = { "极高": "#ef233c", "高": "#f77f00", "中": "#f7c948", "低": "#06d6a0" };
    return map[l] || "#4a7a9b";
  };

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 rounded-xl"
        style={{ background: "linear-gradient(135deg, #003322 0%, #001510 100%)", border: "1px solid #04a87d" }}>
        <div className="flex items-center gap-3">
          <button onClick={() => navigate("/")} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
            style={{ background: "rgba(6,214,160,0.12)", color: ACCENT, border: "1px solid rgba(6,214,160,0.3)" }}>
            <ArrowLeft size={13} /> 返回主控台
          </button>
          <div>
            <div className="text-xs" style={{ color: "#047a5a" }}>MODULE 04 · VOICE INTERACTION CONSTRAINT ANALYSIS</div>
            <div className="text-sm" style={{ color: "#e2e8f0" }}>驾驶舱语音交互约束分析工具</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs">
            <Mic size={13} style={{ color: ACCENT }} />
            <span style={{ color: ACCENT }}>语音分析引擎 v3.1 就绪</span>
          </div>
          <button onClick={startEvaluation} disabled={evaluating}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "linear-gradient(135deg, #06d6a0, #04a87d)", color: "#001510" }}>
            {evaluating ? <RefreshCw size={13} className="animate-spin" /> : <Play size={13} />}
            {evaluating ? `评估中 ${evalProgress}%` : "启动性能评估"}
          </button>
          <button className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(6,214,160,0.12)", color: ACCENT, border: "1px solid rgba(6,214,160,0.3)" }}>
            <Download size={13} /> 导出报告
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 rounded-xl" style={{ background: "rgba(0,15,10,0.8)", border: `1px solid ${BORDER}` }}>
        {tabs.map((t, i) => (
          <button key={t} onClick={() => setActiveTab(i)} className="flex-1 py-2 rounded-lg text-xs transition-all"
            style={{
              background: activeTab === i ? "linear-gradient(135deg, #003322, #002218)" : "transparent",
              color: activeTab === i ? ACCENT : "#1a6b4a",
              border: activeTab === i ? `1px solid ${ACCENT}44` : "1px solid transparent",
            }}>
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto">
        {/* Tab 0: 噪声数据库 */}
        {activeTab === 0 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Database size={14} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>噪声数据库 — 共 {noiseDatabase.length} 个噪声类别</span>
                </div>
                <div className="flex gap-2 text-xs">
                  <span className="px-2 py-0.5 rounded" style={{ background: "rgba(239,35,60,0.12)", color: "#ef233c" }}>极高危 1</span>
                  <span className="px-2 py-0.5 rounded" style={{ background: "rgba(247,127,0,0.12)", color: "#f77f00" }}>高噪 2</span>
                  <span className="px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.12)", color: ACCENT }}>低噪 1</span>
                </div>
              </div>
              <div className="flex flex-col gap-2 overflow-auto">
                {noiseDatabase.map((n) => (
                  <div key={n.id}
                    onClick={() => setSelectedNoise(n.id === selectedNoise ? null : n.id)}
                    className="rounded-xl p-4 cursor-pointer transition-all"
                    style={{
                      background: selectedNoise === n.id ? "rgba(6,214,160,0.08)" : "rgba(0,30,20,0.4)",
                      border: `1px solid ${selectedNoise === n.id ? ACCENT + "55" : "rgba(0,80,50,0.4)"}`,
                    }}>
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-mono" style={{ color: ACCENT }}>{n.id}</span>
                        <span className="text-xs" style={{ color: "#e2e8f0" }}>{n.name}</span>
                        <span className="text-xs px-1.5 py-0.5 rounded" style={{ background: `${levelColor(n.level)}18`, color: levelColor(n.level) }}>{n.level}噪声</span>
                      </div>
                      <div className="flex items-center gap-3 text-xs">
                        <span style={{ color: "#1a6b4a" }}>{n.samples} 样本</span>
                        <button onClick={(e) => { e.stopPropagation(); setAudioPlaying(!audioPlaying); }}
                          className="flex items-center gap-1 px-2 py-1 rounded" style={{ background: "rgba(6,214,160,0.12)", color: ACCENT }}>
                          {audioPlaying && selectedNoise === n.id ? <Square size={10} /> : <Volume2 size={10} />}
                          {audioPlaying && selectedNoise === n.id ? "停止" : "试听"}
                        </button>
                      </div>
                    </div>
                    <div className="grid grid-cols-3 gap-3 text-xs">
                      <div>
                        <span style={{ color: "#1a6b4a" }}>SNR: </span>
                        <span style={{ color: n.snr < 10 ? "#ef233c" : n.snr < 18 ? "#f77f00" : ACCENT }}>{n.snr} dB</span>
                      </div>
                      <div>
                        <span style={{ color: "#1a6b4a" }}>频率范围: </span>
                        <span style={{ color: "#7aadcc" }}>{n.freq}</span>
                      </div>
                      <div>
                        <span style={{ color: "#1a6b4a" }}>类别: </span>
                        <span style={{ color: "#7aadcc" }}>{n.category}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>噪声频谱分析</div>
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart data={noiseFreqData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#003322" />
                    <XAxis dataKey="freq" tick={{ fontSize: 9, fill: "#1a6b4a" }} />
                    <YAxis tick={{ fontSize: 9, fill: "#1a6b4a" }} />
                    <Tooltip contentStyle={{ background: "#001510", border: "1px solid #003322", borderRadius: 8, fontSize: 11 }} />
                    <Bar dataKey="energy" name="能量(dB)" fill={ACCENT} radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="rounded-xl p-4 flex-1" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>数据库统计</div>
                <div className="flex flex-col gap-3">
                  {[
                    { label: "总样本数", value: "1,900", color: ACCENT },
                    { label: "平均SNR", value: "11.8 dB", color: "#f77f00" },
                    { label: "频率覆盖", value: "50-12000Hz", color: "#00b4d8" },
                    { label: "录制环境", value: "6类", color: "#7209b7" },
                    { label: "总时长", value: "28.4小时", color: ACCENT },
                  ].map((m) => (
                    <div key={m.label} className="flex justify-between">
                      <span className="text-xs" style={{ color: "#1a6b4a" }}>{m.label}</span>
                      <span className="text-xs font-semibold" style={{ color: m.color }}>{m.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 1: 语音识别模型 */}
        {activeTab === 1 && (
          <div className="grid grid-cols-2 gap-4 h-full">
            {recognitionModels.map((model) => (
              <div key={model.id}
                onClick={() => setSelectedModel(model.id)}
                className="rounded-xl p-5 cursor-pointer transition-all flex flex-col gap-3"
                style={{
                  background: selectedModel === model.id ? "rgba(6,214,160,0.08)" : BG_CARD,
                  border: `1px solid ${selectedModel === model.id ? ACCENT + "55" : BORDER}`,
                }}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl flex items-center justify-center"
                      style={{ background: "rgba(6,214,160,0.12)", border: "1px solid rgba(6,214,160,0.25)" }}>
                      <Mic size={18} style={{ color: ACCENT }} />
                    </div>
                    <div>
                      <div className="text-xs" style={{ color: "#e2e8f0" }}>{model.name}</div>
                      <div className="text-xs" style={{ color: "#1a6b4a" }}>{model.id} · {model.type}</div>
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    {model.finetuned && (
                      <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.15)", color: ACCENT }}>航空微调</span>
                    )}
                    {selectedModel === model.id && (
                      <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.25)", color: ACCENT }}>已选择</span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  {[
                    { label: "参数量", value: model.params },
                    { label: "支持语言", value: model.lang },
                    { label: "WER", value: `${model.wer}%`, color: model.wer < 5 ? ACCENT : model.wer < 8 ? "#f77f00" : "#ef233c" },
                    { label: "推理延迟", value: `${model.latency}ms`, color: model.latency < 200 ? ACCENT : "#f77f00" },
                  ].map((p) => (
                    <div key={p.label} className="rounded-lg p-2" style={{ background: "rgba(0,30,20,0.5)", border: "1px solid rgba(0,80,50,0.3)" }}>
                      <div className="text-xs" style={{ color: "#1a6b4a" }}>{p.label}</div>
                      <div className="text-sm font-semibold" style={{ color: p.color || "#7aadcc" }}>{p.value}</div>
                    </div>
                  ))}
                </div>
                <div>
                  <div className="flex justify-between text-xs mb-1">
                    <span style={{ color: "#1a6b4a" }}>词错率 (WER) 评级</span>
                    <span style={{ color: ACCENT }}>{model.wer}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div className="h-full rounded-full" style={{ width: `${100 - model.wer * 3}%`, background: `linear-gradient(90deg, ${ACCENT}, #00b4d8)` }} />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Tab 2: 性能评估 */}
        {activeTab === 2 && (
          <div className="flex flex-col gap-4 h-full">
            {evaluating && (
              <div className="rounded-xl p-4" style={{ background: "rgba(6,214,160,0.06)", border: "1px solid rgba(6,214,160,0.25)" }}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2 text-xs">
                    <RefreshCw size={13} className="animate-spin" style={{ color: ACCENT }} />
                    <span style={{ color: ACCENT }}>正在评估 WhisperLarge-Aviation 语音识别性能...</span>
                  </div>
                  <span className="text-xs" style={{ color: ACCENT }}>{evalProgress}% · 已处理 {Math.floor(evalProgress * 28.4)} 样本</span>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                  <div className="h-full rounded-full transition-all" style={{ width: `${evalProgress}%`, background: `linear-gradient(90deg, ${ACCENT}, #00b4d8)` }} />
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>WER vs SNR 性能曲线 (4种模型对比)</div>
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={snrWerData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#003322" />
                    <XAxis dataKey="snr" label={{ value: "SNR (dB)", position: "insideBottom", offset: -2, fill: "#1a6b4a", fontSize: 10 }} tick={{ fontSize: 10, fill: "#1a6b4a" }} />
                    <YAxis label={{ value: "WER (%)", angle: -90, position: "insideLeft", fill: "#1a6b4a", fontSize: 10 }} tick={{ fontSize: 10, fill: "#1a6b4a" }} />
                    <Tooltip contentStyle={{ background: "#001510", border: "1px solid #003322", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10 }} />
                    <Line type="monotone" dataKey="WL" name="Whisper-Aviation" stroke={ACCENT} strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="AA" name="AviationASR" stroke="#f77f00" strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="CC" name="ConformerCTC" stroke="#7209b7" strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="DS" name="DeepSpeech2" stroke="#00b4d8" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>WER随样本批次变化趋势</div>
                <ResponsiveContainer width="100%" height={220}>
                  <AreaChart data={evalProgressData}>
                    <defs>
                      <linearGradient id="werGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={ACCENT} stopOpacity={0.3} />
                        <stop offset="95%" stopColor={ACCENT} stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#003322" />
                    <XAxis dataKey="batch" tick={{ fontSize: 10, fill: "#1a6b4a" }} />
                    <YAxis tick={{ fontSize: 10, fill: "#1a6b4a" }} />
                    <Tooltip contentStyle={{ background: "#001510", border: "1px solid #003322", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 10 }} />
                    <Area type="monotone" dataKey="wer" name="WER(%)" stroke={ACCENT} fill="url(#werGrad)" strokeWidth={2} />
                    <Line type="monotone" dataKey="cer" name="CER(%)" stroke="#00b4d8" strokeWidth={1.5} dot={false} />
                    <Line type="monotone" dataKey="rtf" name="RTF" stroke="#f77f00" strokeWidth={1.5} dot={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="grid grid-cols-4 gap-3">
              {[
                { label: "最终WER", value: "3.8%", sub: "目标: <5%", pass: true },
                { label: "字符错误率(CER)", value: "1.4%", sub: "目标: <2%", pass: true },
                { label: "实时率(RTF)", value: "0.28", sub: "目标: <0.5", pass: true },
                { label: "SNR=5dB时WER", value: "9.8%", sub: "目标: <10%", pass: true },
              ].map((m) => (
                <div key={m.label} className="rounded-xl p-4 text-center" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                  <div className="flex items-center justify-center gap-1 mb-1">
                    {m.pass ? <CheckCircle size={12} style={{ color: ACCENT }} /> : <AlertCircle size={12} style={{ color: "#ef233c" }} />}
                    <span className="text-xs" style={{ color: m.pass ? ACCENT : "#ef233c" }}>{m.pass ? "达标" : "未达标"}</span>
                  </div>
                  <div className="text-2xl font-bold" style={{ color: "#e2e8f0" }}>{m.value}</div>
                  <div className="text-xs" style={{ color: "#1a6b4a" }}>{m.label}</div>
                  <div className="text-xs mt-1" style={{ color: "#4a7a9b" }}>{m.sub}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 3: 综合分析报告 */}
        {activeTab === 3 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 rounded-xl p-5 flex flex-col gap-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <FileText size={14} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>驾驶舱语音交互约束综合分析报告</span>
                </div>
                <button className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
                  style={{ background: "rgba(6,214,160,0.12)", color: ACCENT, border: "1px solid rgba(6,214,160,0.3)" }}>
                  <Download size={12} /> 导出 PDF
                </button>
              </div>
              <div className="flex flex-col gap-3 overflow-auto">
                {[
                  {
                    title: "1. 噪声环境特性分析",
                    content: "驾驶舱噪声环境复杂，频率范围覆盖50Hz-12000Hz。起飞阶段发动机噪声SNR仅5dB，为最严峻测试条件。\n分析发现2-4kHz频段噪声能量显著升高，与人声基频（80-300Hz）存在交叠，对语音识别系统构成挑战。",
                    color: ACCENT
                  },
                  {
                    title: "2. 语音识别模型性能评估",
                    content: "测试了4种语音识别模型。WhisperLarge-Aviation表现最优，最终WER为3.8%（全测试集），SNR=5dB时WER为9.8%，满足航空语音交互<10%的设计约束。\nAviationASR-LSTM延迟最低（150ms），适合实时告警响应场景。",
                    color: "#00b4d8"
                  },
                  {
                    title: "3. WER性能曲线特征",
                    content: "所有模型WER随SNR改善均呈非线性下降趋势，SNR从5dB到15dB区间改善最显著（WER降低约50-60%）。\nWhisper-Aviation在SNR≥10dB时保持稳定低WER，建议将驾驶舱SNR设计目标设为≥12dB。",
                    color: "#f77f00"
                  },
                  {
                    title: "4. 约束满足评估",
                    content: "语音识别延迟约束（<500ms）：全部通过（最高320ms）\n低SNR识别约束（SNR=5dB时WER<15%）：全部通过\n中文指令识别约束：WER<5% ✓\n实时率约束（RTF<0.5）：全部通过",
                    color: "#7209b7"
                  },
                  {
                    title: "5. 系统部署建议",
                    content: "① 推荐部署WhisperLarge-Aviation作为主要语音识别引擎\n② 配合AviationASR-LSTM作为低延迟备份引擎\n③ 在驾驶舱安装主动降噪系统，将目标SNR提升至15dB以上\n④ 建立语音指令置信度阈值（建议0.85），低于阈值触发复诵确认",
                    color: "#ef233c"
                  },
                ].map((s) => (
                  <div key={s.title} className="rounded-lg p-4" style={{ background: "rgba(0,15,10,0.5)", border: `1px solid ${s.color}22` }}>
                    <div className="text-xs mb-1.5 font-semibold" style={{ color: s.color }}>{s.title}</div>
                    <div className="text-xs whitespace-pre-line" style={{ color: "#4a9b78", lineHeight: 1.7 }}>{s.content}</div>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>综合评级</div>
                <div className="flex flex-col items-center gap-2">
                  <div className="text-4xl font-bold" style={{ color: ACCENT }}>A</div>
                  <div className="text-xs" style={{ color: "#1a6b4a" }}>语音识别性能</div>
                  <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div className="h-full rounded-full" style={{ width: "91%", background: `linear-gradient(90deg, ${ACCENT}, #00b4d8)` }} />
                  </div>
                  <div className="text-xs" style={{ color: "#1a6b4a" }}>得分：91/100</div>
                </div>
              </div>
              {[
                { label: "WER性能达标率", value: 100, color: ACCENT },
                { label: "低SNR鲁棒性", value: 82, color: "#f77f00" },
                { label: "实时性约束满足", value: 100, color: ACCENT },
                { label: "中文识别精度", value: 96, color: "#00b4d8" },
                { label: "噪声鲁棒性", value: 78, color: "#7209b7" },
              ].map((m) => (
                <div key={m.label} className="rounded-xl p-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span style={{ color: "#1a6b4a" }}>{m.label}</span>
                    <span style={{ color: m.color }}>{m.value}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div className="h-full rounded-full" style={{ width: `${m.value}%`, background: m.color }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
