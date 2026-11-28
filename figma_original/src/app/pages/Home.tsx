import { useNavigate } from "react-router";
import {
  GitBranch,
  AlertTriangle,
  Shield,
  Mic,
  Eye,
  ArrowRight,
  Activity,
  CheckCircle,
  Clock,
  Database,
} from "lucide-react";

const modules = [
  {
    id: 1,
    path: "/module1",
    icon: GitBranch,
    title: "多模态交互逻辑建模与验证",
    subtitle: "Multimodal Interaction Logic Modeling & Verification",
    description:
      "能够导入飞行任务场景，对多模态交互日志或仿真数据进行逻辑建模、冲突检测和消解策略模拟，并输出分析报告。",
    accentColor: "#00b4d8",
    glowColor: "rgba(0, 180, 216, 0.25)",
    borderColor: "#0077b6",
    gradientFrom: "#003d5c",
    gradientTo: "#001a2c",
    tags: ["逻辑建模", "冲突检测", "消解策略", "分析报告"],
    status: "就绪",
    statusColor: "#06d6a0",
    stats: [
      { label: "已加载场景", value: "12" },
      { label: "交互序列", value: "348" },
    ],
  },
  {
    id: 2,
    path: "/module2",
    icon: AlertTriangle,
    title: "多模态交互冲突检测与消解",
    subtitle: "Conflict Detection & Resolution",
    description:
      "能够对多模态交互设计进行静态扫描，并在仿真或实机环境中对运行时的交互流进行动态监控和消解，提供可视化分析报告。",
    accentColor: "#f77f00",
    glowColor: "rgba(247, 127, 0, 0.25)",
    borderColor: "#cc6600",
    gradientFrom: "#3d2000",
    gradientTo: "#1a0d00",
    tags: ["静态扫描", "动态监控", "冲突消解", "可视化报告"],
    status: "监控中",
    statusColor: "#f77f00",
    stats: [
      { label: "检测规则", value: "86" },
      { label: "活动冲突", value: "3" },
    ],
  },
  {
    id: 3,
    path: "/module3",
    icon: Shield,
    title: "整体交互约束建模与验证",
    subtitle: "Overall Interaction Constraint Modeling & Verification",
    description:
      "能够加载约束模型、驱动数字人执行任务、实时监控交互过程、自动检测约束违规，并生成综合验证报告。",
    accentColor: "#7209b7",
    glowColor: "rgba(114, 9, 183, 0.3)",
    borderColor: "#560bad",
    gradientFrom: "#2d0047",
    gradientTo: "#12001e",
    tags: ["约束建模", "数字人驱动", "实时监控", "违规检测"],
    status: "验证中",
    statusColor: "#b48aea",
    stats: [
      { label: "约束规则", value: "124" },
      { label: "完成率", value: "89%" },
    ],
  },
  {
    id: 4,
    path: "/module4",
    icon: Mic,
    title: "驾驶舱语音交互约束分析",
    subtitle: "Cockpit Voice Interaction Constraint Analysis",
    description:
      "能够加载噪声数据库，驱动语音识别模型，执行语音识别性能评估，并自动生成包含噪声特性、模型参数、WER性能曲线等在内的综合分析报告。",
    accentColor: "#06d6a0",
    glowColor: "rgba(6, 214, 160, 0.25)",
    borderColor: "#04a87d",
    gradientFrom: "#003322",
    gradientTo: "#001510",
    tags: ["噪声数据库", "语音识别", "WER分析", "性能评估"],
    status: "分析中",
    statusColor: "#06d6a0",
    stats: [
      { label: "噪声样本", value: "2,840" },
      { label: "平均WER", value: "4.7%" },
    ],
  },
  {
    id: 5,
    path: "/module5",
    icon: Eye,
    title: "驾驶舱机组感知交互约束分析",
    subtitle: "Crew Perception Interaction Constraint Analysis",
    description:
      "能够自动化地加载候选模型、运行标准化的测试数据集、记录精度、延迟、功耗等多维指标，并生成直观的对比报告和可视化图表，辅助决策。",
    accentColor: "#e63946",
    glowColor: "rgba(230, 57, 70, 0.25)",
    borderColor: "#c1121f",
    gradientFrom: "#3d0008",
    gradientTo: "#1a0003",
    tags: ["候选模型", "多维指标", "对比分析", "决策辅助"],
    status: "运行中",
    statusColor: "#e63946",
    stats: [
      { label: "候选模型", value: "8" },
      { label: "测试样本", value: "5,120" },
    ],
  },
];

