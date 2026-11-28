import { useState, useEffect } from "react";
import { useNavigate } from "react-router";
import {
  Shield,
  User,
  Activity,
  FileText,
  ArrowLeft,
  Upload,
  Play,
  Pause,
  CheckCircle,
  XCircle,
  AlertTriangle,
  RefreshCw,
  Download,
  Cpu,
  Clock,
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
  AreaChart,
  Area,
} from "recharts";

const ACCENT = "#7209b7";
const ACCENT2 = "#b48aea";
const BG_CARD = "rgba(25, 0, 45, 0.65)";
const BORDER = "#2d0047";

const tabs = ["约束模型加载", "数字人任务驱动", "实时监控", "综合验证报告"];

const constraintModels = [
  { id: "CM-001", name: "触控交互安全约束集", version: "v3.2", rules: 28, status: "已加载", coverage: 94 },
  { id: "CM-002", name: "语音指令时序约束", version: "v2.1", rules: 15, status: "已加载", coverage: 87 },
  { id: "CM-003", name: "多模态融合一致性约束", version: "v1.8", rules: 22, status: "加载中", coverage: 0 },
  { id: "CM-004", name: "飞行关键阶段交互禁止约束", version: "v4.0", rules: 12, status: "已加载", coverage: 100 },
  { id: "CM-005", name: "机组工作负荷上限约束", version: "v2.6", rules: 19, status: "待加载", coverage: 0 },
];

const taskQueue = [
  { id: "T-001", name: "起飞检查单操作序列", avatar: "A", phase: "执行中", progress: 67, violations: 0, color: "#06d6a0" },
  { id: "T-002", name: "ECAM警报响应程序", avatar: "B", phase: "排队中", progress: 0, violations: 0, color: "#4a7a9b" },
  { id: "T-003", name: "自动驾驶模式切换", avatar: "A", phase: "已完成", progress: 100, violations: 2, color: "#f77f00" },
  { id: "T-004", name: "无线电频率设置流程", avatar: "B", phase: "已完成", progress: 100, violations: 0, color: "#06d6a0" },
  { id: "T-005", name: "备用仪表切换程序", avatar: "A", phase: "暂停", progress: 43, violations: 1, color: "#ef233c" },
];

const generateMonitorData = () =>
  Array.from({ length: 30 }, (_, i) => ({
    t: `${i * 2}s`,
    workload: 40 + Math.random() * 40,
    violations: Math.random() > 0.85 ? 1 : 0,
    compliance: 80 + Math.random() * 18,
  }));

const violationHistory = [
  { time: "14:12:33", rule: "CM-001-R07", desc: "触控操作间隔低于安全阈值 (0.3s < 0.5s)", severity: "中", task: "T-001" },
  { time: "14:09:18", rule: "CM-002-R03", desc: "语音确认超时，自动驾驶未收到有效指令", severity: "高", task: "T-003" },
  { time: "14:09:05", rule: "CM-004-R01", desc: "进近阶段发出非必要语音指令", severity: "高", task: "T-003" },
  { time: "14:07:44", rule: "CM-001-R12", desc: "手势输入在禁止区域触发", severity: "中", task: "T-005" },
];

const reportData = [
  { scenario: "起飞", 约束满足: 95, 违规次数: 1, 覆盖率: 94 },
  { scenario: "爬升", 约束满足: 98, 违规次数: 0, 覆盖率: 91 },
  { scenario: "巡航", 约束满足: 92, 违规次数: 2, 覆盖率: 88 },
  { scenario: "下降", 约束满足: 89, 违规次数: 3, 覆盖率: 96 },
  { scenario: "进近", 约束满足: 85, 违规次数: 4, 覆盖率: 100 },
  { scenario: "着陆", 约束满足: 93, 违规次数: 1, 覆盖率: 97 },
];

