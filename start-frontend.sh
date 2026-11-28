#!/bin/bash
# 民用飞机智能驾驶舱交互设计工具平台 - 前端启动脚本 (Linux/Ubuntu)
set -e

cd "$(dirname "$0")/frontend"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
FRONTEND_DIR="$SCRIPT_DIR"
PID_FILE="$FRONTEND_DIR/.frontend.pid"

echo "=========================================="
echo "  启动前端服务 (端口 5173)"
echo "=========================================="

# 检查 Node.js 和 npm
if ! command -v node &> /dev/null; then
    echo "[错误] 未找到 Node.js，请安装 Node.js 18 或更高版本。"
    exit 1
fi
echo " Node.js: $(node --version)"
echo " npm:     $(npm --version)"

# 检查是否有已运行的前端
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "[警告] 前端服务已在运行中 (PID: $(cat "$PID_FILE"))"
    exit 0
fi

# 安装依赖
echo ""
echo "正在安装前端依赖..."
npm install --silent
echo "依赖安装完成。"

# 修复 Linux 下 node_modules/.bin 目录的可执行权限（Vite/TypeScript 等工具需要）
echo "修复构建工具的可执行权限..."
chmod +x node_modules/.bin/* 2>/dev/null || true
chmod -R +x node_modules/.bin/ 2>/dev/null || true

# 修复 esbuild 原生二进制文件权限（不在 .bin/ 目录下）
find node_modules -path "*/esbuild/bin/esbuild" -type f -exec chmod +x {} + 2>/dev/null || true
find node_modules -path "*/@esbuild/*/bin/esbuild" -type f -exec chmod +x {} + 2>/dev/null || true

# 修复其他原生二进制模块 (.node 文件)
find node_modules -name "*.node" -type f -exec chmod +x {} + 2>/dev/null || true

# 修复 .vite 缓存中的 esbuild
if [ -d "node_modules/.vite" ]; then
    find node_modules/.vite -type f -name "esbuild" -exec chmod +x {} + 2>/dev/null || true
fi
echo "权限修复完成。"

# 启动前端开发服务器
echo ""
echo "正在启动前端开发服务器..."
nohup npm run dev > frontend.log 2>&1 &
F_PID=$!
echo $F_PID > "$PID_FILE"
echo "前端进程 PID: $F_PID"

# 等待前端就绪
echo ""
echo "等待前端就绪..."
RETRY=0
MAX_RETRY=20
while [ $RETRY -lt $MAX_RETRY ]; do
    sleep 2
    if curl -s http://localhost:5173 > /dev/null 2>&1; then
        echo "前端服务已就绪 (耗时 $((RETRY * 2)) 秒)"
        break
    fi
    RETRY=$((RETRY + 1))
    if [ $((RETRY % 5)) -eq 0 ]; then
        echo "等待中... ($RETRY/$MAX_RETRY)"
    fi
done

if [ $RETRY -ge $MAX_RETRY ]; then
    echo "[警告] 前端在 $((MAX_RETRY * 2)) 秒内未就绪，请检查 frontend/frontend.log"
fi

# 获取本机 IP（默认内网部署 IP <DEPLOY_HOST>）
DEPLOY_IP="<DEPLOY_HOST>"
HOST_IPS=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$HOST_IPS" ]; then
    HOST_IPS="$DEPLOY_IP"
fi

echo ""
echo "前端访问地址:"
echo "  本地访问:    http://localhost:5173"
echo "  远程访问:    http://$HOST_IPS:5173"
echo "日志文件: frontend/frontend.log"
echo ""

# 远程访问检查
LISTEN_ADDR=$(ss -tlnp 2>/dev/null | grep 5173 | grep -oP '\d+\.\d+\.\d+\.\d+:5173' || echo "")
if echo "$LISTEN_ADDR" | grep -q "0.0.0.0:5173"; then
    echo " [网络] 前端已监听 0.0.0.0:5173（所有设备均可访问）"
else
    echo " [警告] 前端未监听 0.0.0.0！其他设备无法访问。"
    echo "   请检查 frontend/vite.config.ts 中 server.host 是否为 '0.0.0.0'"
fi

if command -v ufw &> /dev/null && sudo -n true 2>/dev/null; then
    UFW_STATUS=$(timeout 5 sudo ufw status 2>/dev/null || echo "inactive")
    if echo "$UFW_STATUS" | grep -q "active" && ! echo "$UFW_STATUS" | grep -q "5173"; then
        echo " [警告] 防火墙已启用但未放行 5173/tcp 端口！"
        echo "   请执行: sudo ufw allow 5173/tcp"
    fi
fi

echo ""
echo "提示: 同一局域网的其他设备可通过 http://$HOST_IPS:5173 访问"
echo "      如果无法访问，请检查 Ubuntu 防火墙: sudo ufw allow 5173/tcp"
