#!/usr/bin/env bash
# =============================================================================
# verify-dist.sh —— 校验 frontend/dist 是否为「含模块7 驾驶舱噪声库」的最新构建
#
# 背景：start-all.sh / start-frontend.sh 在发现 dist/index.html 存在时会优先用
#       serve-dist.mjs 直接伺服该目录，不再执行 Vite 构建。如果 dist 是旧版本
#       （例如 2026-10-10 的构建），页面会只剩 6 个模块，「驾驶舱噪声库」消失。
#
# 用法（任意目录均可）：
#   bash frontend/verify-dist.sh
#   bash frontend/verify-dist.sh --backend http://<DEPLOY_HOST>:8081
#
# 退出码：0 = dist 含模块7 且后端接口正常；非 0 = 有问题（会打印原因）
# =============================================================================
set -u

cd "$(dirname "$0")" || exit 1
DIST_DIR="$(pwd)/dist"
BACKEND="http://localhost:8081"

while [ $# -gt 0 ]; do
  case "$1" in
    --backend) BACKEND="${2:?}"; shift 2 ;;
    *) echo "未知参数: $1"; exit 2 ;;
  esac
done

fail=0
ok()   { echo "  [OK]   $*"; }
bad()  { echo "  [缺失] $*"; fail=1; }

echo "=================================================================="
echo " 校验前端产物 frontend/dist（模块7 驾驶舱噪声库）"
echo "=================================================================="

if [ ! -f "$DIST_DIR/index.html" ]; then
  bad "dist/index.html 不存在 —— 尚未构建，需先构建 dist（见 README-update.md §10.5）"
else
  ok "dist/index.html 存在（$(stat -c '%y' "$DIST_DIR/index.html" 2>/dev/null | cut -d. -f1)）"
fi

MAIN_JS_REL=$(grep -oE 'assets/index-[A-Za-z0-9_-]+\.js' "$DIST_DIR/index.html" 2>/dev/null | head -1)
MAIN_CSS_REL=$(grep -oE 'assets/index-[A-Za-z0-9_-]+\.css' "$DIST_DIR/index.html" 2>/dev/null | head -1)

if [ -z "$MAIN_JS_REL" ]; then
  bad "index.html 中找不到 assets/index-*.js 引用"
else
  ok "主 JS: $MAIN_JS_REL"
fi

if [ -n "$MAIN_JS_REL" ]; then
  MAIN_JS="$DIST_DIR/$MAIN_JS_REL"
  if [ ! -f "$MAIN_JS" ]; then
    bad "index.html 引用的 $MAIN_JS_REL 在 dist 中不存在（dist 与 index.html 不一致）"
  else
    echo ""
    echo " 检查新功能标记（缺任何一项都说明 dist 不是最新源码构建）："
    # 模块7 必需标记
    for kw in "驾驶舱噪声库" "moduleNoise" "噪声音频片段频谱分析"; do
      if grep -q "$kw" "$MAIN_JS"; then ok "包含「$kw」"; else bad "未找到「$kw」"; fi
    done
    # 模块6 批量分配（同一份构建应同时包含）
    if grep -q "批量语音视觉通道分配" "$MAIN_JS"; then
      ok "包含「批量语音视觉通道分配」"
    else
      bad "未找到「批量语音视觉通道分配」（模块6 也可能是旧版）"
    fi
    echo ""
    echo " 版本新鲜度对照（源码修改时间 vs dist 构建时间）："
    SRC_VIEW="$(pwd)/src/views/ModuleNoiseLibrary.vue"
    if [ -f "$SRC_VIEW" ]; then
      if [ "$SRC_VIEW" -nt "$DIST_DIR/index.html" ]; then
        bad "src/views/ModuleNoiseLibrary.vue 比 dist 新 —— dist 已过期，必须重新构建"
      else
        ok "dist 不早于噪声库源码"
      fi
    fi
  fi
fi

echo ""
echo " 后端接口与静态资源（$BACKEND）："
if command -v curl >/dev/null 2>&1; then
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 8 "$BACKEND/api/noise-library/phases" 2>/dev/null)
  [ "$code" = "200" ] && ok "GET /api/noise-library/phases -> 200" || bad "GET /api/noise-library/phases -> ${code:-无响应}（后端未启动？）"

  code=$(curl -s -o /dev/null -w '%{http_code}' -m 8 "$BACKEND/api/noise-library/recordings" 2>/dev/null)
  [ "$code" = "200" ] && ok "GET /api/noise-library/recordings -> 200" || bad "GET /api/noise-library/recordings -> ${code:-无响应}"

  code=$(curl -s -o /dev/null -w '%{http_code}' -m 8 "$BACKEND/api/noise-library/recording_4" 2>/dev/null)
  [ "$code" = "200" ] && ok "GET /api/noise-library/recording_4 -> 200" || bad "GET /api/noise-library/recording_4 -> ${code:-无响应}"

  audio_code=$(curl -s -o /dev/null -w '%{http_code}' -m 8 \
    "$BACKEND/audio/noise/recording_4_ch1/recording_4_ch1_seg0001.wav" 2>/dev/null)
  [ "$audio_code" = "200" ] && ok "音频片段 -> 200" || bad "音频片段 -> ${audio_code:-无响应}（检查 backend/noise_clips/ 是否就位）"

  spec_code=$(curl -s -o /dev/null -w '%{http_code}' -m 8 \
    "$BACKEND/spectra/noise/recording_4_ch1/recording_4_ch1_seg0001/SPLA_narrowband.png" 2>/dev/null)
  [ "$spec_code" = "200" ] && ok "频谱图 -> 200" || bad "频谱图 -> ${spec_code:-无响应}（检查 backend/spectrum_plots/ 是否就位）"
else
  echo "  [跳过] 未找到 curl"
fi

echo ""
if [ "$fail" -eq 0 ]; then
  echo "✅ 校验通过：dist 含模块7，后端接口与静态资源正常。"
  echo "   浏览器请按 Ctrl+F5 强制刷新后查看首页第 7 个模块「驾驶舱噪声库」。"
  exit 0
fi
echo "❌ 校验未通过，请按 README-update.md 第 10 节处理："
echo "   1) dist 是旧构建 → 在 x86_64 机器执行 frontend/build-offline.sh 重建 dist；"
echo "   2) 后端接口/静态资源异常 → 检查 backend/ 下 cockpit.db、noise_clips/、spectrum_plots/。"
exit 1
