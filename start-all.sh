#!/bin/bash
# Civil Aircraft Intelligent Cockpit Interaction Design Platform
# Linux/Ubuntu one-click start script
#
# Run from project root:
#   chmod +x start-all.sh && ./start-all.sh

set -e

cd "$(dirname "$0")"
PROJECT_DIR=$(pwd)

echo ""
echo "=========================================="
echo "  Civil Aircraft Intelligent Cockpit"
echo "  Interaction Design Platform"
echo "  Linux Start Script"
echo "=========================================="
echo ""

# Get host IP (default to internal deployment IP <DEPLOY_HOST>)
DEPLOY_IP="<DEPLOY_HOST>"
HOST_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$HOST_IP" ]; then
    HOST_IP="$DEPLOY_IP"
fi

# =============================================
# [1/2] Build and start backend (port 8081)
# =============================================
echo "=========================================="
echo "  [1/2] Build and start backend (port 8081)"
echo "=========================================="
echo ""

cd "$PROJECT_DIR/backend"

# Check Java
if ! command -v java &> /dev/null; then
    echo "[ERROR] Java not found. Please install JDK 11 or higher."
    exit 1
fi
echo " Java: $(java -version 2>&1 | head -1)"

# Build (skip Maven if a fat-jar already exists — offline-friendly)
echo ""
if [ -f "target/cockpit-backend-1.0.0.jar" ]; then
    echo "Found existing JAR (target/cockpit-backend-1.0.0.jar). Skipping Maven build."
else
    echo "Building backend project... (first build may download deps; for intranet offline use, configure an internal Maven mirror — see 0920v6版软件内网部署架构设计.md ch.5)"
    chmod +x mvnw
    if ! ./mvnw clean package -DskipTests -q; then
        echo "[ERROR] Maven build failed. Copy a prebuilt target/cockpit-backend-1.0.0.jar here and retry."
        exit 1
    fi
    echo "Backend build successful."
fi

# Backup existing database
if [ -f "cockpit.db" ]; then
    cp cockpit.db cockpit.db.bak
    echo "Backed up existing database: cockpit.db -> cockpit.db.bak"
fi

# Start backend
echo ""
echo "Starting backend service..."
# 大模型网关 OpenAI 兼容端点：凭据必须来自环境变量，不在脚本中保存密钥。
# 用法：export LLM_API_KEY=... && export LLM_BASE_URL=... && ./start-all.sh
# 注意：部署机 8080 可能被占用，后端固定监听 8081（与 application.yml 一致）。
nohup env \
  LLM_BASE_URL="${LLM_BASE_URL:-http://127.0.0.1:8000/v1}" \
  LLM_API_KEY="${LLM_API_KEY:?请先通过环境变量设置 LLM_API_KEY}" \
  LLM_MODEL="${LLM_MODEL:-DeepSeek-V4-Flash-0731}" \
  java -jar target/cockpit-backend-1.0.0.jar --server.port=8081 > backend.log 2>&1 &
BACKEND_PID=$!
echo $BACKEND_PID > .backend.pid
echo "Backend PID: $BACKEND_PID"

# Wait for backend to be ready
echo "Waiting for backend to be ready..."
RETRY=0
MAX_RETRY=30
while [ $RETRY -lt $MAX_RETRY ]; do
    sleep 2
    # 严格校验：必须是真实后端的 JSON 响应（code 字段），而非其他服务(如 code-server)的 401。
    if curl -s http://localhost:8081/api/dashboard 2>/dev/null | grep -q '"code"\|"data"\|"total"'; then
        echo "Backend ready (took $((RETRY * 2)) seconds)"
        break
    fi
    RETRY=$((RETRY + 1))
    if [ $((RETRY % 5)) -eq 0 ]; then
        echo "Waiting... ($RETRY/$MAX_RETRY)"
    fi
done

if [ $RETRY -ge $MAX_RETRY ]; then
    echo "[WARNING] Backend not ready after $((MAX_RETRY * 2)) seconds, check backend/backend.log"
fi

# Demo data is auto-seeded by the backend DataInitializer on first startup.
# No manual sqlite3 step needed — the Java app checks if data exists.

cd "$PROJECT_DIR"

# =============================================
# [2/2] Start frontend (port 5173)
# =============================================
echo ""
echo "=========================================="
echo "  [2/2] Install dependencies and start frontend (port 5173)"
echo "=========================================="
echo ""

cd "$PROJECT_DIR/frontend"

if ! command -v node &> /dev/null; then
    echo "[ERROR] Node.js not found. Please install Node.js 18 or higher."
    exit 1
fi
echo " Node.js: $(node --version)"
echo " npm:     $(npm --version)"

echo ""
echo "Installing frontend dependencies..."
# Bounded install: on an offline intranet npm will hang for minutes. Time out
# after 60s and fall back to serving an existing prebuilt dist/.
if timeout 60 npm install --silent; then
    echo "Dependencies installed."
else
    echo "[WARNING] npm install failed or timed out (offline intranet without npm registry)."
    echo "          Will serve an existing build; rebuild a fresh dist/ on an online machine if needed."
fi

