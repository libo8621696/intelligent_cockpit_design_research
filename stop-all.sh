#!/bin/bash
# 停止前后端服务
set -e

cd "$(dirname "$0")"

echo "=========================================="
echo "  停止所有服务"
echo "=========================================="

# 停止前端 - 检查多个可能的 PID 文件位置
FPID=""
if [ -f ".frontend.pid" ]; then
    FPID=$(cat .frontend.pid)
elif [ -f "frontend/.frontend.pid" ]; then
    FPID=$(cat frontend/.frontend.pid)
fi

if [ -n "$FPID" ] && kill -0 "$FPID" 2>/dev/null; then
    kill "$FPID" 2>/dev/null
    echo "前端服务已停止 (PID: $FPID)"
else
    echo "前端服务未运行或无法找到 PID"
fi
rm -f .frontend.pid frontend/.frontend.pid

# 停止后端 - 检查多个可能的 PID 文件位置
BPID=""
if [ -f ".backend.pid" ]; then
    BPID=$(cat .backend.pid)
elif [ -f "backend/.backend.pid" ]; then
    BPID=$(cat backend/.backend.pid)
fi

if [ -n "$BPID" ] && kill -0 "$BPID" 2>/dev/null; then
    kill "$BPID" 2>/dev/null
    echo "后端服务已停止 (PID: $BPID)"
else
    echo "后端服务未运行或无法找到 PID"
fi
rm -f .backend.pid backend/.backend.pid

# 额外清理：如果进程还在运行，强制停止
echo ""
echo "检查是否有残留进程..."
# 停止前端进程 (npm run dev / vite / serve-dist)
pkill -f "vite" 2>/dev/null || true
pkill -f "npm run dev" 2>/dev/null || true
pkill -f "serve-dist.mjs" 2>/dev/null || true

# 停止后端进程 (java -jar cockpit-backend)
pkill -f "cockpit-backend" 2>/dev/null || true

echo ""
echo "所有服务已停止。"
