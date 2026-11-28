import { useState } from "react";
import { useNavigate } from "react-router";
import {
  Upload,
  GitBranch,
  PlayCircle,
  FileText,
  AlertCircle,
  CheckCircle,
  ChevronRight,
  RefreshCw,
  Download,
  Layers,
  ArrowLeftRight,
  Zap,
  Clock,
  ArrowLeft,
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
} from "recharts";

const ACCENT = "#00b4d8";
const BG_CARD = "rgba(0, 40, 70, 0.6)";
const BORDER = "#1a3a5c";

const tabs = ["任务场景导入", "逻辑建模", "冲突检测", "消解策略", "分析报告"];

const scenarios = [
  { id: 1, name: "起飞阶段-多模态警报响应", type: "WAV+LOG", size: "2.4MB", status: "已加载", color: "#06d6a0" },
  { id: 2, name: "巡航阶段-双飞行员协同", type: "SIM", size: "8.7MB", status: "已加载", color: "#06d6a0" },
  { id: 3, name: "进近阶段-语音触控融合", type: "LOG", size: "1.2MB", status: "处理中", color: "#f77f00" },
  { id: 4, name: "紧急情况-超限警告处置", type: "SIM+LOG", size: "5.1MB", status: "待处理", color: "#64a8d1" },
  { id: 5, name: "着陆阶段-自动驾驶切换", type: "WAV", size: "3.8MB", status: "已加载", color: "#06d6a0" },
];

const conflictData = [
  { id: "C001", type: "语义冲突", severity: "高", modal1: "语音", modal2: "触控", time: "T+14.2s", status: "待消解" },
  { id: "C002", type: "时序冲突", severity: "中", modal1: "视觉", modal2: "手势", time: "T+28.6s", status: "已消解" },
  { id: "C003", type: "优先级冲突", severity: "高", modal1: "语音", modal2: "自动", time: "T+41.3s", status: "待消解" },
  { id: "C004", type: "资源争用", severity: "低", modal1: "触控", modal2: "触控", time: "T+67.8s", status: "已消解" },
  { id: "C005", type: "语义冲突", severity: "中", modal1: "手势", modal2: "语音", time: "T+89.1s", status: "待消解" },
];

const modelingData = [
  { t: "0s", voice: 0, touch: 0, gesture: 0 },
  { t: "10s", voice: 1, touch: 0, gesture: 0 },
  { t: "20s", voice: 1, touch: 1, gesture: 0 },
  { t: "30s", voice: 2, touch: 1, gesture: 1 },
  { t: "40s", voice: 2, touch: 2, gesture: 1 },
  { t: "50s", voice: 3, touch: 2, gesture: 2 },
  { t: "60s", voice: 3, touch: 3, gesture: 2 },
  { t: "70s", voice: 4, touch: 3, gesture: 3 },
  { t: "80s", voice: 4, touch: 4, gesture: 3 },
  { t: "90s", voice: 5, touch: 4, gesture: 4 },
];

const conflictTrendData = [
  { scenario: "起飞", 语义冲突: 3, 时序冲突: 1, 优先级冲突: 2, 资源争用: 1 },
  { scenario: "爬升", 语义冲突: 2, 时序冲突: 2, 优先级冲突: 1, 资源争用: 0 },
  { scenario: "巡航", 语义冲突: 1, 时序冲突: 0, 优先级冲突: 1, 资源争用: 2 },
  { scenario: "下降", 语义冲突: 4, 时序冲突: 2, 优先级冲突: 3, 资源争用: 1 },
  { scenario: "进近", 语义冲突: 5, 时序冲突: 3, 优先级冲突: 4, 资源争用: 2 },
  { scenario: "着陆", 语义冲突: 2, 时序冲突: 1, 优先级冲突: 2, 资源争用: 1 },
];