const systemMetrics = [
  { icon: Activity, label: "系统负载", value: "42%", color: "#00b4d8" },
  { icon: CheckCircle, label: "模块在线", value: "5/5", color: "#06d6a0" },
  { icon: Clock, label: "运行时长", value: "128h", color: "#f77f00" },
  { icon: Database, label: "数据总量", value: "24.6GB", color: "#7209b7" },
];

export function Home() {
  const navigate = useNavigate();

  return (
    <div className="p-6 flex flex-col gap-6 min-h-full">
      {/* Hero Banner */}
      <div
        className="rounded-2xl p-6 flex items-center justify-between relative overflow-hidden"
        style={{
          background: "linear-gradient(135deg, #0c1f3a 0%, #0d2b4a 50%, #071628 100%)",
          border: "1px solid #1a3a5c",
          boxShadow: "0 8px 32px rgba(0, 180, 216, 0.12)",
        }}
      >
        {/* Background decorative elements */}
        <div
          className="absolute inset-0 opacity-10"
          style={{
            backgroundImage:
              "radial-gradient(circle at 20% 50%, #00b4d8 0%, transparent 50%), radial-gradient(circle at 80% 50%, #7209b7 0%, transparent 50%)",
          }}
        />
        <div className="relative z-10">
          <div
            className="text-xs mb-2 tracking-widest"
            style={{ color: "#00b4d8" }}
          >
            INTELLIGENT COCKPIT INTERACTION DESIGN PLATFORM · 智能驾驶舱交互设计平台
          </div>
          <h1
            className="text-2xl mb-2"
            style={{ color: "#e2e8f0", letterSpacing: "0.02em" }}
          >
            民用飞机智能驾驶舱交互设计工具平台
          </h1>
          <p className="text-sm max-w-2xl" style={{ color: "#7aadcc", lineHeight: "1.6" }}>
            集成多模态交互建模、冲突检测、约束验证、语音分析和感知评估于一体的综合性航空人机交互设计与验证平台，
            支持飞行任务全生命周期的交互设计研究与安全性评估。
          </p>
        </div>
        {/* System Metrics */}
        <div className="relative z-10 flex gap-4">
          {systemMetrics.map((m) => {
            const Icon = m.icon;
            return (
              <div
                key={m.label}
                className="flex flex-col items-center gap-1 px-4 py-3 rounded-xl"
                style={{
                  background: "rgba(255,255,255,0.04)",
                  border: "1px solid rgba(255,255,255,0.08)",
                  minWidth: 80,
                }}
              >
                <Icon size={16} style={{ color: m.color }} />
                <div className="text-lg font-bold" style={{ color: m.color }}>
                  {m.value}
                </div>
                <div className="text-xs text-center" style={{ color: "#4a7a9b", lineHeight: 1.2 }}>
                  {m.label}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Modules Grid */}
      <div className="grid grid-cols-3 gap-5">
        {modules.slice(0, 3).map((mod) => (
          <ModuleCard key={mod.id} mod={mod} onClick={() => navigate(mod.path)} />
        ))}
      </div>
      <div className="grid grid-cols-2 gap-5 mx-auto w-full max-w-4xl">
        {modules.slice(3).map((mod) => (
          <ModuleCard key={mod.id} mod={mod} onClick={() => navigate(mod.path)} />
        ))}
      </div>
    </div>
  );
}

function ModuleCard({
  mod,
  onClick,
}: {
  mod: (typeof modules)[0];
  onClick: () => void;
}) {
  const Icon = mod.icon;
  return (
    <div
      onClick={onClick}
      className="rounded-2xl p-5 cursor-pointer flex flex-col gap-4 relative overflow-hidden transition-all duration-300 group"
      style={{
        background: `linear-gradient(145deg, ${mod.gradientFrom} 0%, ${mod.gradientTo} 100%)`,
        border: `1px solid ${mod.borderColor}`,
        boxShadow: `0 4px 24px ${mod.glowColor}`,
      }}
      onMouseEnter={(e) => {
        (e.currentTarget as HTMLDivElement).style.transform = "translateY(-4px)";
        (e.currentTarget as HTMLDivElement).style.boxShadow = `0 12px 40px ${mod.glowColor}`;
      }}
      onMouseLeave={(e) => {
        (e.currentTarget as HTMLDivElement).style.transform = "translateY(0)";
        (e.currentTarget as HTMLDivElement).style.boxShadow = `0 4px 24px ${mod.glowColor}`;
      }}
    >
      {/* Background glow */}
      <div
        className="absolute top-0 right-0 w-32 h-32 rounded-full opacity-10 pointer-events-none"
        style={{
          background: mod.accentColor,
          filter: "blur(40px)",
          transform: "translate(30%, -30%)",
        }}
      />

      {/* Header */}
      <div className="flex items-start justify-between relative z-10">
        <div
          className="flex items-center justify-center w-11 h-11 rounded-xl"
          style={{
            background: `linear-gradient(135deg, ${mod.accentColor}33, ${mod.accentColor}11)`,
            border: `1px solid ${mod.accentColor}44`,
          }}
        >
          <Icon size={22} style={{ color: mod.accentColor }} />
        </div>
        <div className="flex items-center gap-1.5">
          <span
            className="w-2 h-2 rounded-full"
            style={{ background: mod.statusColor, boxShadow: `0 0 6px ${mod.statusColor}` }}
          />
          <span className="text-xs" style={{ color: mod.statusColor }}>
            {mod.status}
          </span>
        </div>
      </div>

      {/* Title */}
      <div className="relative z-10">
        <h3 className="text-sm mb-0.5" style={{ color: "#e2e8f0" }}>
          {mod.title}
        </h3>
        <p className="text-xs" style={{ color: mod.accentColor, opacity: 0.7 }}>
          {mod.subtitle}
        </p>
      </div>

      {/* Description */}
      <p className="text-xs leading-relaxed relative z-10" style={{ color: "#7aadcc", lineHeight: "1.6" }}>
        {mod.description}
      </p>

      {/* Tags */}
      <div className="flex flex-wrap gap-1.5 relative z-10">
        {mod.tags.map((tag) => (
          <span
            key={tag}
            className="px-2 py-0.5 rounded text-xs"
            style={{
              background: `${mod.accentColor}18`,
              border: `1px solid ${mod.accentColor}33`,
              color: mod.accentColor,
            }}
          >
            {tag}
          </span>
        ))}
      </div>

      {/* Stats + Action */}
      <div className="flex items-center justify-between relative z-10 pt-2 border-t" style={{ borderColor: `${mod.accentColor}22` }}>
        <div className="flex gap-4">
          {mod.stats.map((s) => (
            <div key={s.label}>
              <div className="text-sm font-semibold" style={{ color: mod.accentColor }}>
                {s.value}
              </div>
              <div className="text-xs" style={{ color: "#4a7a9b" }}>
                {s.label}
              </div>
            </div>
          ))}
        </div>
        <div
          className="flex items-center gap-1 text-xs transition-all duration-200 group-hover:gap-2"
          style={{ color: mod.accentColor }}
        >
          进入模块
          <ArrowRight size={13} />
        </div>
      </div>
    </div>
  );
}
