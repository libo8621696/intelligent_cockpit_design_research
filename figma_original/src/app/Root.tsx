import { Outlet, useNavigate, useLocation } from "react-router";
import { Plane, Home, ChevronRight } from "lucide-react";

const moduleNames: Record<string, string> = {
  "/module1": "多模态交互逻辑建模与验证",
  "/module2": "多模态交互冲突检测与消解",
  "/module3": "整体交互约束建模与验证",
  "/module4": "驾驶舱语音交互约束分析",
  "/module5": "驾驶舱机组感知交互约束分析",
};

export function Root() {
  const navigate = useNavigate();
  const location = useLocation();
  const isHome = location.pathname === "/";
  const moduleName = moduleNames[location.pathname];

  return (
    <div
      className="min-h-screen flex flex-col"
      style={{
        background: "linear-gradient(135deg, #050d1a 0%, #0a1628 50%, #060f1f 100%)",
        color: "#e2e8f0",
        fontFamily: "'Segoe UI', system-ui, sans-serif",
      }}
    >
      {/* Top Header */}
      <header
        className="flex items-center justify-between px-6 py-3 border-b"
        style={{
          borderColor: "#1a3a5c",
          background: "linear-gradient(90deg, #050d1a 0%, #0c1f3a 50%, #050d1a 100%)",
          boxShadow: "0 2px 20px rgba(0, 180, 216, 0.15)",
        }}
      >
        {/* Left: Logo + Title */}
        <div className="flex items-center gap-3">
          <div
            className="flex items-center justify-center w-9 h-9 rounded-lg"
            style={{ background: "linear-gradient(135deg, #0077b6, #00b4d8)" }}
          >
            <Plane size={18} style={{ color: "#fff", transform: "rotate(45deg)" }} />
          </div>
          <div>
            <div className="text-xs" style={{ color: "#64a8d1", letterSpacing: "0.15em" }}>
              CIVIL AVIATION INTELLIGENT COCKPIT
            </div>
            <div className="text-sm font-semibold" style={{ color: "#e2e8f0", letterSpacing: "0.05em" }}>
              民用飞机智能驾驶舱交互设计工具平台
            </div>
          </div>
        </div>

        {/* Center: Breadcrumb */}
        <div className="flex items-center gap-2 text-xs" style={{ color: "#64a8d1" }}>
          <span
            className="flex items-center gap-1 cursor-pointer hover:text-cyan-400 transition-colors"
            onClick={() => navigate("/")}
          >
            <Home size={12} />
            主控台
          </span>
          {!isHome && moduleName && (
            <>
              <ChevronRight size={12} />
              <span style={{ color: "#00b4d8" }}>{moduleName}</span>
            </>
          )}
        </div>

        {/* Right: System status */}
        <div className="flex items-center gap-4 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full animate-pulse" style={{ background: "#06d6a0" }}></span>
            <span style={{ color: "#64a8d1" }}>系统运行正常</span>
          </div>
          <div style={{ color: "#1e3a5f" }}>|</div>
          <div style={{ color: "#64a8d1" }}>
            V2.4.1 · {new Date().toLocaleDateString("zh-CN")}
          </div>
          <div style={{ color: "#1e3a5f" }}>|</div>
          <div style={{ color: "#64a8d1" }}>操作员：张工程师</div>
        </div>
      </header>

      {/* Decorative top line */}
      <div
        style={{
          height: "2px",
          background: "linear-gradient(90deg, transparent, #00b4d8, #7209b7, #00b4d8, transparent)",
        }}
      />

      {/* Main Content */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>

      {/* Footer */}
      <footer
        className="flex items-center justify-between px-6 py-2 text-xs border-t"
        style={{ borderColor: "#1a3a5c", color: "#3d6b8e" }}
      >
        <span>© 2026 民用飞机智能驾驶舱交互设计工具平台 · 保密等级：内部使用</span>
        <span>数据更新时间：{new Date().toLocaleTimeString("zh-CN")}</span>
      </footer>
    </div>
  );
}
