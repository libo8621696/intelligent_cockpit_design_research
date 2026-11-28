import { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import {
  ScanLine,
  Activity,
  BarChart2,
  ArrowLeft,
  AlertTriangle,
  CheckCircle,
  Play,
  Pause,
  RefreshCw,
  Download,
  Zap,
  Shield,
  Eye,
} from "lucide-react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  AreaChart,
  Area,
  Legend,
  RadarChart,
  Radar,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
} from "recharts";

const ACCENT = "#f77f00";
const BG_CARD = "rgba(40, 20, 0, 0.6)";
const BORDER = "#3d2000";

const tabs = ["静态扫描", "动态监控", "可视化报告"];

const staticIssues = [
  { id: "S-001", file: "cockpit_ui_spec_v2.3.xml", line: 142, type: "模态歧义", desc: "触控与语音指令映射目标相同，未定义优先级", severity: "高", rule: "R-031" },
  { id: "S-002", file: "alarm_handler.json", line: 67, type: "响应缺失", desc: "手势输入无超时处理逻辑，可能导致系统挂起", severity: "高", rule: "R-018" },
  { id: "S-003", file: "nav_interaction.yaml", line: 203, type: "状态死锁", desc: "语音确认等待状态无退出路径", severity: "中", rule: "R-045" },
  { id: "S-004", file: "cockpit_ui_spec_v2.3.xml", line: 389, type: "反馈缺失", desc: "多模态输入切换时无视觉/听觉反馈", severity: "中", rule: "R-022" },
  { id: "S-005", file: "autopilot_cmd.json", line: 28, type: "约束违规", desc: "自动驾驶解除指令可由单一触控触发，缺少确认步骤", severity: "高", rule: "R-067" },
  { id: "S-006", file: "display_manager.xml", line: 156, type: "刷新冲突", desc: "主显示器更新与语音输出存在时序竞争", severity: "低", rule: "R-012" },
];

const generateFlowData = () =>
  Array.from({ length: 20 }, (_, i) => ({
    t: `${i * 3}s`,
    voice: Math.floor(Math.random() * 8),
    touch: Math.floor(Math.random() * 6),
    gesture: Math.floor(Math.random() * 4),
    conflict: Math.random() > 0.8 ? Math.floor(Math.random() * 3 + 1) : 0,
  }));

const conflictTypeData = [
  { name: "模态歧义", value: 34, color: "#ef233c" },
  { name: "时序冲突", value: 22, color: "#f77f00" },
  { name: "资源争用", value: 18, color: "#7209b7" },
  { name: "响应缺失", value: 14, color: "#00b4d8" },
  { name: "状态死锁", value: 12, color: "#06d6a0" },
];

const radarData = [
  { subject: "触控模态", A: 85, B: 92 },
  { subject: "语音模态", A: 72, B: 88 },
  { subject: "手势模态", A: 65, B: 78 },
  { subject: "视觉反馈", A: 90, B: 85 },
  { subject: "跨模态融合", A: 68, B: 82 },
  { subject: "冲突处理", A: 75, B: 90 },
];

const resolutionRateData = [
  { phase: "扫描检测", rate: 100 },
  { phase: "规则匹配", rate: 88 },
  { phase: "策略推荐", rate: 82 },
  { phase: "自动消解", rate: 64 },
  { phase: "人工确认", rate: 28 },
  { phase: "关闭归档", rate: 40 },
];

const liveEvents = [
  { time: "14:23:41", type: "检测到冲突", desc: "语音激活与触控确认同时触发", severity: "高", color: "#ef233c" },
  { time: "14:23:38", type: "冲突消解", desc: "已应用优先级策略：语音优先", severity: "信息", color: "#06d6a0" },
  { time: "14:23:35", type: "监控警告", desc: "交互频率超过阈值 (8次/10s)", severity: "中", color: "#f77f00" },
  { time: "14:23:31", type: "状态变更", desc: "模态切换: 触控 → 语音", severity: "信息", color: "#00b4d8" },
  { time: "14:23:28", type: "检测到冲突", desc: "手势输入与自动驾驶指令冲突", severity: "高", color: "#ef233c" },
  { time: "14:23:25", type: "冲突消解", desc: "触发飞行员确认机制", severity: "信息", color: "#06d6a0" },
  { time: "14:23:20", type: "监控正常", desc: "各模态交互流运行正常", severity: "正常", color: "#4a7a9b" },
];

