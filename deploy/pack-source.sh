#!/bin/bash
# =============================================================================
# pack-source.sh —— 把构建一个可运行 dist 所需的【源码最小集】打包成 tar.gz，
#                   好让你拷到可联网机器构建（无需拷整个 node_modules）。
#
# 用法：在工程根目录执行  bash deploy/pack-source.sh
#   产物：deploy/cockpit-frontend-src-<时间戳>.tar.gz
#   （里面含 frontend/ 下 build 必需文件 + build-frontend.sh）
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

TIMESTAMP=$(date +%Y%m%d-%H%M%S)
OUT="$PROJECT_DIR/deploy/cockpit-frontend-src-$TIMESTAMP.tar.gz"
mkdir -p "$PROJECT_DIR/deploy"

# 打包 frontend 源码最小集合（排除 node_modules / dist / 日志 / .pid）
tar -czf "$OUT" \
  --exclude="frontend/node_modules" \
  --exclude="frontend/dist" \
  --exclude="frontend/dist.bak-*" \
  --exclude="frontend/*.log" \
  --exclude="frontend/.frontend.pid" \
  --exclude="frontend/.vite" \
  frontend/package.json \
  frontend/package-lock.json \
  frontend/index.html \
  frontend/vite.config.ts \
  frontend/tsconfig.json \
  frontend/tsconfig.node.json \
  frontend/src \
  deploy/build-frontend.sh \
  deploy/README-构建部署说明.md

echo ""
echo ">> 已生成源码包: $OUT"
echo "   拷到可联网机器后执行："
echo "     tar -xzf $(basename "$OUT")"
echo "     cd frontend && bash ../deploy/build-frontend.sh"
echo "   然后把新生成的 frontend/dist/ 拷回部署机覆盖，再在部署机执行："
echo "     bash deploy/deploy-frontend.sh"