const resolutionStrategies = [
  {
    id: 1,
    name: "模态优先级覆盖",
    desc: "当语音指令与触控操作冲突时，按预设优先级矩阵选择主导模态",
    effectiveness: 92,
    latency: "12ms",
    applicable: ["C001", "C003"],
    color: "#00b4d8",
  },
  {
    id: 2,
    name: "时间窗口分割",
    desc: "为冲突模态分配独立时间槽，避免资源竞争和语义歧义",
    effectiveness: 78,
    latency: "45ms",
    applicable: ["C002", "C004"],
    color: "#7209b7",
  },
  {
    id: 3,
    name: "意图融合推断",
    desc: "利用飞行情境上下文对多模态意图进行融合推断，选择最合理解释",
    effectiveness: 87,
    latency: "28ms",
    applicable: ["C005"],
    color: "#06d6a0",
  },
  {
    id: 4,
    name: "冲突回退确认",
    desc: "当冲突无法自动消解时，触发飞行员确认机制，保障操作安全",
    effectiveness: 99,
    latency: "2.1s",
    applicable: ["C001", "C003", "C005"],
    color: "#f77f00",
  },
];

const stateNodes = [
  { id: "S0", label: "待机", x: 60, y: 140, active: false },
  { id: "S1", label: "语音激活", x: 200, y: 80, active: true },
  { id: "S2", label: "指令识别", x: 340, y: 80, active: false },
  { id: "S3", label: "触控输入", x: 200, y: 200, active: false },
  { id: "S4", label: "意图融合", x: 480, y: 140, active: false },
  { id: "S5", label: "冲突检测", x: 620, y: 80, active: false },
  { id: "S6", label: "消解执行", x: 620, y: 200, active: false },
  { id: "S7", label: "反馈输出", x: 760, y: 140, active: false },
];

const stateEdges = [
  { from: "S0", to: "S1" },
  { from: "S0", to: "S3" },
  { from: "S1", to: "S2" },
  { from: "S2", to: "S4" },
  { from: "S3", to: "S4" },
  { from: "S4", to: "S5" },
  { from: "S5", to: "S6" },
  { from: "S5", to: "S7" },
  { from: "S6", to: "S7" },
];

function getNodeCenter(id: string) {
  const n = stateNodes.find((n) => n.id === id);
  return n ? { x: n.x + 42, y: n.y + 18 } : { x: 0, y: 0 };
}

