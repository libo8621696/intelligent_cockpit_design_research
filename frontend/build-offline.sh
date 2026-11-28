#!/usr/bin/env bash
# =============================================================================
# 离线前端构建：自检 + 构建（目标机 x86_64 / Ubuntu 22.04 / Node >= 18）
#
# 用法（任意目录均可）：
#   bash /path/to/project/frontend/build-offline.sh
# 或：
#   cd /path/to/project/frontend && ./build-offline.sh
#
# 设计目的：一次运行给出明确结论，避免反复试错。
#   - 退出码 0：dist 构建成功；
#   - 退出码 1：环境/依赖不满足，无法本地构建 → 按提示改走“外网机构建 dist”或拷贝 node_modules。
#
# 注意：纯内网环境不要执行 npm ci / npm install（会清空 node_modules 并联网失败）。
# =============================================================================
set -u

cd "$(dirname "$0")" || { echo "❌ 无法进入 frontend 目录"; exit 1; }

info() { echo "[检查] $*"; }
die() {
  echo ""
  echo "❌ $*"
  echo ""
  echo "👉 结论：本机无法直接本地构建 dist。"
  echo "   最快解决办法（二选一）："
  echo "   A) 外网 x86_64 机器构建 dist 后拷回：见 README-update.md §8.8.6 方案 B；"
  echo "   B) 从一台能正常构建的 x86_64 机器，把整个 frontend/node_modules 拷到本机同路径，再重跑本脚本。"
  exit 1
}

echo "=================================================================="
echo " 驾驶舱平台 · 离线前端构建"
echo "=================================================================="
info "工作目录：$(pwd)"
[ -f package.json ] || die "当前目录没有 package.json，请确认本脚本位于 frontend/ 下。"
info "package.json：OK"

# ---------- 1. Node 环境 ----------
command -v node >/dev/null 2>&1 || die "未找到 node。请安装 Node 18+（可利用外网下载 node-v20.x-linux-x64.tar.xz 离线解压）。"
NODE_VER="$(node -v)"
NODE_ARCH="$(node -p 'process.arch')"
info "Node：${NODE_VER}，架构：${NODE_ARCH}"
[ "$NODE_ARCH" = "x64" ] || die "Node 架构为 ${NODE_ARCH}，不是 x64（请换用 linux-x64 的 Node）。"
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 18 ] 2>/dev/null || die "Node 版本 ${NODE_VER} 过低，Vite 5 需要 Node >= 18。"
command -v npm >/dev/null 2>&1 || die "未找到 npm（Node 安装不完整）。"

# ---------- 2. node_modules 与 x64 原生包 ----------
[ -d node_modules ] || die "缺少 frontend/node_modules（离线无法 npm install）。"
info "node_modules：OK"
[ -d node_modules/@rollup/rollup-linux-x64-gnu ] || die "缺少 @rollup/rollup-linux-x64-gnu（x86_64 原生包）。"
info "@rollup/rollup-linux-x64-gnu：OK"
[ -d node_modules/@esbuild/linux-x64 ] || die "缺少 @esbuild/linux-x64（x86_64 原生包）。"
info "@esbuild/linux-x64：OK"
[ -x node_modules/.bin/vite ] || die "缺少 node_modules/.bin/vite。"
info "vite：OK"
[ -x node_modules/.bin/vue-tsc ] || die "缺少 node_modules/.bin/vue-tsc（node_modules 不完整）。"
info "vue-tsc：OK"

# ---------- 3. 真正加载 rollup（必须在 frontend 目录内执行） ----------
info "验证 rollup 原生绑定（require 只在当前目录的 node_modules 中查找）..."
node -e "const r=require('rollup'); console.log('[检查] rollup 加载成功：' + (r.VERSION || 'ok'))" \
  || die "rollup 加载失败（若上面是 Cannot find module 'rollup' 或原生绑定错误，请按提示拷贝 node_modules）。"

# ---------- 4. 构建 ----------
echo ""
echo "=================================================================="
echo " 开始构建（npm run build = vue-tsc && vite build）"
echo "=================================================================="
rm -rf dist
if ! npm run build; then
  die "构建命令失败（见上方 vue-tsc / vite 报错）。"
fi

[ -f dist/index.html ] || die "构建结束但未生成 dist/index.html。"
echo ""
echo "✅ 构建成功："
ls -l dist/index.html
ls -l dist/assets | head -20
echo ""
echo "下一步："
echo "  cd .. && bash stop-all.sh 2>/dev/null; bash start-all.sh"
echo "  浏览器 Ctrl+F5 强刷后验证（README-update.md §8.8.6 步骤 5）。"
exit 0
