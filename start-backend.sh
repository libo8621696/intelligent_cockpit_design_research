#!/bin/bash
# 民用飞机智能驾驶舱交互设计工具平台 - 后端启动脚本 (Linux/Ubuntu)
set -e

cd "$(dirname "$0")/backend"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR"
PID_FILE="$BACKEND_DIR/.backend.pid"
JAR_FILE="target/cockpit-backend-1.0.0.jar"

echo "=========================================="
echo "  启动后端服务 (端口 8081)"
echo "=========================================="

# 检查 Java
if ! command -v java &> /dev/null; then
    echo "[错误] 未找到 Java，请安装 JDK 11 或更高版本。"
    exit 1
fi
echo " Java: $(java -version 2>&1 | head -1)"

# 检查是否有已运行的后端
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "[警告] 后端服务已在运行中 (PID: $(cat "$PID_FILE"))"
    exit 0
fi

# 编译后端（内网离线环境优先复用已构建好的 fat-jar，不依赖 Maven 联网下载）
echo ""
if [ -f "$JAR_FILE" ]; then
    echo "检测到已构建的 JAR ($JAR_FILE)，跳过 Maven 构建，直接启动。"
    echo "提示：如需重新构建，请先删除该 JAR 文件或运行: ./mvnw clean package -DskipTests"

    # 自动检测并修复损坏的 Spring Boot fat-jar（若嵌套库被压缩将无法启动）。
    if [ -x "./repair-fatjar.sh" ]; then
        ./repair-fatjar.sh "$JAR_FILE"
    fi
else
    echo "未找到 $JAR_FILE，尝试使用 Maven 构建（首次可能需下载依赖；内网离线请先配置内网 Maven 镜像）..."
    chmod +x mvnw
    if ! ./mvnw clean package -DskipTests -q; then
        echo "[错误] Maven 构建失败。"
        echo "  · 若为网络问题：请为 mvnw 配置内网镜像（见 0920v6版软件内网部署架构设计.md 第5章）；"
        echo "  · 或从构建机拷贝已构建的 target/cockpit-backend-1.0.0.jar 到本目录后重试。"
        exit 1
    fi
    echo "后端编译成功。"
fi

# 备份已有数据库文件
if [ -f "cockpit.db" ]; then
    cp cockpit.db cockpit.db.bak
    echo "已备份现有数据库 cockpit.db -> cockpit.db.bak"
fi

# 启动后端服务：大模型凭据必须来自环境变量，不在脚本中保存密钥。
echo ""
echo "正在启动后端服务..."
nohup env \
  LLM_BASE_URL="${LLM_BASE_URL:-http://127.0.0.1:8000/v1}" \
  LLM_API_KEY="${LLM_API_KEY:?请先通过环境变量设置 LLM_API_KEY}" \
  LLM_MODEL="${LLM_MODEL:-DeepSeek-V4-Flash-0731}" \
  java -jar "$JAR_FILE" --server.port=8081 > backend.log 2>&1 &
B_PID=$!
echo $B_PID > "$PID_FILE"
echo "后端进程 PID: $B_PID"

# 等待后端就绪
echo ""
echo "等待后端就绪..."
RETRY=0
MAX_RETRY=30
while [ $RETRY -lt $MAX_RETRY ]; do
    sleep 2
    # 严格校验真实后端 JSON（避免被 code-server 等其它 8080 服务的 401 误判")
    if curl -s http://localhost:8081/api/dashboard 2>/dev/null | grep -q '"code"\|"data"\|"total"'; then
        echo "后端服务已就绪 (耗时 $((RETRY * 2)) 秒)"
        break
    fi
    RETRY=$((RETRY + 1))
    if [ $((RETRY % 5)) -eq 0 ]; then
        echo "等待中... ($RETRY/$MAX_RETRY)"
    fi
done

if [ $RETRY -ge $MAX_RETRY ]; then
    echo "[警告] 后端在 $((MAX_RETRY * 2)) 秒内未就绪，请检查 backend/backend.log"
fi

echo ""
echo "后端地址: http://<DEPLOY_HOST>:8081/"
echo "日志文件: backend/backend.log"
