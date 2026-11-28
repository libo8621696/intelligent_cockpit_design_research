# =============================================================================
# 前端构建产物更新操作手册（离线 ARM 部署机专用）
# =============================================================================
#
# 部署机 <DEPLOY_HOST> 是 aarch64 且无外网，无法 `npm run build`
# （缺 @rollup/rollup-linux-arm64-gnu / @esbuild/linux-arm64 原生二进制）。
# 因此按 README 约定：在【可联网机器】构建，把 dist/ 拷回部署机覆盖，再重启前端。
#
# 源码侧功能现状（frontend/src 已齐全，无需修改源码）：
#   - 「批量语音视觉通道分配」按钮（工具条中部，调后端 /api/scoring/generate/batch 并发）
#   - 「其他工具分析结果上传」「一致性分析」「全部清空」按钮（工具条右侧）
#   - 已移除「导入 Excel（选文件夹）」，改为「直接选择文件」
#
# 你当前 http://<DEPLOY_HOST>:5173 看到的是旧 dist（2026-09-28 构建），
# 因此界面上仍显示「选文件夹」且无上述新按钮。本文档用于恢复一致。

# -----------------------------------------------------------------------------
# 第 1 步：在可联网的构建机上构建
# -----------------------------------------------------------------------------
# 把以下内容拷到有网机器（保持相对路径结构）：
#   frontend/package.json
#   frontend/package-lock.json
#   frontend/index.html
#   frontend/vite.config.ts
#   frontend/tsconfig.json
#   frontend/tsconfig.node.json
#   frontend/src/**           （整棵 src 目录）
#   deploy/build-frontend.sh
#
# 然后在有网机器上执行：
#   cd frontend && bash ../deploy/build-frontend.sh
#
# 脚本会自动 rm -rf node_modules && npm ci && npm run build，
# 输出新的 frontend/dist/。（可选校验：grep 批量分配 click 新 dist/assets/*.js）

# -----------------------------------------------------------------------------
# 第 2 步：把新 dist/ 拷回部署机
# -----------------------------------------------------------------------------
# 部署机上执行（把 <构建机> 换成实际可用的拷贝方式，如 scp/usb/内网共享）：
#   rsync -av <构建机>:<frontend路径>/dist/  /workspace/claude_code_cockpit_0929v7_intra/frontend/dist/
#
# 或先整体替换目录：
#   rm -rf  /workspace/claude_code_cockpit_0929v7_intra/frontend/dist
#   cp -r  <新dist>/  /workspace/claude_code_cockpit_0929v7_intra/frontend/dist/

# -----------------------------------------------------------------------------
# 第 3 步：在部署机重启前端（serves 新 dist）
# -----------------------------------------------------------------------------
#   bash /workspace/claude_code_cockpit_0929v7_intra/deploy/deploy-frontend.sh
#
# 该脚本会：备份旧 dist → 停旧 serve-dist → 启新 serve-dist → 就绪自检 →
#           校验新 bundle 含「批量语音视觉通道分配 / 一致性分析 / 全部清空」
#           且已无「选文件夹」。

# -----------------------------------------------------------------------------
# 回滚
# -----------------------------------------------------------------------------
# dist.bak-<时间戳> 是上一步生成的备份目录：
#   rm -rf /workspace/claude_code_cockpit_0929v7_intra/frontend/dist
#   cp -r  /workspace/claude_code_cockpit_0929v7_intra/frontend/dist.bak-<时间戳> \
#          /workspace/claude_code_cockpit_0929v7_intra/frontend/dist
#   bash /workspace/claude_code_cockpit_0929v7_intra/deploy/deploy-frontend.sh

# -----------------------------------------------------------------------------
# 附：本次诊断证据（供复核）
# -----------------------------------------------------------------------------
# - frontend/src/components/SceneScoringPanel.vue 已含全部新按钮与调用逻辑。
# - 线上 5173 由 node serve-dist.mjs 伺服 frontend/dist/（启动时读内存，不随源码更新）。
# - frontend/dist 与 claude_code_cockpit_0920v6/frontend/dist 的 assets 文件 md5 全同，
#   均为 2026-09-28 旧包。旧包中 grep 不到 generate/batch / consistencyStore / 全部清空。
# - npm cache 为空、无内网 npm 镜像（<MAVEN_MIRROR> 不提供 npm 路由）、无 egress，
#   故无法在本机补齐 arm64 原生二进制完成构建。