# Fix Linux permissions for node_modules/.bin (required for Vite/TypeScript tools)
echo "Fixing executable permissions for build tools..."
chmod +x node_modules/.bin/* 2>/dev/null || true
chmod -R +x node_modules/.bin/ 2>/dev/null || true

# Fix esbuild native binary permissions (not covered by .bin/ wrappers)
# esbuild ships platform-specific binaries that must be executable
find node_modules -path "*/esbuild/bin/esbuild" -type f -exec chmod +x {} + 2>/dev/null || true
find node_modules -path "*/@esbuild/*/bin/esbuild" -type f -exec chmod +x {} + 2>/dev/null || true

# Fix any other native binaries (sharp, node-sass, etc.)
find node_modules -name "*.node" -type f -exec chmod +x {} + 2>/dev/null || true

# Also fix permissions in .vite cache if it exists
if [ -d "node_modules/.vite" ]; then
    find node_modules/.vite -type f -name "esbuild" -exec chmod +x {} + 2>/dev/null || true
fi

echo "Permissions fixed."

echo ""
echo "Starting frontend dev server..."
# Dev mode requires the aarch64-native rollup/esbuild packages. If this host is
# an offline intranet with a dist/ already built, serve the prebuilt build
# instead (see frontend/serve-dist.mjs) so the UI is still reachable on 5173.
if [ -f "dist/index.html" ]; then
    echo "Found existing dist/ — starting offline static server (Vite dev unavailable without npm registry)"
    nohup node serve-dist.mjs > frontend.log 2>&1 &
    FRONTEND_PID=$!
    echo $FRONTEND_PID > .frontend.pid
    echo "Frontend PID (serve-dist): $FRONTEND_PID"
    IS_SERVE_DIST=1
else
    nohup npm run dev > frontend.log 2>&1 &
    FRONTEND_PID=$!
    echo $FRONTEND_PID > .frontend.pid
    echo "Frontend PID: $FRONTEND_PID"
    IS_SERVE_DIST=0
fi

# Wait for frontend to be ready
echo "Waiting for frontend to be ready..."
RETRY=0
MAX_RETRY=20
while [ $RETRY -lt $MAX_RETRY ]; do
    sleep 2
    if curl -s http://localhost:5173 > /dev/null 2>&1; then
        echo "Frontend ready (took $((RETRY * 2)) seconds)"
        break
    fi
    RETRY=$((RETRY + 1))
    if [ $((RETRY % 5)) -eq 0 ]; then
        echo "Waiting... ($RETRY/$MAX_RETRY)"
    fi
done

if [ $RETRY -ge $MAX_RETRY ]; then
    if [ "$IS_SERVE_DIST" = "1" ]; then
        echo "[WARNING] Frontend (serve-dist) not ready after $((MAX_RETRY * 2)) seconds, check frontend/frontend.log"
    else
        echo "[WARNING] Frontend not ready after $((MAX_RETRY * 2)) seconds, check frontend/frontend.log"
    fi
fi

echo ""
echo "=========================================="
echo "  Startup Complete!"
echo ""
echo "  Frontend:"
echo "    Local:   http://localhost:5173"
echo "    Remote:  http://<DEPLOY_HOST>:5173"
echo ""
echo "  Backend:   http://<DEPLOY_HOST>:8081/"
echo ""
echo "  Stop:      bash stop-all.sh"
echo "=========================================="

# =============================================
# Remote access check
# =============================================
echo ""
echo "=========================================="
echo "  Remote Access Check"
echo "=========================================="

# Check if frontend is listening on 0.0.0.0
LISTEN_ADDR=$(ss -tlnp 2>/dev/null | grep 5173 | grep -oP '\d+\.\d+\.\d+\.\d+:5173' || echo "")
if echo "$LISTEN_ADDR" | grep -q "0.0.0.0:5173"; then
    echo " [OK] Frontend listening on 0.0.0.0:5173 (all interfaces)"
else
    echo " [WARNING] Frontend may only be listening on localhost!"
    echo "   Check frontend/vite.config.ts for host: '0.0.0.0'"
fi

# Check firewall status
if command -v ufw &> /dev/null && sudo -n true 2>/dev/null; then
    UFW_STATUS=$(timeout 5 sudo ufw status 2>/dev/null || echo "inactive")
    if echo "$UFW_STATUS" | grep -q "active"; then
        if echo "$UFW_STATUS" | grep -q "5173"; then
            echo " [OK] Firewall allows 5173/tcp"
        else
            echo " [WARNING] Firewall does not allow 5173/tcp!"
            echo "   Run: sudo ufw allow 5173/tcp"
        fi
    else
        echo " [OK] Firewall not active"
    fi
elif command -v ufw &> /dev/null; then
    echo " [INFO] ufw detected but no sudo access. Check: sudo ufw status | grep 5173"
fi

# Test remote access from local
REMOTE_TEST=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 3 "http://<DEPLOY_HOST>:5173" 2>/dev/null || echo "000")
if [ "$REMOTE_TEST" = "200" ]; then
    echo " [OK] Remote access test passed (http://<DEPLOY_HOST>:5173)"
else
    echo " [WARNING] Remote access test failed (HTTP $REMOTE_TEST)"
    echo "   Check: (1) firewall (2) vite.config.ts host config (3) port conflicts"
fi
echo "=========================================="

cd "$PROJECT_DIR"
