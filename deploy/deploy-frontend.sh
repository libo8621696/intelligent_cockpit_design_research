#!/bin/bash
# =============================================================================
# deploy-frontend.sh —— 在【部署机 <DEPLOY_HOST>】上更新前端 dist 并重启前端服务
#
# 前提：已用 build-frontend.sh 在一台可联网机器上构建出新 dist/，
#       并已把新 dist/ 的内容放到部署机的 frontend/dist/。
#
# 该脚本会：
#   1. 备份当前 frontend/dist/ 到 frontend/dist.bak-<时间戳>
#   2. 重启 5173 前端服务（serve-dist.mjs 直接伺服 frontend/dist/）
#   3. 校验新页面引用的 JS 是否已包含新版功能字符串（批量分配 / 一致性分析 / 全部清空）
#   4. 打印访问地址
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND_DIR="$PROJECT_DIR/frontend"
DIST_DIR="$FRONTEND_DIR/dist"
PID_FILE="$FRONTEND_DIR/.frontend.pid"
LOG_FILE="$FRONTEND_DIR/frontend.log"

echo "=============================================="
echo "  前端部署脚本"
echo "=============================================="
echo " 工程目录: $PROJECT_DIR"
echo " 前端目录: $FRONTEND_DIR"

if [ ! -d "$DIST_DIR" ]; then
  echo "[错误] 找不到 $DIST_DIR，请先把构建好的 dist/ 放到位。"
  exit 1
fi

# 1) 备份现有 dist
TIMESTAMP=$(date +%Y%m%d-%H%M%S)
BAK_DIR="$FRONTEND_DIR/dist.bak-$TIMESTAMP"
cp -r "$DIST_DIR" "$BAK_DIR"
echo ""
echo ">> 已备份旧产物: $BAK_DIR"

# 2) 停止旧前端（serve-dist）
if [ -f "$PID_FILE" ]; then
  OLD_PID=$(cat "$PID_FILE")
  if kill -0 "$OLD_PID" 2>/dev/null; then
    kill "$OLD_PID" 2>/dev/null || true
    # 等待退出
    for _ in $(seq 1 10); do
      kill -0 "$OLD_PID" 2>/dev/null || break
      sleep 0.5
    done
    echo ">> 已停止旧前端服务 (PID: $OLD_PID)"
  fi
fi
rm -f "$PID_FILE"

# 3) 启动新前端（serve-dist.mjs 从 $DIST_DIR 伺服 + 代理 /api 到 8081）
cd "$FRONTEND_DIR"
nohup node serve-dist.mjs > "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"
echo ">> 前端服务已启动 (PID: $(cat "$PID_FILE"))"

# 4) 等待就绪
echo ">> 等待前端就绪..."
for i in $(seq 1 15); do
  if curl -s http://localhost:5173 >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! curl -s http://localhost:5173 >/dev/null 2>&1; then
  echo "[警告] 前端未在 15 秒内就绪，请检查 $LOG_FILE"
fi

# 5) 校验新产物是否含新版功能
echo ""
echo ">> 校验新页面引用..."
MAIN_JS=$(curl -s http://localhost:5173/ 2>/dev/null | grep -oE 'assets/index-[A-Za-z0-9_-]+\.js' | head -1 | sed 's#^/##')
if [ -n "$MAIN_JS" ] && [ -f "$DIST_DIR/$MAIN_JS" ]; then
  echo "   页面引用: $MAIN_JS"
  for kw in "批量语音视觉通道分配" "其他工具分析结果上传" "一致性分析" "全部清空" "直接选择文件"; do
    if grep -q "$kw" "$DIST_DIR/$MAIN_JS"; then
      echo "   [OK] 包含: $kw"
    else
      echo "   [缺失] 未找到: $kw（若确认文案编号不同可忽略，但至少应看到 批量/一致性 相关按钮）"
    fi
  done
  # 反向校验：确认不再是旧版「导入 Excel（选文件夹）」
  if grep -q "选文件夹" "$DIST_DIR/$MAIN_JS"; then
    echo "   [警示] 产物仍含「选文件夹」，可能不是最新源码构建！"
  else
    echo "   [OK] 已无「选文件夹」按钮"
  fi
else
  echo "   [跳过] 未定位到主 JS 文件（$MAIN_JS）"
fi

echo ""
echo "=============================================="
echo "  部署完成（前端服务运行中）"
echo "  本地访问:   http://localhost:5173"
echo "  远程访问:   http://<DEPLOY_HOST>:5173"
echo "  日志:       $LOG_FILE"
echo "  备份:       $BAK_DIR"
echo ""
echo "  若需回滚： cp -r $BAK_DIR $DIST_DIR && 重新运行本脚本"
echo "=============================================="
