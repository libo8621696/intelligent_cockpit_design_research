import { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import {
  Eye,
  Upload,
  Play,
  Download,
  ArrowLeft,
  RefreshCw,
  CheckCircle,
  BarChart2,
  Cpu,
  Zap,
  Clock,
  FileText,
  TrendingUp,
  Star,
} from "lucide-react";
import {
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ScatterChart,
  Scatter,
  LineChart,
  Line,
} from "recharts";

const ACCENT = "#e63946";
const BG_CARD = "rgba(40, 0, 5, 0.65)";
const BORDER = "#3d0008";

const tabs = ["候选模型加载", "测试数据集运行", "多维指标分析", "对比报告"];

const candidateModels = [
  {
    id: "M-A", name: "ResNet-Cockpit-v2", type: "CNN", task: "告警图标识别",
    accuracy: 94.2, latency: 28, power: 4.8, size: "82MB", status: "已测试", color: ACCENT,
    precision: 93.8, recall: 94.6, f1: 94.2,
  },
  {
    id: "M-B", name: "ViT-Aviation-Base", type: "Transformer", task: "仪表状态识别",
    accuracy: 96.8, latency: 65, power: 9.2, size: "342MB", status: "已测试", color: "#f77f00",
    precision: 97.1, recall: 96.5, f1: 96.8,
  },
  {
    id: "M-C", name: "YOLO-v8-Cockpit", type: "目标检测", task: "多目标实时检测",
    accuracy: 91.5, latency: 18, power: 6.1, size: "45MB", status: "已测试", color: "#7209b7",
    precision: 90.2, recall: 92.8, f1: 91.5,
  },
  {
    id: "M-D", name: "EfficientNet-B4", type: "CNN轻量", task: "图标分类",
    accuracy: 92.3, latency: 22, power: 3.4, size: "18MB", status: "已测试", color: "#00b4d8",
    precision: 91.9, recall: 92.7, f1: 92.3,
  },
  {
    id: "M-E", name: "MobileViT-S", type: "混合架构", task: "感知界面分割",
    accuracy: 89.7, latency: 15, power: 2.1, size: "12MB", status: "已测试", color: "#06d6a0",
    precision: 88.4, recall: 91.0, f1: 89.7,
  },
  {
    id: "M-F", name: "GazeNet-Cockpit", type: "回归网络", task: "视线追踪",
    accuracy: 87.4, latency: 12, power: 1.8, size: "8MB", status: "运行中", color: "#ffd166",
    precision: 86.9, recall: 87.9, f1: 87.4,
  },
  {
    id: "M-G", name: "SituationAware-Net", type: "多模态融合", task: "情境感知",
    accuracy: 93.6, latency: 85, power: 12.3, size: "580MB", status: "待测试", color: "#b48aea",
    precision: 94.2, recall: 93.0, f1: 93.6,
  },
  {
    id: "M-H", name: "Tiny-AlertNet", type: "CNN轻量", task: "紧急告警检测",
    accuracy: 97.8, latency: 8, power: 0.9, size: "4MB", status: "已测试", color: "#06d6a0",
    precision: 98.1, recall: 97.5, f1: 97.8,
  },
];

const testDatasets = [
  { name: "正常飞行感知数据集", samples: 1280, classes: 12, source: "真实飞行记录", status: "完成" },
  { name: "告警场景感知数据集", samples: 640, classes: 8, source: "仿真环境", status: "完成" },
  { name: "低能见度场景集", samples: 512, classes: 6, source: "模拟器", status: "完成" },
  { name: "机组视线行为数据集", samples: 2048, classes: 5, source: "眼动仪记录", status: "运行中" },
  { name: "告警识别压力测试集", samples: 640, classes: 12, source: "合成数据", status: "排队" },
];

const radarMetrics = [
  { metric: "精确率", "M-A": 93.8, "M-B": 97.1, "M-C": 90.2, "M-D": 91.9, "M-H": 98.1 },
  { metric: "召回率", "M-A": 94.6, "M-B": 96.5, "M-C": 92.8, "M-D": 92.7, "M-H": 97.5 },
  { metric: "实时性", "M-A": 85, "M-B": 45, "M-C": 95, "M-D": 90, "M-H": 98 },
  { metric: "能效比", "M-A": 70, "M-B": 40, "M-C": 62, "M-D": 85, "M-H": 99 },
  { metric: "模型大小", "M-A": 72, "M-B": 20, "M-C": 85, "M-D": 95, "M-H": 99 },
  { metric: "鲁棒性", "M-A": 88, "M-B": 94, "M-C": 85, "M-D": 84, "M-H": 96 },
];

const latencyAccuracyData = candidateModels.map((m) => ({
  name: m.id,
  latency: m.latency,
  accuracy: m.accuracy,
  power: m.power,
  color: m.color,
}));

const batchAccuracyData = [
  { batch: "B1", "ResNet": 92, "ViT": 95, "YOLO": 89, "Tiny-Alert": 96 },
  { batch: "B2", "ResNet": 93, "ViT": 96, "YOLO": 90, "Tiny-Alert": 97 },
  { batch: "B3", "ResNet": 94, "ViT": 96.5, "YOLO": 91, "Tiny-Alert": 97.5 },
  { batch: "B4", "ResNet": 94.2, "ViT": 96.8, "YOLO": 91.5, "Tiny-Alert": 97.8 },
];

export function Module5() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(0);
  const [running, setRunning] = useState(false);
  const [runProgress, setRunProgress] = useState(0);
  const [selectedModels, setSelectedModels] = useState<string[]>(["M-A", "M-B", "M-H"]);
  const [sortBy, setSortBy] = useState("accuracy");

  const startTest = () => {
    setRunning(true);
    setRunProgress(0);
    const interval = setInterval(() => {
      setRunProgress((p) => {
        if (p >= 100) { clearInterval(interval); setRunning(false); return 100; }
        return p + 1.5;
      });
    }, 100);
  };

  const toggleModel = (id: string) => {
    setSelectedModels((prev) =>
      prev.includes(id) ? prev.filter((m) => m !== id) : [...prev, id]
    );
  };

  const sortedModels = [...candidateModels].sort((a, b) => {
    if (sortBy === "accuracy") return b.accuracy - a.accuracy;
    if (sortBy === "latency") return a.latency - b.latency;
    if (sortBy === "power") return a.power - b.power;
    return 0;
  });

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 rounded-xl"
        style={{ background: "linear-gradient(135deg, #3d0008 0%, #1a0003 100%)", border: "1px solid #c1121f" }}>
        <div className="flex items-center gap-3">
          <button onClick={() => navigate("/")} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
            style={{ background: "rgba(230,57,70,0.12)", color: ACCENT, border: "1px solid rgba(230,57,70,0.3)" }}>
            <ArrowLeft size={13} /> 返回主控台
          </button>
          <div>
            <div className="text-xs" style={{ color: "#8b1a22" }}>MODULE 05 · CREW PERCEPTION INTERACTION ANALYSIS</div>
            <div className="text-sm" style={{ color: "#e2e8f0" }}>驾驶舱机组感知交互约束分析软件工具</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs">
            <span className="w-2 h-2 rounded-full" style={{ background: running ? ACCENT : "#4a7a9b", animation: running ? "pulse 1s infinite" : "none" }} />
            <span style={{ color: running ? ACCENT : "#4a7a9b" }}>{running ? `测试运行中 ${runProgress.toFixed(0)}%` : "测试引擎就绪"}</span>
          </div>
          <button onClick={startTest} disabled={running}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "linear-gradient(135deg, #e63946, #c1121f)", color: "#fff" }}>
            {running ? <RefreshCw size={13} className="animate-spin" /> : <Play size={13} />}
            {running ? "运行中..." : "运行测试集"}
          </button>
          <button className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(230,57,70,0.12)", color: ACCENT, border: "1px solid rgba(230,57,70,0.3)" }}>
            <Download size={13} /> 导出报告
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 rounded-xl" style={{ background: "rgba(20,0,3,0.8)", border: `1px solid ${BORDER}` }}>
        {tabs.map((t, i) => (
          <button key={t} onClick={() => setActiveTab(i)} className="flex-1 py-2 rounded-lg text-xs transition-all"
            style={{
              background: activeTab === i ? "linear-gradient(135deg, #3d0008, #2a0005)" : "transparent",
              color: activeTab === i ? ACCENT : "#6b1520",
              border: activeTab === i ? `1px solid ${ACCENT}44` : "1px solid transparent",
            }}>
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto">
        {/* Tab 0: 候选模型加载 */}
        {activeTab === 0 && (
          <div className="flex flex-col gap-4 h-full">
            <div className="flex items-center justify-between">
              <div className="flex gap-2 text-xs">
                <span style={{ color: "#6b1520" }}>已加载: </span>
                <span className="px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.12)", color: "#06d6a0" }}>已测试 6</span>
                <span className="px-2 py-0.5 rounded" style={{ background: "rgba(230,57,70,0.12)", color: ACCENT }}>运行中 1</span>
                <span className="px-2 py-0.5 rounded" style={{ background: "rgba(74,122,155,0.12)", color: "#4a7a9b" }}>待测试 1</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs" style={{ color: "#6b1520" }}>排序:</span>
                {["accuracy", "latency", "power"].map((s) => (
                  <button key={s} onClick={() => setSortBy(s)}
                    className="text-xs px-2 py-1 rounded"
                    style={{
                      background: sortBy === s ? "rgba(230,57,70,0.15)" : "rgba(255,255,255,0.04)",
                      color: sortBy === s ? ACCENT : "#6b1520",
                      border: `1px solid ${sortBy === s ? ACCENT + "33" : "rgba(61,0,8,0.5)"}`,
                    }}>
                    {s === "accuracy" ? "精度" : s === "latency" ? "延迟" : "功耗"}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-4 gap-3">
              {sortedModels.map((model) => (
                <div key={model.id}
                  onClick={() => toggleModel(model.id)}
                  className="rounded-xl p-4 cursor-pointer transition-all flex flex-col gap-2"
                  style={{
                    background: selectedModels.includes(model.id) ? `${model.color}12` : BG_CARD,
                    border: `1px solid ${selectedModels.includes(model.id) ? model.color + "44" : BORDER}`,
                  }}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono" style={{ color: model.color }}>{model.id}</span>
                    <div className="flex items-center gap-1">
                      {selectedModels.includes(model.id) && <CheckCircle size={12} style={{ color: model.color }} />}
                      <span className="text-xs px-1.5 py-0.5 rounded" style={{
                        background: model.status === "已测试" ? "rgba(6,214,160,0.12)" : model.status === "运行中" ? `${model.color}18` : "rgba(74,122,155,0.12)",
                        color: model.status === "已测试" ? "#06d6a0" : model.status === "运行中" ? model.color : "#4a7a9b",
                      }}>{model.status}</span>
                    </div>
                  </div>
                  <div className="text-xs" style={{ color: "#e2e8f0" }}>{model.name}</div>
                  <div className="text-xs" style={{ color: "#6b1520" }}>{model.type} · {model.task}</div>
                  <div className="grid grid-cols-3 gap-1 mt-1">
                    <div className="text-center rounded p-1" style={{ background: "rgba(255,255,255,0.04)" }}>
                      <div className="text-xs font-bold" style={{ color: model.color }}>{model.accuracy}%</div>
                      <div style={{ fontSize: 9, color: "#6b1520" }}>精度</div>
                    </div>
                    <div className="text-center rounded p-1" style={{ background: "rgba(255,255,255,0.04)" }}>
                      <div className="text-xs font-bold" style={{ color: "#f77f00" }}>{model.latency}ms</div>
                      <div style={{ fontSize: 9, color: "#6b1520" }}>延迟</div>
                    </div>
                    <div className="text-center rounded p-1" style={{ background: "rgba(255,255,255,0.04)" }}>
                      <div className="text-xs font-bold" style={{ color: "#7209b7" }}>{model.power}W</div>
                      <div style={{ fontSize: 9, color: "#6b1520" }}>功耗</div>
                    </div>
                  </div>
                  <div className="text-xs" style={{ color: "#6b1520" }}>大小: {model.size}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 1: 测试数据集运行 */}
        {activeTab === 1 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 flex flex-col gap-4">
              {running && (
                <div className="rounded-xl p-4" style={{ background: "rgba(230,57,70,0.06)", border: "1px solid rgba(230,57,70,0.25)" }}>
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-2 text-xs">
                      <RefreshCw size={13} className="animate-spin" style={{ color: ACCENT }} />
                      <span style={{ color: ACCENT }}>正在对8个候选模型运行标准化测试数据集...</span>
                    </div>
                    <span className="text-xs" style={{ color: ACCENT }}>{runProgress.toFixed(0)}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div className="h-full rounded-full transition-all" style={{ width: `${runProgress}%`, background: `linear-gradient(90deg, ${ACCENT}, #f77f00)` }} />
                  </div>
                </div>
              )}
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center gap-2 mb-3">
                  <BarChart2 size={14} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>测试数据集状态</span>
                </div>
                <div className="flex flex-col gap-2">
                  {testDatasets.map((ds, i) => (
                    <div key={i} className="rounded-lg px-4 py-3" style={{ background: "rgba(30,0,5,0.5)", border: "1px solid rgba(61,0,8,0.6)" }}>
                      <div className="flex items-center justify-between mb-1">
                        <div className="text-xs" style={{ color: "#e2e8f0" }}>{ds.name}</div>
                        <span className="text-xs px-2 py-0.5 rounded" style={{
                          background: ds.status === "完成" ? "rgba(6,214,160,0.12)" : ds.status === "运行中" ? "rgba(230,57,70,0.12)" : "rgba(74,122,155,0.12)",
                          color: ds.status === "完成" ? "#06d6a0" : ds.status === "运行中" ? ACCENT : "#4a7a9b",
                        }}>{ds.status}</span>
                      </div>
                      <div className="flex gap-4 text-xs" style={{ color: "#6b1520" }}>
                        <span>{ds.samples} 样本</span>
                        <span>{ds.classes} 类别</span>
                        <span>{ds.source}</span>
                      </div>
                      {(ds.status === "完成" || ds.status === "运行中") && (
                        <div className="mt-2 h-1 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
                          <div className="h-full rounded-full" style={{
                            width: ds.status === "完成" ? "100%" : `${runProgress * 0.6}%`,
                            background: ds.status === "完成" ? "#06d6a0" : ACCENT
                          }} />
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex-1 rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>批次精度趋势</div>
                <ResponsiveContainer width="100%" height={180}>
                  <LineChart data={batchAccuracyData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#3d0008" />
                    <XAxis dataKey="batch" tick={{ fontSize: 10, fill: "#6b1520" }} />
                    <YAxis domain={[85, 100]} tick={{ fontSize: 10, fill: "#6b1520" }} />
                    <Tooltip contentStyle={{ background: "#1a0003", border: "1px solid #3d0008", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="ResNet" stroke={ACCENT} strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="ViT" stroke="#f77f00" strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="YOLO" stroke="#7209b7" strokeWidth={2} dot={{ r: 3 }} />
                    <Line type="monotone" dataKey="Tiny-Alert" stroke="#06d6a0" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs" style={{ color: ACCENT }}>实时测试指标</div>
              {candidateModels.filter(m => m.status !== "待测试").map((model) => (
                <div key={model.id} className="rounded-lg p-3" style={{ background: "rgba(30,0,5,0.5)", border: `1px solid ${model.color}22` }}>
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs" style={{ color: model.color }}>{model.id}</span>
                    <span className="text-xs" style={{ color: "#6b1520" }}>{model.accuracy}%</span>
                  </div>
                  <div className="h-1 rounded-full overflow-hidden mb-2" style={{ background: "rgba(255,255,255,0.06)" }}>
                    <div className="h-full rounded-full" style={{ width: `${model.accuracy}%`, background: model.color }} />
                  </div>
                  <div className="flex gap-3 text-xs" style={{ color: "#4a2030" }}>
                    <span style={{ color: "#f77f00" }}>{model.latency}ms</span>
                    <span style={{ color: "#7209b7" }}>{model.power}W</span>
                    <span style={{ color: "#4a7a9b" }}>{model.size}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 2: 多维指标分析 */}
        {activeTab === 2 && (
          <div className="grid grid-cols-2 gap-4 h-full">
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>综合性能雷达图 (Top 5 模型)</div>
              <ResponsiveContainer width="100%" height={280}>
                <RadarChart data={radarMetrics}>
                  <PolarGrid stroke="#3d0008" />
                  <PolarAngleAxis dataKey="metric" tick={{ fontSize: 10, fill: "#6b1520" }} />
                  <PolarRadiusAxis angle={90} domain={[0, 100]} tick={{ fontSize: 9, fill: "#4a2030" }} />
                  <Radar name="ResNet-Cockpit" dataKey="M-A" stroke={ACCENT} fill={ACCENT} fillOpacity={0.15} />
                  <Radar name="ViT-Aviation" dataKey="M-B" stroke="#f77f00" fill="#f77f00" fillOpacity={0.1} />
                  <Radar name="YOLO-v8" dataKey="M-C" stroke="#7209b7" fill="#7209b7" fillOpacity={0.1} />
                  <Radar name="EfficientNet" dataKey="M-D" stroke="#00b4d8" fill="#00b4d8" fillOpacity={0.1} />
                  <Radar name="Tiny-AlertNet" dataKey="M-H" stroke="#06d6a0" fill="#06d6a0" fillOpacity={0.12} />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>精度 vs 延迟 分布图</div>
              <ResponsiveContainer width="100%" height={280}>
                <ScatterChart>
                  <CartesianGrid strokeDasharray="3 3" stroke="#3d0008" />
                  <XAxis type="number" dataKey="latency" name="延迟(ms)" domain={[0, 100]} label={{ value: "延迟(ms)", position: "insideBottom", offset: -2, fill: "#6b1520", fontSize: 10 }} tick={{ fontSize: 10, fill: "#6b1520" }} />
                  <YAxis type="number" dataKey="accuracy" name="精度(%)" domain={[85, 100]} label={{ value: "精度(%)", angle: -90, position: "insideLeft", fill: "#6b1520", fontSize: 10 }} tick={{ fontSize: 10, fill: "#6b1520" }} />
                  <Tooltip cursor={{ strokeDasharray: "3 3" }}
                    content={({ active, payload }) => {
                      if (active && payload?.length) {
                        const d = payload[0].payload;
                        return (
                          <div className="p-2 rounded text-xs" style={{ background: "#1a0003", border: "1px solid #3d0008" }}>
                            <div style={{ color: d.color }}>{d.name}</div>
                            <div style={{ color: "#e2e8f0" }}>精度: {d.accuracy}%</div>
                            <div style={{ color: "#f77f00" }}>延迟: {d.latency}ms</div>
                            <div style={{ color: "#7209b7" }}>功耗: {d.power}W</div>
                          </div>
                        );
                      }
                      return null;
                    }}
                  />
                  <Scatter data={latencyAccuracyData} shape={(props: any) => {
                    const { cx, cy, payload } = props;
                    return (
                      <g>
                        <circle cx={cx} cy={cy} r={payload.power * 1.8} fill={payload.color} fillOpacity={0.3} stroke={payload.color} strokeWidth={1.5} />
                        <text x={cx} y={cy - payload.power * 2} textAnchor="middle" fill={payload.color} fontSize={9}>{payload.name}</text>
                      </g>
                    );
                  }} />
                </ScatterChart>
              </ResponsiveContainer>
              <div className="text-xs mt-1 text-center" style={{ color: "#4a2030" }}>气泡大小代表功耗大小</div>
            </div>
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>多维指标对比柱状图</div>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={candidateModels.filter(m => m.status !== "待测试").map(m => ({
                  name: m.id,
                  精确率: m.precision,
                  召回率: m.recall,
                  F1分数: m.f1,
                }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#3d0008" />
                  <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#6b1520" }} />
                  <YAxis domain={[80, 100]} tick={{ fontSize: 10, fill: "#6b1520" }} />
                  <Tooltip contentStyle={{ background: "#1a0003", border: "1px solid #3d0008", borderRadius: 8, fontSize: 11 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="精确率" fill={ACCENT} radius={[2, 2, 0, 0]} />
                  <Bar dataKey="召回率" fill="#f77f00" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="F1分数" fill="#7209b7" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>能效比排名</div>
              <div className="flex flex-col gap-2">
                {[...candidateModels].filter(m => m.status !== "待测试").sort((a, b) => (b.accuracy / b.power) - (a.accuracy / a.power)).map((m, rank) => (
                  <div key={m.id} className="flex items-center gap-3 rounded-lg px-3 py-2"
                    style={{ background: rank === 0 ? `${m.color}15` : "rgba(30,0,5,0.4)", border: `1px solid ${rank === 0 ? m.color + "33" : "rgba(61,0,8,0.4)"}` }}>
                    <div className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold"
                      style={{ background: rank < 3 ? `${["#ffd700", "#c0c0c0", "#cd7f32"][rank]}22` : "rgba(255,255,255,0.05)", color: rank < 3 ? ["#ffd700", "#c0c0c0", "#cd7f32"][rank] : "#4a2030" }}>
                      {rank + 1}
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between">
                        <span className="text-xs" style={{ color: m.color }}>{m.name}</span>
                        <span className="text-xs" style={{ color: "#e2e8f0" }}>{(m.accuracy / m.power).toFixed(1)} 分/W</span>
                      </div>
                      <div className="flex gap-3 text-xs mt-0.5" style={{ color: "#4a2030" }}>
                        <span style={{ color: m.color }}>{m.accuracy}%</span>
                        <span style={{ color: "#7209b7" }}>{m.power}W</span>
                        <span>{m.size}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: 对比报告 */}
        {activeTab === 3 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 flex flex-col gap-4">
              <div className="rounded-xl p-5" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    <FileText size={14} style={{ color: ACCENT }} />
                    <span className="text-xs" style={{ color: ACCENT }}>候选模型对比分析报告</span>
                  </div>
                  <button className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
                    style={{ background: "rgba(230,57,70,0.12)", color: ACCENT, border: "1px solid rgba(230,57,70,0.3)" }}>
                    <Download size={12} /> 导出 PDF
                  </button>
                </div>
                <div className="flex flex-col gap-3 overflow-auto" style={{ maxHeight: 400 }}>
                  {[
                    {
                      title: "1. 测试覆盖摘要",
                      content: "本次评估共测试8个候选感知模型，使用5个标准化数据集（共5,120个样本），覆盖正常飞行、告警场景、低能见度、机组视线行为及压力测试等场景，记录精度、延迟、功耗等7项核心指标。",
                      color: ACCENT
                    },
                    {
                      title: "2. 综合性能排名",
                      content: "① Tiny-AlertNet（M-H）: 精度97.8%、延迟8ms、功耗0.9W —— 综合最优，强烈推荐\n② ViT-Aviation-Base（M-B）: 精度96.8%，鲁棒性最强，适合高精度场景\n③ ResNet-Cockpit-v2（M-A）: 精度94.2%，延迟28ms，适合通用感知任务\n④ YOLO-v8-Cockpit（M-C）: 多目标检测最优，实时性强（18ms）",
                      color: "#f77f00"
                    },
                    {
                      title: "3. 各维度最优模型",
                      content: "• 最高精度: Tiny-AlertNet (97.8%) — 告警检测任务最优\n• 最低延迟: Tiny-AlertNet (8ms) — 满足实时告警要求\n• 最低功耗: Tiny-AlertNet (0.9W) — 适合功耗受限嵌入式部署\n• 最佳鲁棒性: ViT-Aviation-Base — 复杂场景适应性最强\n• 最佳能效比: Tiny-AlertNet (108.7分/W)",
                      color: "#06d6a0"
                    },
                    {
                      title: "4. 部署方案建议",
                      content: "方案A（推荐）：主系统部署Tiny-AlertNet（告警/紧急）+ ViT-Aviation（仪表识别），双引擎互补\n方案B：轻量化部署EfficientNet-B4 + YOLO-v8-Cockpit，适合算力受限平台\n方案C：高精度方案，ViT-Aviation作为主引擎，ResNet-Cockpit作为备份",
                      color: "#7209b7"
                    },
                    {
                      title: "5. 关键约束验证",
                      content: "延迟约束（<50ms）：通过模型数 6/7（ViT 65ms不达标，仅作高精度场景备选）\n精度约束（>90%）：全部通过（最低89.7%，略低于阈值，建议微调）\n功耗约束（<10W）：全部通过（最高12.3W-M-G，不推荐用于嵌入式部署）\n模型大小约束（<100MB）：6/7通过（M-B 342MB、M-G 580MB超限，需云端部署）",
                      color: "#00b4d8"
                    },
                  ].map((s) => (
                    <div key={s.title} className="rounded-lg p-4" style={{ background: "rgba(20,0,3,0.5)", border: `1px solid ${s.color}22` }}>
                      <div className="text-xs mb-1.5 font-semibold" style={{ color: s.color }}>{s.title}</div>
                      <div className="text-xs whitespace-pre-line" style={{ color: "#8b3040", lineHeight: 1.7 }}>{s.content}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>推荐模型</div>
                <div className="flex flex-col items-center gap-2 py-2">
                  <div className="w-14 h-14 rounded-2xl flex items-center justify-center"
                    style={{ background: "rgba(6,214,160,0.15)", border: "2px solid rgba(6,214,160,0.4)" }}>
                    <Star size={24} style={{ color: "#06d6a0" }} />
                  </div>
                  <div className="text-sm font-bold" style={{ color: "#06d6a0" }}>Tiny-AlertNet</div>
                  <div className="text-xs" style={{ color: "#6b1520" }}>M-H · CNN轻量</div>
                  <div className="grid grid-cols-3 gap-2 w-full mt-2">
                    {[
                      { label: "精度", value: "97.8%", color: "#06d6a0" },
                      { label: "延迟", value: "8ms", color: "#f77f00" },
                      { label: "功耗", value: "0.9W", color: "#7209b7" },
                    ].map((m) => (
                      <div key={m.label} className="text-center rounded-lg p-2" style={{ background: `${m.color}12`, border: `1px solid ${m.color}22` }}>
                        <div className="text-xs font-bold" style={{ color: m.color }}>{m.value}</div>
                        <div style={{ fontSize: 9, color: "#6b1520" }}>{m.label}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT }}>综合评分排名</div>
                {[
                  { name: "Tiny-AlertNet", score: 96, color: "#06d6a0" },
                  { name: "ViT-Aviation", score: 89, color: "#f77f00" },
                  { name: "ResNet-Cockpit", score: 85, color: ACCENT },
                  { name: "YOLO-v8", score: 82, color: "#7209b7" },
                  { name: "EfficientNet-B4", score: 80, color: "#00b4d8" },
                ].map((m, i) => (
                  <div key={m.name} className="mb-2">
                    <div className="flex justify-between text-xs mb-1">
                      <span style={{ color: m.color }}>#{i + 1} {m.name}</span>
                      <span style={{ color: m.color }}>{m.score}</span>
                    </div>
                    <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
                      <div className="h-full rounded-full" style={{ width: `${m.score}%`, background: m.color }} />
                    </div>
                  </div>
                ))}
              </div>
              {[
                { label: "约束延迟达标率", value: 86, color: ACCENT },
                { label: "精度约束达标率", value: 100, color: "#06d6a0" },
                { label: "功耗约束达标率", value: 86, color: "#7209b7" },
                { label: "部署推荐置信度", value: 94, color: "#00b4d8" },
              ].map((m) => (
                <div key={m.label} className="rounded-xl p-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span style={{ color: "#6b1520" }}>{m.label}</span>
                    <span style={{ color: m.color }}>{m.value}%</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.06)" }}>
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