export function Module3() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState(0);
  const [simRunning, setSimRunning] = useState(true);
  const [monitorData, setMonitorData] = useState(generateMonitorData());
  const [digitalHumanPos, setDigitalHumanPos] = useState({ x: 50, y: 60 });
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (simRunning) {
      const timer = setInterval(() => {
        setMonitorData(generateMonitorData());
        setDigitalHumanPos({ x: 30 + Math.random() * 40, y: 40 + Math.random() * 30 });
        setTick((t) => t + 1);
      }, 2500);
      return () => clearInterval(timer);
    }
  }, [simRunning]);

  const statusColor = (s: string) => {
    if (s === "已加载") return "#06d6a0";
    if (s === "加载中") return "#f77f00";
    return "#4a7a9b";
  };

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3 rounded-xl"
        style={{ background: "linear-gradient(135deg, #2d0047 0%, #12001e 100%)", border: "1px solid #560bad" }}>
        <div className="flex items-center gap-3">
          <button onClick={() => navigate("/")} className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg"
            style={{ background: "rgba(114,9,183,0.15)", color: ACCENT2, border: "1px solid rgba(114,9,183,0.4)" }}>
            <ArrowLeft size={13} /> 返回主控台
          </button>
          <div>
            <div className="text-xs" style={{ color: "#7040a0" }}>MODULE 03 · CONSTRAINT MODELING & VERIFICATION</div>
            <div className="text-sm" style={{ color: "#e2e8f0" }}>整体交互约束建模与验证软件工具</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs">
            <span className="w-2 h-2 rounded-full animate-pulse" style={{ background: simRunning ? ACCENT2 : "#4a7a9b" }} />
            <span style={{ color: simRunning ? ACCENT2 : "#4a7a9b" }}>{simRunning ? "数字人仿真运行中" : "仿真已暂停"}</span>
          </div>
          <button onClick={() => setSimRunning(!simRunning)}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "linear-gradient(135deg, #7209b7, #560bad)", color: "#fff" }}>
            {simRunning ? <Pause size={13} /> : <Play size={13} />}
            {simRunning ? "暂停仿真" : "启动仿真"}
          </button>
          <button className="flex items-center gap-2 px-4 py-1.5 rounded-lg text-xs"
            style={{ background: "rgba(114,9,183,0.15)", color: ACCENT2, border: "1px solid rgba(114,9,183,0.4)" }}>
            <Download size={13} /> 生成报告
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 p-1 rounded-xl" style={{ background: "rgba(15,0,30,0.8)", border: `1px solid ${BORDER}` }}>
        {tabs.map((t, i) => (
          <button key={t} onClick={() => setActiveTab(i)} className="flex-1 py-2 rounded-lg text-xs transition-all duration-200"
            style={{
              background: activeTab === i ? "linear-gradient(135deg, #2d0047, #1a0030)" : "transparent",
              color: activeTab === i ? ACCENT2 : "#4a2060",
              border: activeTab === i ? `1px solid ${ACCENT}55` : "1px solid transparent",
            }}>
            {t}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto">
        {/* Tab 0: 约束模型加载 */}
        {activeTab === 0 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center gap-2 mb-4">
                  <Upload size={14} style={{ color: ACCENT2 }} />
                  <span className="text-xs" style={{ color: ACCENT2 }}>约束模型导入</span>
                </div>
                <div className="rounded-xl py-6 flex flex-col items-center gap-2 cursor-pointer mb-3"
                  style={{ border: `2px dashed ${ACCENT}44`, background: "rgba(114,9,183,0.05)" }}>
                  <Shield size={28} style={{ color: `${ACCENT}66` }} />
                  <div className="text-xs text-center" style={{ color: "#7040a0" }}>
                    加载约束模型文件<br /><span style={{ color: ACCENT2 }}>支持 .cml .json .xml</span>
                  </div>
                </div>
                <div className="flex flex-col gap-2">
                  <div className="text-xs mb-1" style={{ color: "#4a2060" }}>约束类型</div>
                  {["安全约束", "时序约束", "一致性约束", "禁止操作约束", "工作负荷约束"].map((t) => (
                    <div key={t} className="flex items-center gap-2 text-xs" style={{ color: "#9060c0" }}>
                      <CheckCircle size={11} style={{ color: ACCENT2 }} /> {t}
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-xl p-4 flex-1" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT2 }}>总体加载状态</div>
                <div className="flex flex-col gap-3">
                  {[
                    { label: "已加载约束集", value: "3/5", color: "#06d6a0" },
                    { label: "总约束规则数", value: "96", color: ACCENT2 },
                    { label: "平均覆盖率", value: "70.2%", color: "#f77f00" },
                  ].map((m) => (
                    <div key={m.label} className="text-center py-2 rounded-lg" style={{ background: "rgba(114,9,183,0.12)", border: "1px solid rgba(114,9,183,0.2)" }}>
                      <div className="text-xl font-bold" style={{ color: m.color }}>{m.value}</div>
                      <div className="text-xs" style={{ color: "#7040a0" }}>{m.label}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="col-span-2 rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center gap-2">
                <Shield size={14} style={{ color: ACCENT2 }} />
                <span className="text-xs" style={{ color: ACCENT2 }}>约束模型列表</span>
              </div>
              {constraintModels.map((m) => (
                <div key={m.id} className="rounded-xl p-4" style={{ background: "rgba(30,0,60,0.5)", border: `1px solid ${m.status === "已加载" ? "#4d1080" : "rgba(45,0,71,0.5)"}` }}>
                  <div className="flex items-center justify-between mb-2">
                    <div>
                      <span className="text-xs font-mono mr-2" style={{ color: ACCENT }}>{m.id}</span>
                      <span className="text-xs" style={{ color: "#e2e8f0" }}>{m.name}</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-xs" style={{ color: "#4a2060" }}>{m.version}</span>
                      <span className="text-xs px-2 py-0.5 rounded" style={{ background: `${statusColor(m.status)}18`, color: statusColor(m.status) }}>{m.status}</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-4 text-xs" style={{ color: "#7040a0" }}>
                    <span>{m.rules} 条规则</span>
                    {m.coverage > 0 && (
                      <div className="flex items-center gap-2 flex-1">
                        <span>覆盖率</span>
                        <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.1)" }}>
                          <div className="h-full rounded-full" style={{ width: `${m.coverage}%`, background: `linear-gradient(90deg, ${ACCENT}, ${ACCENT2})` }} />
                        </div>
                        <span style={{ color: ACCENT2 }}>{m.coverage}%</span>
                      </div>
                    )}
                    {m.status === "待加载" && (
                      <button className="ml-auto text-xs px-3 py-1 rounded-lg" style={{ background: "rgba(114,9,183,0.2)", color: ACCENT2, border: "1px solid rgba(114,9,183,0.4)" }}>
                        加载模型
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 1: 数字人任务驱动 */}
        {activeTab === 1 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            {/* Digital Human Viz */}
            <div className="col-span-2 flex flex-col gap-4">
              <div className="rounded-xl p-4 relative overflow-hidden" style={{ background: BG_CARD, border: `1px solid ${BORDER}`, minHeight: 280 }}>
                <div className="flex items-center gap-2 mb-3">
                  <User size={14} style={{ color: ACCENT2 }} />
                  <span className="text-xs" style={{ color: ACCENT2 }}>数字人驾驶舱仿真视图</span>
                  {simRunning && <span className="text-xs px-2 py-0.5 rounded animate-pulse" style={{ background: "rgba(180,138,234,0.15)", color: ACCENT2 }}>LIVE</span>}
                </div>
                {/* Cockpit SVG */}
                <svg width="100%" height="220" viewBox="0 0 700 220">
                  {/* Cockpit background */}
                  <rect x="0" y="0" width="700" height="220" fill="rgba(10,0,25,0.8)" rx="8" />
                  {/* Main displays */}
                  <rect x="80" y="30" width="160" height="120" fill="rgba(114,9,183,0.15)" stroke={`${ACCENT}55`} strokeWidth="1" rx="4" />
                  <text x="160" y="55" textAnchor="middle" fill={ACCENT2} fontSize="10">PFD — 主飞行显示器</text>
                  <rect x="90" y="65" width="140" height="75" fill="rgba(20,0,40,0.8)" stroke="rgba(114,9,183,0.3)" strokeWidth="0.5" rx="2" />
                  <circle cx="160" cy="100" r="25" fill="none" stroke={ACCENT2} strokeWidth="1" />
                  <line x1="160" y1="75" x2="160" y2="100" stroke="#00b4d8" strokeWidth="2" />
                  <line x1="160" y1="100" x2="178" y2="108" stroke="#06d6a0" strokeWidth="2" />

                  <rect x="270" y="30" width="160" height="120" fill="rgba(0,100,180,0.12)" stroke="rgba(0,180,216,0.4)" strokeWidth="1" rx="4" />
                  <text x="350" y="55" textAnchor="middle" fill="#00b4d8" fontSize="10">ND — 导航显示器</text>
                  <circle cx="350" cy="102" r="40" fill="none" stroke="rgba(0,180,216,0.3)" strokeWidth="1" />
                  <circle cx="350" cy="102" r="25" fill="none" stroke="rgba(0,180,216,0.2)" strokeWidth="0.5" />
                  <line x1="350" y1="62" x2="350" y2="142" stroke="rgba(0,180,216,0.2)" strokeWidth="0.5" />
                  <line x1="310" y1="102" x2="390" y2="102" stroke="rgba(0,180,216,0.2)" strokeWidth="0.5" />
                  <polygon points="350,75 346,85 354,85" fill="#06d6a0" />

                  <rect x="460" y="30" width="160" height="120" fill="rgba(6,214,160,0.08)" stroke="rgba(6,214,160,0.3)" strokeWidth="1" rx="4" />
                  <text x="540" y="55" textAnchor="middle" fill="#06d6a0" fontSize="10">ECAM — 发动机告警</text>

                  {/* MCP */}
                  <rect x="220" y="160" width="260" height="40" fill="rgba(40,0,80,0.6)" stroke={`${ACCENT}33`} strokeWidth="1" rx="4" />
                  <text x="350" y="180" textAnchor="middle" fill="#7040a0" fontSize="10">模式控制面板 (MCP)</text>
                  {[0, 1, 2, 3, 4].map((i) => (
                    <rect key={i} x={240 + i * 44} y="168" width="36" height="24" fill="rgba(114,9,183,0.2)" stroke={`${ACCENT}33`} rx="2" />
                  ))}

                  {/* Digital Human */}
                  <g transform={`translate(${digitalHumanPos.x + 20}, ${digitalHumanPos.y})`} style={{ transition: "transform 1.2s ease" }}>
                    <circle cx="0" cy="-15" r="10" fill={ACCENT} opacity="0.8" />
                    <line x1="0" y1="-5" x2="0" y2="20" stroke={ACCENT2} strokeWidth="3" />
                    <line x1="0" y1="5" x2="-15" y2="15" stroke={ACCENT2} strokeWidth="2" />
                    <line x1="0" y1="5" x2="15" y2="15" stroke={ACCENT2} strokeWidth="2" />
                    <line x1="0" y1="20" x2="-10" y2="40" stroke={ACCENT2} strokeWidth="2" />
                    <line x1="0" y1="20" x2="10" y2="40" stroke={ACCENT2} strokeWidth="2" />
                    {simRunning && <circle cx="0" cy="-15" r="14" fill="none" stroke={ACCENT2} strokeWidth="1" opacity="0.5">
                      <animate attributeName="r" values="10;18;10" dur="2s" repeatCount="indefinite" />
                      <animate attributeName="opacity" values="0.5;0;0.5" dur="2s" repeatCount="indefinite" />
                    </circle>}
                    <text x="20" y="-10" fill={ACCENT2} fontSize="9">机长A</text>
                  </g>

                  {/* Second pilot */}
                  <g transform="translate(580, 120)">
                    <circle cx="0" cy="-15" r="10" fill="#00b4d8" opacity="0.8" />
                    <line x1="0" y1="-5" x2="0" y2="20" stroke="#64ccdd" strokeWidth="3" />
                    <line x1="0" y1="5" x2="-15" y2="15" stroke="#64ccdd" strokeWidth="2" />
                    <line x1="0" y1="5" x2="15" y2="15" stroke="#64ccdd" strokeWidth="2" />
                    <line x1="0" y1="20" x2="-10" y2="40" stroke="#64ccdd" strokeWidth="2" />
                    <line x1="0" y1="20" x2="10" y2="40" stroke="#64ccdd" strokeWidth="2" />
                    <text x="18" y="-10" fill="#64ccdd" fontSize="9">副驾B</text>
                  </g>
                </svg>
              </div>

              {/* Task Queue */}
              <div className="flex-1 rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center gap-2 mb-3">
                  <Cpu size={14} style={{ color: ACCENT2 }} />
                  <span className="text-xs" style={{ color: ACCENT2 }}>任务执行队列</span>
                </div>
                <div className="flex flex-col gap-2">
                  {taskQueue.map((task) => (
                    <div key={task.id} className="flex items-center gap-3 rounded-lg px-4 py-3"
                      style={{ background: "rgba(30,0,60,0.4)", border: "1px solid rgba(45,0,71,0.6)" }}>
                      <div className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold"
                        style={{ background: `${task.color}22`, color: task.color, border: `1px solid ${task.color}33` }}>
                        {task.avatar}
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center justify-between mb-1">
                          <div className="text-xs" style={{ color: "#e2e8f0" }}>{task.name}</div>
                          <div className="flex items-center gap-2">
                            {task.violations > 0 && (
                              <span className="text-xs flex items-center gap-1" style={{ color: "#f77f00" }}>
                                <AlertTriangle size={10} /> {task.violations}次违规
                              </span>
                            )}
                            <span className="text-xs px-2 py-0.5 rounded" style={{ background: `${task.color}18`, color: task.color }}>{task.phase}</span>
                          </div>
                        </div>
                        {task.progress > 0 && (
                          <div className="h-1 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                            <div className="h-full rounded-full transition-all" style={{ width: `${task.progress}%`, background: task.color }} />
                          </div>
                        )}
                      </div>
                      <span className="text-xs" style={{ color: "#4a2060" }}>{task.progress}%</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Right: Violations */}
            <div className="rounded-xl p-4 flex flex-col gap-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
              <div className="flex items-center gap-2">
                <AlertTriangle size={14} style={{ color: "#f77f00" }} />
                <span className="text-xs" style={{ color: "#f77f00" }}>约束违规记录</span>
              </div>
              <div className="flex flex-col gap-2 overflow-auto">
                {violationHistory.map((v, i) => (
                  <div key={i} className="rounded-lg p-3" style={{ background: "rgba(40,0,0,0.4)", border: "1px solid rgba(239,35,60,0.2)" }}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-mono" style={{ color: "#4a2060" }}>{v.time}</span>
                      <span className="text-xs px-1.5 py-0.5 rounded" style={{
                        background: v.severity === "高" ? "rgba(239,35,60,0.15)" : "rgba(247,127,0,0.15)",
                        color: v.severity === "高" ? "#ef233c" : "#f77f00"
                      }}>{v.severity}</span>
                    </div>
                    <div className="text-xs mb-0.5" style={{ color: ACCENT2 }}>{v.rule}</div>
                    <div className="text-xs" style={{ color: "#7040a0", lineHeight: 1.5 }}>{v.desc}</div>
                    <div className="text-xs mt-1" style={{ color: "#4a2060" }}>任务: {v.task}</div>
                  </div>
                ))}
              </div>
              <div className="rounded-lg p-3 mt-auto" style={{ background: "rgba(114,9,183,0.1)", border: "1px solid rgba(114,9,183,0.25)" }}>
                <div className="text-xs mb-2" style={{ color: ACCENT2 }}>违规统计</div>
                {[
                  { label: "高严重度", value: 2, color: "#ef233c" },
                  { label: "中严重度", value: 2, color: "#f77f00" },
                  { label: "低严重度", value: 0, color: "#06d6a0" },
                ].map((m) => (
                  <div key={m.label} className="flex justify-between text-xs mb-1">
                    <span style={{ color: "#7040a0" }}>{m.label}</span>
                    <span style={{ color: m.color }}>{m.value} 次</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: 实时监控 */}
        {activeTab === 2 && (
          <div className="flex flex-col gap-4 h-full">
            <div className="grid grid-cols-4 gap-3">
              {[
                { label: "当前工作负荷", value: `${(55 + tick * 3) % 40 + 55}%`, color: ACCENT2, icon: Activity },
                { label: "约束满足率", value: "91.4%", color: "#06d6a0", icon: CheckCircle },
                { label: "本次违规", value: "4", color: "#f77f00", icon: AlertTriangle },
                { label: "监控时长", value: `${Math.floor(tick * 2.5 / 60)}m ${(tick * 2.5 | 0) % 60}s`, color: "#00b4d8", icon: Clock },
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
                      <div className="text-xs" style={{ color: "#7040a0" }}>{m.label}</div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="grid grid-cols-2 gap-4 flex-1">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT2 }}>机组工作负荷实时曲线</div>
                <ResponsiveContainer width="100%" height={200}>
                  <AreaChart data={monitorData}>
                    <defs>
                      <linearGradient id="wlGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={ACCENT} stopOpacity={0.4} />
                        <stop offset="95%" stopColor={ACCENT} stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2d0047" />
                    <XAxis dataKey="t" tick={{ fontSize: 9, fill: "#4a2060" }} interval={4} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 9, fill: "#4a2060" }} />
                    <Tooltip contentStyle={{ background: "#12001e", border: "1px solid #2d0047", borderRadius: 8, fontSize: 11 }} />
                    <Area type="monotone" dataKey="workload" name="工作负荷%" stroke={ACCENT2} fill="url(#wlGrad)" strokeWidth={2} />
                    <Line type="monotone" dataKey="compliance" name="约束满足%" stroke="#06d6a0" strokeWidth={1.5} dot={false} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT2 }}>约束满足状态矩阵</div>
                <div className="grid grid-cols-5 gap-1.5">
                  {Array.from({ length: 30 }, (_, i) => {
                    const isViolation = [3, 8, 14, 21].includes(i);
                    const isPending = [22, 23, 24, 25, 26, 27, 28, 29].includes(i);
                    return (
                      <div key={i} className="h-8 rounded flex items-center justify-center text-xs"
                        style={{
                          background: isPending ? "rgba(255,255,255,0.05)" : isViolation ? "rgba(239,35,60,0.2)" : "rgba(6,214,160,0.15)",
                          border: `1px solid ${isPending ? "rgba(255,255,255,0.08)" : isViolation ? "rgba(239,35,60,0.4)" : "rgba(6,214,160,0.3)"}`,
                          color: isPending ? "#2a1060" : isViolation ? "#ef233c" : "#06d6a0",
                        }}>
                        {isPending ? "—" : isViolation ? "✗" : "✓"}
                      </div>
                    );
                  })}
                </div>
                <div className="flex gap-4 mt-3 text-xs">
                  <span className="flex items-center gap-1" style={{ color: "#06d6a0" }}><div className="w-3 h-3 rounded" style={{ background: "rgba(6,214,160,0.3)" }} />满足</span>
                  <span className="flex items-center gap-1" style={{ color: "#ef233c" }}><div className="w-3 h-3 rounded" style={{ background: "rgba(239,35,60,0.3)" }} />违规</span>
                  <span className="flex items-center gap-1" style={{ color: "#4a2060" }}><div className="w-3 h-3 rounded" style={{ background: "rgba(255,255,255,0.05)" }} />待检</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 3: 综合验证报告 */}
        {activeTab === 3 && (
          <div className="grid grid-cols-3 gap-4 h-full">
            <div className="col-span-2 flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT2 }}>各飞行阶段约束满足率分析</div>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={reportData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2d0047" />
                    <XAxis dataKey="scenario" tick={{ fontSize: 10, fill: "#4a2060" }} />
                    <YAxis tick={{ fontSize: 10, fill: "#4a2060" }} />
                    <Tooltip contentStyle={{ background: "#12001e", border: "1px solid #2d0047", borderRadius: 8, fontSize: 11 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="约束满足" fill={ACCENT} radius={[2, 2, 0, 0]} />
                    <Bar dataKey="覆盖率" fill="#06d6a0" radius={[2, 2, 0, 0]} />
                    <Bar dataKey="违规次数" fill="#ef233c" radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="flex-1 rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="flex items-center gap-2 mb-3">
                  <FileText size={14} style={{ color: ACCENT2 }} />
                  <span className="text-xs" style={{ color: ACCENT2 }}>验证报告摘要</span>
                </div>
                <div className="flex flex-col gap-3 overflow-auto">
                  {[
                    { title: "验证范围", content: "覆盖6个飞行阶段，执行5类数字人任务，加载3个约束模型（96条规则），总仿真时长4.2小时。", color: ACCENT2 },
                    { title: "约束满足情况", content: "总体约束满足率92.0%，进近阶段满足率最低（85%），巡航阶段出现2次违规，主要集中在自动驾驶指令优先级处理。", color: "#06d6a0" },
                    { title: "关键违规分析", content: "4次违规中高严重度2次：\n① 语音确认超时导致自动驾驶指令悬空\n② 进近阶段发出非必要语音指令违反飞行静默规定", color: "#ef233c" },
                    { title: "改进建议", content: "① 优化语音确认超时阈值（建议5s→3s）\n② 进近阶段实施自动静默锁定，仅允许标准呼叫语音\n③ 增加约束CM-005（工作负荷上限）验证\n④ 扩大数字人任务覆盖，增加紧急情况场景", color: "#f77f00" },
                  ].map((s) => (
                    <div key={s.title} className="rounded-lg p-3" style={{ background: "rgba(20,0,40,0.5)", border: `1px solid ${s.color}22` }}>
                      <div className="text-xs mb-1 font-semibold" style={{ color: s.color }}>{s.title}</div>
                      <div className="text-xs whitespace-pre-line" style={{ color: "#9060c0", lineHeight: 1.6 }}>{s.content}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="flex flex-col gap-4">
              <div className="rounded-xl p-4" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                <div className="text-xs mb-3" style={{ color: ACCENT2 }}>验证评级</div>
                <div className="flex flex-col items-center gap-2">
                  <div className="text-4xl font-bold" style={{ color: ACCENT2 }}>B+</div>
                  <div className="text-xs" style={{ color: "#7040a0" }}>整体约束符合性</div>
                  <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.08)" }}>
                    <div className="h-full rounded-full" style={{ width: "78%", background: `linear-gradient(90deg, ${ACCENT}, ${ACCENT2})` }} />
                  </div>
                  <div className="text-xs" style={{ color: "#4a2060" }}>78/100分</div>
                </div>
              </div>
              {[
                { label: "约束满足率", value: 92, color: ACCENT2 },
                { label: "场景覆盖率", value: 87, color: "#06d6a0" },
                { label: "无违规任务比", value: 60, color: "#f77f00" },
                { label: "数字人轨迹正确率", value: 94, color: "#00b4d8" },
              ].map((m) => (
                <div key={m.label} className="rounded-xl p-3" style={{ background: BG_CARD, border: `1px solid ${BORDER}` }}>
                  <div className="flex justify-between text-xs mb-1.5">
                    <span style={{ color: "#7040a0" }}>{m.label}</span>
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