export function Module1() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(0);
  const [simRunning, setSimRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [selectedConflict, setSelectedConflict] = useState<string | null>(null);

  const handleSimulate = () => {
    setSimRunning(true);
    setProgress(0);
    const interval = setInterval(() => {
      setProgress((p) => {
        if (p >= 100) {
          clearInterval(interval);
          setSimRunning(false);
          return 100;
        }
        return p + 5;
      });
    }, 120);
  };

  const severityColor = (s: string) =>
    s === "高" ? "#ef233c" : s === "中" ? "#f77f00" : "#06d6a0";

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Module Header */}
      <div
        className="flex items-center justify-between px-5 py-3 rounded-xl"
        style={{ background: "linear-gradient(135deg, #003d5c 0%, #001a2c 100%)", border: `1px solid #0077b6` }}
      >
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate("/")}
            className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg transition-colors"
            style={{ background: "rgba(0,180,216,0.12)", color: ACCENT, border: "1px solid rgba(0,180,216,0.3)" }}
          >
            <ArrowLeft size={13} /> 返回主控台
          </button>
          <div>
            <div className="text-xs" style={{ color: "#64a8d1" }}>MODULE 01 · MULTIMODAL INTERACTION LOGIC</div>
            <div className="text-sm" style={{ color: "#e2e8f0" }}>多模态交互逻辑建模与验证软件工具</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs" style={{ color: "#06d6a0" }}>
            <span className="w-2 h-2 rounded-full" style={{ background: "#06d6a0", boxShadow: "0 0 6px #06d6a0" }} />
            引擎就绪
          </div>
          <button
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "linear-gradient(135deg, #00b4d8, #0077b6)", color: "#fff" }}
            onClick={handleSimulate}
            disabled={simRunning}
          >
            {simRunning ? <RefreshCw size={13} className="animate-spin" /> : <PlayCircle size={13} />}
            {simRunning ? `仿真运行中 ${progress}%` : "启动仿真"}
          </button>
          <button
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(0,180,216,0.12)", color: ACCENT, border: "1px solid rgba(0,180,216,0.3)" }}
          >
            <Download size={13} /> 导出报告
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 rounded-xl" style={{ background: "rgba(0,30,50,0.8)", border: `1px solid ${BORDER}` }}>
        {tabs.map((t, i) => (
          <button
            key={t}
            onClick={() => setActiveTab(i)}
            className="flex-1 py-2 rounded-lg text-xs transition-all duration-200"
            style={{
              background: activeTab === i ? `linear-gradient(135deg, #003d5c, #002a40)` : "transparent",
              color: activeTab === i ? ACCENT : "#4a7a9b",
              border: activeTab === i ? `1px solid ${ACCENT}44` : "1px solid transparent",
              boxShadow: activeTab === i ? `0 0 12px rgba(0,180,216,0.2)` : "none",
            }}
          >
            {t}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-auto">
        {/* TAB 0: 任务场景导入 */}
        {activeTab === 0 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            {/* Upload Panel */}
            <div className="rounded-xl p-4 flex flex-col gap-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center gap-2">
                <Upload size={15} style={{ color: ACCENT }} />
                <span className="text-xs" style={{ color: ACCENT }}>导入飞行任务场景</span>
              </div>
              <div
                className="flex flex-col items-center justify-center gap-3 rounded-xl py-8 cursor-pointer transition-all"
                style={{
                  border: `2px dashed ${ACCENT}44`,
                  background: "rgba(0,180,216,0.04)",
                }}
              >
                <Upload size={28} style={{ color: `${ACCENT}66` }} />
                <div className="text-xs text-center" style={{ color: "#4a7a9b" }}>
                  拖拽文件至此处<br />
                  <span style={{ color: ACCENT }}>或点击选择文件</span>
                </div>
                <div className="text-xs" style={{ color: "#2d5a78" }}>支持 .log .wav .sim .csv 格式</div>
              </div>
              <div className="flex flex-col gap-2">
                <div className="text-xs" style={{ color: "#4a7a9b" }}>支持的数据类型</div>
                {["交互日志 (LOG)", "音频记录 (WAV)", "仿真数据 (SIM)", "结构化数据 (CSV)"].map((t) => (
                  <div key={t} className="flex items-center gap-2 text-xs" style={{ color: "#7aadcc" }}>
                    <CheckCircle size={12} style={{ color: "#06d6a0" }} /> {t}
                  </div>
                ))}
              </div>
            </div>

            {/* Scenario List */}
            <div className="col-span-2 rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Layers size={15} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>已加载场景列表 ({scenarios.length})</span>
                </div>
                <div className="text-xs px-2 py-1 rounded" style={{ background: "rgba(6,214,160,0.1)", color: "#06d6a0" }}>
                  3 个就绪
                </div>
              </div>
              <div className="flex flex-col gap-2">
                {scenarios.map((s) => (
                  <div
                    key={s.id}
                    className="flex items-center justify-between px-4 py-3 rounded-lg cursor-pointer transition-all"
                    style={{ background: "rgba(0,50,80,0.6)", border: "1px solid rgba(0,100,160,0.3)" }}
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-lg flex items-center justify-center text-xs font-bold"
                        style={{ background: `${ACCENT}22`, color: ACCENT }}>
                        #{s.id}
                      </div>
                      <div>
                        <div className="text-xs" style={{ color: "#e2e8f0" }}>{s.name}</div>
                        <div className="text-xs" style={{ color: "#4a7a9b" }}>类型: {s.type} · 大小: {s.size}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="flex items-center gap-1.5 text-xs" style={{ color: s.color }}>
                        <span className="w-1.5 h-1.5 rounded-full" style={{ background: s.color }} />
                        {s.status}
                      </div>
                      <ChevronRight size={14} style={{ color: "#4a7a9b" }} />
                    </div>
                  </div>
                ))}
              </div>
              <div className="grid grid-cols-3 gap-3 mt-2">
                {[
                  { label: "总交互序列", value: "348", sub: "已提取状态转移" },
                  { label: "模态类型", value: "4种", sub: "语音/触控/手势/视觉" },
                  { label: "时间跨度", value: "6.2h", sub: "飞行任务覆盖" },
                ].map((m) => (
                  <div key={m.label} className="rounded-lg p-3 text-center" style={{ background: "rgba(0,100,180,0.15)", border: "1px solid rgba(0,180,216,0.2)" }}>
                    <div className="text-lg font-bold" style={{ color: ACCENT }}>{m.value}</div>
                    <div className="text-xs" style={{ color: "#e2e8f0" }}>{m.label}</div>
                    <div className="text-xs" style={{ color: "#4a7a9b" }}>{m.sub}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 1: 逻辑建模 */}
        {activeTab === 1 && (
          <div className="flex flex-col gap-4 h-full">
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <GitBranch size={15} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>多模态状态机逻辑模型</span>
                </div>
                <div className="flex gap-2">
                  {["语音", "触控", "手势"].map((m, i) => (
                    <div key={m} className="flex items-center gap-1.5 text-xs">
                      <div className="w-3 h-0.5" style={{ background: [ACCENT, "#7209b7", "#06d6a0"][i] }} />
                      <span style={{ color: "#7aadcc" }}>{m}模态</span>
                    </div>
                  ))}
                </div>
              </div>
              <svg width="100%" height="260" style={{ minHeight: 260 }}>
                {stateEdges.map((e, i) => {
                  const a = getNodeCenter(e.from);
                  const b = getNodeCenter(e.to);
                  return (
                    <g key={i}>
                      <defs>
                        <marker id={`arrow${i}`} markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
                          <path d="M0,0 L0,6 L8,3 z" fill={`${ACCENT}88`} />
                        </marker>
                      </defs>
                      <line
                        x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                        stroke={`${ACCENT}44`} strokeWidth="1.5"
                        markerEnd={`url(#arrow${i})`}
                        strokeDasharray={i % 2 === 0 ? "none" : "4,3"}
                      />
                    </g>
                  );
                })}
                {stateNodes.map((n) => (
                  <g key={n.id}>
                    <rect x={n.x} y={n.y} width="84" height="36" rx="8"
                      fill={n.active ? `${ACCENT}22` : "rgba(0,40,70,0.8)"}
                      stroke={n.active ? ACCENT : `${ACCENT}44`}
                      strokeWidth={n.active ? 1.5 : 1}
                    />
                    <text x={n.x + 42} y={n.y + 22} textAnchor="middle"
                      fill={n.active ? ACCENT : "#7aadcc"} fontSize="12">
                      {n.label}
                    </text>
                    {n.active && (
                      <circle cx={n.x + 74} cy={n.y + 8} r="4" fill="#06d6a0">
                        <animate attributeName="opacity" values="1;0.3;1" dur="1.5s" repeatCount="indefinite" />
                      </circle>
                    )}
                  </g>
                ))}
              </svg>
            </div>
            <div className="grid grid-cols-2 gap-4 flex-1">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>交互序列时序分析</div>
                <ResponsiveContainer width="100%" height={200}>
                  <LineChart data={modelingData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1a3a5c" />
                    <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#4a7a9b" }} />
                    <YAxis tick={{ fontSize: 10, fill: "#4a7a9b" }} />
                    <Tooltip contentStyle={{ background: "#0c1f3a", border: "1px solid #1a3a5c", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="voice" name="语音" stroke={ACCENT} strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="touch" name="触控" stroke="#7209b7" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="gesture" name="手势" stroke="#06d6a0" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>模型参数配置</div>
                <div className="flex flex-col gap-3">
                  {[
                    { label: "时间粒度", value: "100ms", options: ["50ms", "100ms", "200ms"] },
                    { label: "建模算法", value: "Petri Net", options: ["Petri Net", "FSM", "CSP"] },
                    { label: "冲突检测深度", value: "3层", options: ["1层", "2层", "3层"] },
                    { label: "并发模态上限", value: "3", options: ["2", "3", "4"] },
                  ].map((p) => (
                    <div key={p.label} className="flex items-center justify-between">
                      <span className="text-xs" style={{ color: "#7aadcc" }}>{p.label}</span>
                      <select className="text-xs px-2 py-1 rounded"
                        style={{ background: "rgba(0,100,160,0.3)", border: "1px solid rgba(0,180,216,0.3)", color: ACCENT }}>
                        {p.options.map((o) => <option key={o} style={{ background: "#0c1f3a" }}>{o}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: 冲突检测 */}
        {activeTab === 2 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <AlertCircle size={15} style={{ color: "#f77f00" }} />
                    <span className="text-xs" style={{ color: "#f77f00" }}>冲突检测结果 — 共检测到 {conflictData.length} 处冲突</span>
                  </div>
                  <div className="flex gap-2">
                    <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(239,35,60,0.15)", color: "#ef233c" }}>高危 2</span>
                    <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(247,127,0,0.15)", color: "#f77f00" }}>中危 2</span>
                    <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.15)", color: "#06d6a0" }}>低危 1</span>
                  </div>
                </div>
                <table className="w-full text-xs">
                  <thead>
                    <tr style={{ borderBottom: `1px solid ${BORDER}` }}>
                      {["冲突ID", "类型", "严重度", "模态A", "模态B", "发生时刻", "状态"].map((h) => (
                        <th key={h} className="pb-2 text-left" style={{ color: "#4a7a9b" }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {conflictData.map((c) => (
                      <tr
                        key={c.id}
                        onClick={() => setSelectedConflict(c.id === selectedConflict ? null : c.id)}
                        className="cursor-pointer transition-all"
                        style={{
                          borderBottom: "1px solid rgba(26,58,92,0.5)",
                          background: selectedConflict === c.id ? "rgba(0,180,216,0.08)" : "transparent",
                        }}
                      >
                        <td className="py-2.5" style={{ color: ACCENT }}>{c.id}</td>
                        <td style={{ color: "#e2e8f0" }}>{c.type}</td>
                        <td>
                          <span className="px-2 py-0.5 rounded text-xs" style={{
                            background: `${severityColor(c.severity)}22`,
                            color: severityColor(c.severity)
                          }}>{c.severity}</span>
                        </td>
                        <td style={{ color: "#7aadcc" }}>{c.modal1}</td>
                        <td style={{ color: "#7aadcc" }}>{c.modal2}</td>
                        <td style={{ color: "#4a7a9b" }}>{c.time}</td>
                        <td>
                          <span className="flex items-center gap-1" style={{
                            color: c.status === "已消解" ? "#06d6a0" : "#f77f00"
                          }}>
                            {c.status === "已消解" ? <CheckCircle size={11} /> : <AlertCircle size={11} />}
                            {c.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="rounded-xl p-4 flex-1" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>各飞行阶段冲突类型分布</div>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={conflictTrendData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1a3a5c" />
                    <XAxis dataKey="scenario" tick={{ fontSize: 10, fill: "#4a7a9b" }} />
                    <YAxis tick={{ fontSize: 10, fill: "#4a7a9b" }} />
                    <Tooltip contentStyle={{ background: "#0c1f3a", border: "1px solid #1a3a5c", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="语义冲突" fill="#ef233c" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="时序冲突" fill="#f77f00" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="优先级冲突" fill="#7209b7" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="资源争用" fill={ACCENT} radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            {/* Right: Conflict Detail */}
            <div className="rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs" style={{ color: ACCENT }}>冲突详情面板</div>
              {selectedConflict ? (
                (() => {
                  const c = conflictData.find((x) => x.id === selectedConflict)!;
                  return (
                    <div className="flex flex-col gap-3">
                      <div className="rounded-lg p-3" style={{ background: "rgba(0,50,80,0.6)", border: "1px solid rgba(0,180,216,0.2)" }}>
                        <div className="text-lg font-bold mb-1" style={{ color: ACCENT }}>{c.id}</div>
                        <div className="text-xs mb-3" style={{ color: "#e2e8f0" }}>{c.type}</div>
                        <div className="grid grid-cols-2 gap-2">
                          {[
                            { k: "严重级别", v: c.severity },
                            { k: "发生时刻", v: c.time },
                            { k: "模态A", v: c.modal1 },
                            { k: "模态B", v: c.modal2 },
                          ].map((x) => (
                            <div key={x.k}>
                              <div className="text-xs" style={{ color: "#4a7a9b" }}>{x.k}</div>
                              <div className="text-xs" style={{ color: "#7aadcc" }}>{x.v}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div className="text-xs" style={{ color: "#4a7a9b" }}>冲突描述</div>
                      <div className="text-xs rounded-lg p-3" style={{ background: "rgba(0,50,80,0.4)", border: "1px solid rgba(26,58,92,0.5)", color: "#7aadcc", lineHeight: 1.6 }}>
                        在 {c.time} 时刻，{c.modal1}模态与{c.modal2}模态发生{c.type}，
                        可能导致系统行为不确定性，需要立即进行消解处理。
                      </div>
                      <div className="text-xs" style={{ color: "#4a7a9b" }}>推荐消解策略</div>
                      <div className="rounded-lg p-3 text-xs" style={{ background: "rgba(0,180,216,0.08)", border: "1px solid rgba(0,180,216,0.2)", color: "#7aadcc", lineHeight: 1.6 }}>
                        建议使用"模态优先级覆盖"策略：按预设优先级矩阵
                        将{c.modal1}模态设为主导，忽略并记录{c.modal2}模态的冲突输入。
                      </div>
                    </div>
                  );
                })()
              ) : (
                <div className="flex flex-col items-center justify-center flex-1 gap-3" style={{ color: "#4a7a9b" }}>
                  <AlertCircle size={32} style={{ opacity: 0.3 }} />
                  <span className="text-xs">点击左侧冲突条目<br />查看详细信息</span>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 3: 消解策略 */}
        {activeTab === 3 && (
          <div className="grid grid-cols-2 gap-4 h-full">
            {resolutionStrategies.map((s) => (
              <div key={s.id} className="rounded-xl p-5 flex flex-col gap-3"
                style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-lg flex items-center justify-center"
                      style={{ background: `${s.color}22`, border: `1px solid ${s.color}44` }}>
                      <Zap size={15} style={{ color: s.color }} />
                    </div>
                    <div>
                      <div className="text-xs" style={{ color: "#e2e8f0" }}>策略 {s.id}: {s.name}</div>
                      <div className="text-xs" style={{ color: "#4a7a9b" }}>适用冲突: {s.applicable.join(", ")}</div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1 text-xs" style={{ color: "#4a7a9b" }}>
                    <Clock size={11} /> {s.latency}
                  </div>
                </div>
                <p className="text-xs leading-relaxed" style={{ color: "#7aadcc", lineHeight: 1.6 }}>{s.desc}</p>
                <div>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span style={{ color: "#4a7a9b" }}>消解有效率</span>
                    <span style={{ color: s.color }}>{s.effectiveness}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.1)" }}>
                    <div className="h-full rounded-full transition-all duration-700"
                      style={{ width: `${s.effectiveness}%`, background: `linear-gradient(90deg, ${s.color}88, ${s.color})` }} />
                  </div>
                </div>
                <div className="flex items-center gap-2 pt-2 border-t" style={{ borderColor: "rgba(26,58,92,0.5)" }}>
                  <ArrowLeftRight size={13} style={{ color: s.color }} />
                  <span className="text-xs" style={{ color: "#4a7a9b" }}>适用冲突类型: {s.applicable.join(" · ")}</span>
                </div>
                <button className="w-full py-1.5 rounded-lg text-xs transition-all"
                  style={{ background: `${s.color}18`, border: `1px solid ${s.color}33`, color: s.color }}>
                  模拟应用此策略
                </button>
              </div>
            ))}
          </div>
        )}

        {/* TAB 4: 分析报告 */}
        {activeTab === 4 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 rounded-xl p-5 flex flex-col gap-4"
              style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <FileText size={15} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>综合分析报告 — 多模态交互逻辑验证</span>
                </div>
                <div className="flex gap-2">
                  <button className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
                    style={{ background: "rgba(0,180,216,0.12)", color: ACCENT, border: "1px solid rgba(0,180,216,0.3)" }}>
                    <Download size={12} /> 导出 PDF
                  </button>
                </div>
              </div>
              <div className="flex flex-col gap-3 overflow-auto">
                {[
                  { title: "1. 执行摘要", content: "本次验证覆盖5个飞行任务场景，共分析348条多模态交互序列。系统检测到5处交互冲突，其中高严重级别冲突2处，已提供消解策略并完成2处消解。多模态交互逻辑模型整体符合设计规范，建议对C001、C003冲突进行深入评审。", color: ACCENT },
                  { title: "2. 场景覆盖分析", content: "• 起飞阶段：完整覆盖，检测到3处潜在冲突点\n• 巡航阶段：完整覆盖，交互流程正常\n• 进近/着陆阶段：覆盖率87%，存在2处边界条件未测试\n• 紧急情况：覆盖率72%，建议补充测试用例", color: "#06d6a0" },
                  { title: "3. 冲突统计", content: "语义冲突：3处（占60%）\n时序冲突：1处（占20%）\n优先级冲突：1处（占20%）\n\n平均冲突发生间隔：17.8秒\n最高冲突密度阶段：进近阶段（0.8次/分钟）", color: "#f77f00" },
                  { title: "4. 消解策略评估", content: "4种消解策略中，\"模态优先级覆盖\"策略有效率最高（92%），响应延迟最低（12ms），建议作为首选策略。\"冲突回退确认\"策略安全性最高（99%），但引入2.1s延迟，适用于高安全关键操作。", color: "#7209b7" },
                  { title: "5. 改进建议", content: "① 建立动态优先级矩阵，根据飞行阶段动态调整模态优先级\n② 增加时序冲突预测机制，在冲突发生前500ms触发预警\n③ 针对进近阶段增加专项测试场景覆盖\n④ 建议将消解策略响应时间目标设定为<50ms", color: "#e63946" },
                ].map((section) => (
                  <div key={section.title} className="rounded-lg p-4"
                    style={{ background: "rgba(0,30,50,0.5)", border: `1px solid ${section.color}22` }}>
                    <div className="text-xs mb-2 font-semibold" style={{ color: section.color }}>{section.title}</div>
                    <div className="text-xs leading-relaxed whitespace-pre-line" style={{ color: "#7aadcc", lineHeight: 1.7 }}>
                      {section.content}
                    </div>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>验证结论评级</div>
                <div className="flex flex-col items-center gap-2">
                  <div className="text-4xl font-bold" style={{ color: "#06d6a0" }}>A-</div>
                  <div className="text-xs" style={{ color: "#7aadcc" }}>整体交互逻辑质量</div>
                  <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.1)" }}>
                    <div className="h-full rounded-full" style={{ width: "83%", background: "linear-gradient(90deg, #00b4d8, #06d6a0)" }} />
                  </div>
                  <div className="text-xs" style={{ color: "#4a7a9b" }}>得分：83/100</div>
                </div>
              </div>
              {[
                { label: "交互覆盖率", value: 87, color: ACCENT },
                { label: "冲突消解率", value: 40, color: "#f77f00" },
                { label: "策略有效率", value: 92, color: "#06d6a0" },
                { label: "模型完整性", value: 96, color: "#7209b7" },
              ].map((m) => (
                <div key={m.label} className="rounded-xl p-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                  <div className="flex justify-between text-xs mb-2">
                    <span style={{ color: "#7aadcc" }}>{m.label}</span>
                    <span style={{ color: m.color }}>{m.value}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.1)" }}>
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
