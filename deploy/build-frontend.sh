#!/bin/bash
# =============================================================================
# build-frontend.sh —— 在【可联网的构建机】上从前端源码重新构建 dist/
#
# 背景：部署机 <DEPLOY_HOST> 是 aarch64 且无外网，npm 无法拉取
#   @rollup/rollup-linux-arm64-gnu / @esbuild/linux-arm64，本地无法 npm run build。
#   因此必须在一台能访问 npm 公网仓库的机器上构建，再把 dist/ 拷回部署机。
#
# 用法：
#   1. 把整个 frontend/ 目录（含 package.json / package-lock.json / src / index.html /
#      vite.config.ts / tsconfig*.json）拷到有网机器，保持目录结构不变
#   2. 在 frontend/ 目录下执行：  chmod +x ../build-frontend.sh && ../build-frontend.sh
#      （或在任意位置：  bash ./build-frontend.sh /path/to/frontend）
#   3. 脚本输出 frontend/dist/（新的构建产物），把它整个拷回部署机
#      /workspace/claude_code_cockpit_0929v7_intra/frontend/dist/ 即可（覆盖旧的）
#   4. 在部署机执行 deploy-frontend.sh 重启前端服务
#
# 注意：
#   - 构建机架构不限（x64 / arm64 均可），npm 会自动匹配对应原生二进制。
#   - 若构建机无法访问 npm 公网，请把 npm registry 指到内网镜像后重试。
# =============================================================================
set -euo pipefail

# 定位前端源码目录：优先 $1，其次脚本所在目录的上一级 frontend/，最后当前目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -n "${1:-}" ]; then
  FRONTEND_DIR="$1"
elif [ -d "$SCRIPT_DIR/package.json" ] && grep -q '"cockpit-frontend"' "$SCRIPT_DIR/package.json"; then
  FRONTEND_DIR="$SCRIPT_DIR"
elif [ -d "$(dirname "$SCRIPT_DIR")/frontend/package.json" ]; then
  FRONTEND_DIR="$(dirname "$SCRIPT_DIR")/frontend"
else
  echo "[错误] 找不到 frontend 目录。请把脚本和 frontend/ 放一起，或用参数指定：$0 /path/to/frontend"
  exit 1
fi
cd "$FRONTEND_DIR"

echo "=============================================="
echo "  前端构建脚本"
echo "=============================================="
echo " 前端目录: $FRONTEND_DIR"
echo " Node:  $(node --version)"
echo " npm:   $(npm --version)"
echo " 平台:  $(uname -s -m)"
echo ""

# 1) 全新安装依赖（保证原生二进制与本机架构匹配）
echo ">> 清理旧依赖并重新安装（npm ci 依赖 package-lock.json）..."
rm -rf node_modules
if [ -f package-lock.json ]; then
  npm ci --no-audit --no-fund
else
  npm install --no-audit --no-fund
fi

# 2) 修复可执行权限（部分平台 npm 安装后 .bin 无 x 权限）
chmod +x node_modules/.bin/* 2>/dev/null || true
find node_modules -path "*/esbuild/bin/esbuild" -type f -exec chmod +x {} + 2>/dev/null || true
find node_modules -name "*.node" -type f -exec chmod +x {} + 2>/dev/null || true

# 3) 构建
echo ""
echo ">> 开始构建 (vue-tsc + vite build) ..."
npm run build

echo ""
echo ">> 构建完成！产物位于： $FRONTEND_DIR/dist/"
echo "   请把整个 dist/ 目录拷回部署机并覆盖 frontend/dist/，然后执行 deploy-frontend.sh 重启。"
echo "   校验：新产物里的 JS 文件名应包含 批量/一致性 相关字符串（可用 grep 检查 assets/*.js）。"