export function Module2() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(0);
  const [scanning, setScanning] = useState(false);
  const [scanProgress, setScanProgress] = useState(0);
  const [monitoring, setMonitoring] = useState(true);
  const [flowData, setFlowData] = useState(generateFlowData());
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (monitoring) {
      const timer = setInterval(() => {
        setFlowData(generateFlowData());
        setTick((t) => t + 1);
      }, 2000);
      return () => clearInterval(timer);
    }
  }, [monitoring]);

  const startScan = () => {
    setScanning(true);
    setScanProgress(0);
    const interval = setInterval(() => {
      setScanProgress((p) => {
        if (p >= 100) { clearInterval(interval); setScanning(false); return 100; }
        return p + 4;
      });
    }, 80);
  };

  const severityColor = (s: string) =>
    s === "高" ? "#ef233c" : s === "中" ? "#f77f00" : s === "低" ? "#06d6a0" : "#4a7a9b";

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 rounded-xl"
        style={{ background: "linear-gradient(135deg, #3d2000 0%, #1a0d00 100%)", border: "1px solid #cc6600" }}>
        <div className="flex items-center gap-3">
          <button onClick={() => navigate("/")} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg transition-colors"
            style={{ background: "rgba(247,127,0,0.12)", color: ACCENT, border: "1px solid rgba(247,127,0,0.3)" }}>
            <ArrowLeft size={13} /> 返回主控台
          </button>
          <div>
            <div className="text-xs" style={{ color: "#cc8844" }}>MODULE 02 · CONFLICT DETECTION & RESOLUTION</div>
            <div className="text-sm" style={{ color: "#e2e8f0" }}>多模态交互冲突检测与消解软件工具</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs">
            <span className="w-2 h-2 rounded-full animate-pulse" style={{ background: monitoring ? "#f77f00" : "#4a7a9b" }} />
            <span style={{ color: monitoring ? "#f77f00" : "#4a7a9b" }}>{monitoring ? "动态监控中" : "监控暂停"}</span>
          </div>
          <button onClick={startScan} disabled={scanning}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "linear-gradient(135deg, #f77f00, #cc6600)", color: "#fff" }}>
            {scanning ? <RefreshCw size={13} className="animate-spin" /> : <ScanLine size={13} />}
            {scanning ? `扫描中 ${scanProgress}%` : "执行静态扫描"}
          </button>
          <button onClick={() => setMonitoring(!monitoring)}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(247,127,0,0.12)", color: ACCENT, border: "1px solid rgba(247,127,0,0.3)" }}>
            {monitoring ? <Pause size={13} /> : <Play size={13} />}
            {monitoring ? "暂停监控" : "恢复监控"}
          </button>
          <button className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(247,127,0,0.12)", color: ACCENT, border: "1px solid rgba(247,127,0,0.3)" }}>
            <Download size={13} /> 导出报告
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 rounded-xl" style={{ background: "rgba(30, 10, 0, 0.8)", border: `1px solid ${BORDER}` }}>
        {tabs.map((t, i) => (
          <button key={t} onClick={() => setActiveTab(i)} className="flex-1 py-2 rounded-lg text-xs transition-all duration-200"
            style={{
              background: activeTab === i ? "linear-gradient(135deg, #3d2000, #2a1500)" : "transparent",
              color: activeTab === i ? ACCENT : "#7a5020",
              border: activeTab === i ? `1px solid ${ACCENT}44` : "1px solid transparent",
            }}>
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto">
        {/* Tab 0: 静态扫描 */}
        {activeTab === 0 && (
          <div className="flex flex-col gap-4 h-full">
            {scanning && (
              <div className="rounded-xl p-4" style={{ background: "rgba(247,127,0,0.08)", border: "1px solid rgba(247,127,0,0.3)" }}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2 text-xs">
                    <RefreshCw size={13} className="animate-spin" style={{ color: ACCENT }} />
                    <span style={{ color: ACCENT }}>正在对交互设计文档执行静态扫描...</span>
                  </div>
                  <span className="text-xs" style={{ color: ACCENT }}>{scanProgress}%</span>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.1)" }}>
                  <div className="h-full rounded-full transition-all" style={{ width: `${scanProgress}%`, background: "linear-gradient(90deg, #f77f00, #ffd166)" }} />
                </div>
              </div>
            )}
            <div className="grid grid-cols-4 gap-3">
              {[
                { label: "扫描文件", value: "6", sub: "设计规范文档", icon: ScanLine, color: ACCENT },
                { label: "检测规则", value: "86", sub: "已加载规则集", icon: Shield, color: "#7209b7" },
                { label: "发现问题", value: "6", sub: "总计", icon: AlertTriangle, color: "#ef233c" },
                { label: "已修复", value: "0", sub: "本次扫描", icon: CheckCircle, color: "#06d6a0" },
              ].map((m) => {
                const Icon = m.icon;
                return (
                  <div key={m.label} className="rounded-xl p-4 flex items-center gap-3"
                    style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                    <div className="w-10 h-10 rounded-xl flex items-center justify-center"
                      style={{ background: `${m.color}18`, border: `1px solid ${m.color}33` }}>
                      <Icon size={18} style={{ color: m.color }} />
                    </div>
                    <div>
                      <div className="text-xl font-bold" style={{ color: m.color }}>{m.value}</div>
                      <div className="text-xs" style={{ color: "#e2e8f0" }}>{m.label}</div>
                      <div className="text-xs" style={{ color: "#7a5020" }}>{m.sub}</div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="flex-1 rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <ScanLine size={15} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>静态扫描问题列表</span>
                </div>
                <div className="flex gap-2">
                  {["高", "中", "低"].map((s) => (
                    <span key={s} className="text-xs px-2 py-0.5 rounded" style={{ background: `${severityColor(s)}18`, color: severityColor(s) }}>
                      {s}危
                    </span>
                  ))}
                </div>
              </div>
              <table className="w-full text-xs">
                <thead>
                  <tr style={{ borderBottom: `1px solid ${BORDER}` }}>
                    {["问题ID", "文件", "行号", "类型", "描述", "严重度", "规则"].map((h) => (
                      <th key={h} className="pb-2 text-left" style={{ color: "#7a5020" }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {staticIssues.map((issue) => (
                    <tr key={issue.id} style={{ borderBottom: "1px solid rgba(61,32,0,0.5)" }}>
                      <td className="py-2.5" style={{ color: ACCENT }}>{issue.id}</td>
                      <td style={{ color: "#cc9955", fontFamily: "monospace" }} className="pr-2">{issue.file.length > 20 ? issue.file.slice(0, 20) + "…" : issue.file}</td>
                      <td style={{ color: "#7a5020" }}>{issue.line}</td>
                      <td style={{ color: "#e2e8f0" }}>{issue.type}</td>
                      <td style={{ color: "#cc9955", maxWidth: 200 }} className="pr-4">{issue.desc}</td>
                      <td>
                        <span className="px-2 py-0.5 rounded text-xs" style={{ background: `${severityColor(issue.severity)}18`, color: severityColor(issue.severity) }}>
                          {issue.severity}
                        </span>
                      </td>
                      <td className="font-mono" style={{ color: "#4a7a9b" }}>{issue.rule}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tab 1: 动态监控 */}
        {activeTab === 1 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <Activity size={15} style={{ color: ACCENT }} />
                    <span className="text-xs" style={{ color: ACCENT }}>实时交互流监控</span>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs">
                    <span className="w-1.5 h-1.5 rounded-full animate-pulse" style={{ background: "#06d6a0" }} />
                    <span style={{ color: "#06d6a0" }}>LIVE · 刷新间隔 2s</span>
                  </div>
                </div>
                <ResponsiveContainer width="100%" height={220}>
                  <AreaChart data={flowData}>
                    <defs>
                      <linearGradient id="voiceGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#00b4d8" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#00b4d8" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="touchGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={ACCENT} stopOpacity={0.3} />
                        <stop offset="95%" stopColor={ACCENT} stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="conflictGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#ef233c" stopOpacity={0.4} />
                        <stop offset="95%" stopColor="#ef233c" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#3d2000" />
                    <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#7a5020" }} />
                    <YAxis tick={{ fontSize: 10, fill: "#7a5020" }} />
                    <Tooltip contentStyle={{ background: "#1a0d00", border: "1px solid #3d2000", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Area type="monotone" dataKey="voice" name="语音流" stroke="#00b4d8" fill="url(#voiceGrad)" strokeWidth={2} />
                    <Area type="monotone" dataKey="touch" name="触控流" stroke={ACCENT} fill="url(#touchGrad)" strokeWidth={2} />
                    <Area type="monotone" dataKey="conflict" name="冲突事件" stroke="#ef233c" fill="url(#conflictGrad)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="grid grid-cols-3 gap-3">
                {[
                  { label: "当前语音交互率", value: `${(Math.random() * 3 + 2).toFixed(1)}/s`, color: "#00b4d8" },
                  { label: "当前触控交互率", value: `${(Math.random() * 2 + 1).toFixed(1)}/s`, color: ACCENT },
                  { label: "活跃冲突数", value: tick % 7 === 0 ? "3" : tick % 4 === 0 ? "2" : "1", color: "#ef233c" },
                ].map((m) => (
                  <div key={m.label} className="rounded-xl p-4 text-center" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                    <div className="text-2xl font-bold mb-1" style={{ color: m.color }}>{m.value}</div>
                    <div className="text-xs" style={{ color: "#7a5020" }}>{m.label}</div>
                  </div>
                ))}
              </div>
              <div className="flex-1 rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center justify-between mb-3">
                  <div className="text-xs" style={{ color: ACCENT }}>消解引擎状态</div>
                  <span className="text-xs px-2 py-0.5 rounded" style={{ background: "rgba(6,214,160,0.15)", color: "#06d6a0" }}>运行中</span>
                </div>
                <div className="grid grid-cols-4 gap-2">
                  {["优先级策略", "时窗分割", "意图融合", "人工确认"].map((s, i) => (
                    <div key={s} className="rounded-lg p-3 text-center" style={{ background: "rgba(0,30,0,0.4)", border: "1px solid rgba(6,214,160,0.2)" }}>
                      <div className="w-2 h-2 rounded-full mx-auto mb-2" style={{ background: [i, tick % 4].includes(i) ? "#06d6a0" : "#4a7a9b" }} />
                      <div className="text-xs" style={{ color: "#7aadcc" }}>{s}</div>
                      <div className="text-xs mt-1" style={{ color: "#4a7a9b" }}>{["92%", "78%", "87%", "99%"][i]}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Right: Event Log */}
            <div className="rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Eye size={14} style={{ color: ACCENT }} />
                  <span className="text-xs" style={{ color: ACCENT }}>实时事件日志</span>
                </div>
                <span className="text-xs" style={{ color: "#4a7a9b" }}>滚动更新</span>
              </div>
              <div className="flex flex-col gap-2 overflow-auto">
                {liveEvents.map((e, i) => (
                  <div key={i} className="rounded-lg p-3" style={{ background: "rgba(0,20,0,0.4)", border: `1px solid ${e.color}22` }}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-mono" style={{ color: "#4a7a9b" }}>{e.time}</span>
                      <span className="text-xs px-1.5 py-0.5 rounded" style={{ background: `${e.color}18`, color: e.color }}>{e.severity}</span>
                    </div>
                    <div className="text-xs" style={{ color: e.color }}>{e.type}</div>
                    <div className="text-xs mt-0.5" style={{ color: "#7a8090" }}>{e.desc}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: 可视化报告 */}
        {activeTab === 2 && (
          <div className="grid grid-cols-2 gap-4 h-full">
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>冲突类型分布</div>
              <ResponsiveContainer width="100%" height={250}>
                <PieChart>
                  <Pie data={conflictTypeData} cx="50%" cy="50%" innerRadius={60} outerRadius={100}
                    dataKey="value" label={({ name, value }) => `${name}: ${value}%`} labelLine={{ stroke: "#4a7a9b" }}>
                    {conflictTypeData.map((entry, index) => (
                      <Cell key={index} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: "#1a0d00", border: "1px solid #3d2000", borderRadius: 8, fontSize: 11 }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>各模态质量雷达图</div>
              <ResponsiveContainer width="100%" height={250}>
                <RadarChart data={radarData}>
                  <PolarGrid stroke="#3d2000" />
                  <PolarAngleAxis dataKey="subject" tick={{ fontSize: 10, fill: "#7a5020" }} />
                  <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fontSize: 9, fill: "#4a7a9b" }} />
                  <Radar name="当前版本" dataKey="A" stroke={ACCENT} fill={ACCENT} fillOpacity={0.2} />
                  <Radar name="优化目标" dataKey="B" stroke="#06d6a0" fill="#06d6a0" fillOpacity={0.1} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
            <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs mb-3" style={{ color: ACCENT }}>冲突消解漏斗</div>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={resolutionRateData} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#3d2000" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 10, fill: "#7a5020" }} />
                  <YAxis type="category" dataKey="phase" tick={{ fontSize: 10, fill: "#7a5020" }} width={70} />
                  <Tooltip contentStyle={{ background: "#1a0d00", border: "1px solid #3d2000", borderRadius: 8, fontSize: 11 }} />
                  <Bar dataKey="rate" name="处理率(%)" fill={ACCENT} radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="text-xs" style={{ color: ACCENT }}>综合评估结论</div>
              {[
                { label: "静态扫描发现率", value: 94, color: ACCENT },
                { label: "动态冲突捕获率", value: 88, color: "#ef233c" },
                { label: "自动消解成功率", value: 64, color: "#06d6a0" },
                { label: "平均消解延迟", value: 28, suffix: "ms", color: "#7209b7" },
                { label: "系统可用性", value: 99, color: "#00b4d8" },
              ].map((m) => (
                <div key={m.label}>
                  <div className="flex justify-between text-xs mb-1">
                    <span style={{ color: "#cc9955" }}>{m.label}</span>
                    <span style={{ color: m.color }}>{m.value}{m.suffix || "%"}</span>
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
