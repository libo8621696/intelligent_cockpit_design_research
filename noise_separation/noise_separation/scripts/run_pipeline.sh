#!/usr/bin/env bash
# 完整生产流水线，面向以下两种训练环境：
#
#   · 4×NVIDIA L20  + Ubuntu 22.04（<TRAIN_HOST_A>，单机 4 卡 NCCL DDP）
#   · 2×NVIDIA V100 + Ubuntu 18.04（<TRAIN_HOST_B>，单机 2 卡 NCCL DDP）
#
# 用法：
#   bash scripts/run_pipeline.sh configs/default.yaml          # 自动探测卡数/型号
#   NPROC=4 BATCH_SIZE=4 bash scripts/run_pipeline.sh          # L20 手动指定
#   NPROC=2 BATCH_SIZE=2 WORKERS=4 bash scripts/run_pipeline.sh # V100
#   NOISE_SEP_DEVICE=cpu NPROC=1 bash scripts/run_pipeline.sh configs/smoke.yaml
#   SKIP_EXPORT=1 bash scripts/run_pipeline.sh configs/default.yaml  # 老训练机只训练
#
# 八阶段：数据库 → MC-MixIT 噪声分离训练 → 离线分离/Leq 回写 → 声学合成器
#        → **文本条件模型训练** → **分离/数值模型 ONNX+INT8 量化**
#        → **文本模型 ONNX/INT8** → **需求文字 → 音频 + 频谱图** 样例验收
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
CONFIG="${1:-configs/default.yaml}"
PYTHON="${PYTHON:-python3}"

# ---------------------------------------------------------------- 代码版本自检
# 2026-11-12 的 diag_workers2.log / diag_forkserver.log 都显示训练机在跑旧版代码：
# 没有 [2-pre] 自检、timeout 仍是 30min、CUDA_VISIBLE_DEVICES 未限制。
# 这里做硬性防呆，避免"照着新文档跑旧代码"再白等 30 分钟。
CODE_REV="2026-11-24a"
echo "=== 代码版本 CODE_REV=$CODE_REV ==="
for f in scripts/check_ddp.py scripts/verify_sync.py scripts/make_sync_bundle.py; do
  if [[ ! -f "$f" ]]; then
    echo "❌ 缺少 $f：本机不是最新版代码，已停止。" >&2
    echo "   请按 README-update.md §9.13 第 1 步生成 code_patch.tgz 并解压到项目根。" >&2
    exit 1
  fi
done
if [[ -f CODE_SYNC.json ]]; then
  "$PYTHON" scripts/verify_sync.py --strict || {
    echo "❌ 代码校验失败，停止训练（避免跑旧代码）。" >&2
    exit 1
  }
else
  echo "  ⚠ 无 CODE_SYNC.json，跳过逐文件校验；建议用 make_sync_bundle.py 生成补丁包"
fi
"$PYTHON" - <<'PY'
import hashlib, pathlib
for f in ("noise_sep/distributed.py", "scripts/run_pipeline.sh", "scripts/check_ddp.py"):
    p = pathlib.Path(f)
    h = hashlib.sha256(p.read_bytes()).hexdigest()[:10] if p.exists() else "MISSING"
    print(f"  [ver] {f} {h}")
PY

# ---------------------------------------------------------------- 硬件探测
GPU_NAME=""
GPU_COUNT=0
if command -v nvidia-smi >/dev/null 2>&1; then
  GPU_COUNT="$(nvidia-smi -L 2>/dev/null | wc -l | tr -d ' ')"
  GPU_NAME="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1 || true)"
fi

if [[ -z "${NOISE_SEP_DEVICE:-}" ]]; then
  if [[ "$GPU_COUNT" -gt 0 ]]; then
    export NOISE_SEP_DEVICE=cuda
  else
    export NOISE_SEP_DEVICE=cpu
  fi
fi

if [[ -z "${NPROC:-}" ]]; then
  if [[ "$NOISE_SEP_DEVICE" == "cpu" || "$GPU_COUNT" -eq 0 ]]; then
    NPROC=1
  elif [[ "$GPU_NAME" == *V100* ]]; then
    NPROC=$(( GPU_COUNT < 2 ? GPU_COUNT : 2 ))      # V100 环境最多 2 卡
  else
    NPROC=$(( GPU_COUNT < 4 ? GPU_COUNT : 4 ))      # L20 环境最多 4 卡
  fi
fi

# 每卡 batch：默认 2（V100 30 GB 的安全值）；L20 可显式 BATCH_SIZE=4
BATCH_SIZE="${BATCH_SIZE:-2}"
# 每卡 DataLoader worker：V100 老机器 CPU 少，默认 4
if [[ -z "${WORKERS:-}" ]]; then
  if [[ "$GPU_NAME" == *V100* ]]; then WORKERS=4; else WORKERS=8; fi
fi

if [[ "$NPROC" -gt 1 && "$NOISE_SEP_DEVICE" == "cpu" ]]; then
  echo "错误: NPROC=$NPROC 但设备为 CPU；多进程训练需要 CUDA/NCCL。" >&2
  exit 1
fi
if [[ "$GPU_COUNT" -gt 0 ]]; then
  if [[ "$GPU_NAME" == *V100* ]]; then HW_MAX=2; else HW_MAX=4; fi
  HW_LIMIT=$(( GPU_COUNT < HW_MAX ? GPU_COUNT : HW_MAX ))
  if [[ "$NPROC" -gt "$HW_LIMIT" ]]; then
    echo "错误: NPROC=$NPROC 超过本机可用上限 $HW_LIMIT（$GPU_NAME × $GPU_COUNT）。" >&2
    exit 1
  fi
fi

echo "=== 训练环境 ==="
if [[ "$GPU_COUNT" -gt 0 ]]; then
  echo "  设备: $NOISE_SEP_DEVICE   卡数(NPROC): $NPROC   每卡 batch: $BATCH_SIZE   workers: $WORKERS"
  echo "  GPU: $GPU_NAME × $GPU_COUNT"
else
  echo "  设备: $NOISE_SEP_DEVICE   卡数(NPROC): $NPROC"
  echo "  未检测到 NVIDIA GPU：batch/workers 使用配置文件中的值"
fi
if [[ "${DRY_RUN:-0}" == "1" ]]; then
  echo "  (DRY_RUN=1，仅打印硬件探测结果)"
  exit 0
fi

# ---------------------------------------------------------------- 运行时稳定性
# ① OpenMP 防护（常规保留）。diag_workers2.log 显示 OMP/MKL/OPENBLAS 均为 1
#    且全文无 "OMP: Error #15"，已排除该冲突是本次根因。
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-1}"

# ② NCCL 传输层防护 —— diag_workers2.log 的真正根因：
#    首个 ALLGATHER(SeqNum=1, NumelIn=1, NumelOut=4) 卡满 30 分钟，
#    4 个 rank 的 watchdog 同时超时后终止进程（最终表现为 exitcode -6）。
#    单机训练用不到 IB；8 卡 L20 上 P2P 常导致首个集合通信无法完成。
#    默认关闭 P2P/IB，跑通后可用 NCCL_ENABLE_P2P=1 / NCCL_ENABLE_IB=1 恢复。
if [[ "${NCCL_ENABLE_P2P:-0}" != "1" ]]; then export NCCL_P2P_DISABLE="${NCCL_P2P_DISABLE:-1}"; fi
if [[ "${NCCL_ENABLE_IB:-0}" != "1" ]]; then export NCCL_IB_DISABLE="${NCCL_IB_DISABLE:-1}"; fi
# 兼容上一版的开关写法
if [[ "${NCCL_DISABLE_P2P:-0}" == "1" ]]; then export NCCL_P2P_DISABLE=1; fi
if [[ "${NCCL_DISABLE_IB:-0}" == "1" ]]; then export NCCL_IB_DISABLE=1; fi

# ③ 快速失败：默认 5 分钟（30 分钟只是白等），关掉 C++ 堆栈符号化
#    （上次从 watchdog 超时到真正 abort 又耗了 8 分钟）。
export NOISE_SEP_DDP_TIMEOUT_MIN="${NOISE_SEP_DDP_TIMEOUT_MIN:-5}"
export TORCH_DISABLE_ADDR2LINE="${TORCH_DISABLE_ADDR2LINE:-1}"
export NCCL_DEBUG="${NCCL_DEBUG:-WARN}"
export TORCH_DISTRIBUTED_DEBUG="${TORCH_DISTRIBUTED_DEBUG:-DETAIL}"
export TORCH_SHOW_CPP_STACKTRACES="${TORCH_SHOW_CPP_STACKTRACES:-0}"
export TORCH_NCCL_ASYNC_ERROR_HANDLING="${TORCH_NCCL_ASYNC_ERROR_HANDLING:-1}"
# DEBUG_NCCL=1：打印 NCCL 初始化细节，看它卡在哪张卡 / 哪个网卡
if [[ "${DEBUG_NCCL:-0}" == "1" ]]; then
  export NCCL_DEBUG=INFO
  export NCCL_DEBUG_SUBSYS="${NCCL_DEBUG_SUBSYS:-INIT,ENV,GRAPH}"
fi

# ④ 8 卡机器上只暴露前 NPROC 张，避免 NCCL 探测到其它卡或被别的作业干扰；
#    需要换卡时自行 export CUDA_VISIBLE_DEVICES=4,5,6,7 覆盖。
if [[ -z "${CUDA_VISIBLE_DEVICES:-}" && "$GPU_COUNT" -gt 0 && "$NPROC" -gt 1 ]]; then
  DEV_LIST="$(seq -s, 0 $((NPROC - 1)))"
  export CUDA_VISIBLE_DEVICES="$DEV_LIST"
  echo "  自动限制 CUDA_VISIBLE_DEVICES=$DEV_LIST（可用 export 覆盖）"
fi

MASTER_PORT="${MASTER_PORT:-29501}"
CHECK_DDP="${CHECK_DDP:-1}"        # 阶段 2 前跑 gloo+nccl 快速自检；设 0 可跳过
# torchrun 入口：优先用环境变量 TORCHRUN（可写成 "python3 -m torch.distributed.run"），
# 其次 PATH 里的 torchrun，最后回退到与 $PYTHON 同一环境的 -m 入口，
# 避免出现「torchrun 来自 A 环境、python3 来自 B 环境」的版本错配。
if [[ -n "${TORCHRUN:-}" ]]; then
  read -ra TORCHRUN_CMD <<< "$TORCHRUN"
elif command -v torchrun >/dev/null 2>&1; then
  TORCHRUN_CMD=(torchrun)
else
  TORCHRUN_CMD=("$PYTHON" -m torch.distributed.run)
fi
echo "  torchrun 入口: ${TORCHRUN_CMD[*]}"

# DEBUG_DDP=1：强制单卡 / 0 worker
if [[ "${DEBUG_DDP:-0}" == "1" ]]; then
  NPROC=1
  WORKERS=0
  CHECK_DDP=0
  echo "  (DEBUG_DDP=1：强制单卡 / 0 worker，跳过 DDP 自检)"
fi
if [[ "$WORKERS" -gt 4 && "$NPROC" -gt 1 ]]; then
  echo "  ⚠ WORKERS=$WORKERS × NPROC=$NPROC = $((WORKERS * NPROC)) 个 DataLoader 子进程" >&2
fi

# 训练前把关键环境写进日志
"$PYTHON" - <<'PY'
import os, shutil
import torch
import torch.distributed as dist
print("  [env] torch", torch.__version__, "cuda", torch.cuda.is_available(),
      "gpus", torch.cuda.device_count() if torch.cuda.is_available() else 0)
print("  [env] CUDA_VISIBLE_DEVICES =", os.environ.get("CUDA_VISIBLE_DEVICES", "<未设置>"))
print("  [env] nccl_available =", dist.is_nccl_available())
print("  [env] OMP/MKL/OPENBLAS =", os.environ.get("OMP_NUM_THREADS"),
      os.environ.get("MKL_NUM_THREADS"), os.environ.get("OPENBLAS_NUM_THREADS"))
print("  [env] NCCL P2P/IB disabled =", os.environ.get("NCCL_P2P_DISABLE"),
      os.environ.get("NCCL_IB_DISABLE"), "| DEBUG =", os.environ.get("NCCL_DEBUG"))
print("  [env] DDP timeout(min) =", os.environ.get("NOISE_SEP_DDP_TIMEOUT_MIN"))
try:
    u = shutil.disk_usage("/dev/shm")
    print("  [env] /dev/shm free(MiB) =", round(u.free / 1024 ** 2))
except OSError:
    print("  [env] /dev/shm 不可访问")
PY
echo "  [env] /dev/shm: $(df -h /dev/shm 2>/dev/null | tail -1 || true)"

# ---------------------------------------------------------------- 1. 数据库
echo "=== [1/8] 从 backend/cockpit.db + backend/noise_clips 构建数据库 ==="
# 每次都重建，确保 data/*.json 与根文件夹的 SQLite / wav 片段严格一致。
# 溯源字段写仓库相对路径，训练机之间拷代码不会带上构建机的绝对路径。
"$PYTHON" -m noise_sep.build_database --config "$CONFIG"
"$PYTHON" - <<'PY'
import json, sys
sys.path.insert(0, ".")
from noise_sep.database import load_database, validate_database, validate_strict_records
db = load_database("data/noise_database.json")
validate_database(db)
validate_strict_records(json.load(open("data/flight_noise_metadata.json", encoding="utf-8")))
assert db["source_type"] == "sqlite", db["source_type"]
print(f"  记录 {len(db['records'])} / 可用音频 {db['build_report']['audio_exists']} / "
      f"源 {db['source_sqlite']}")
PY

# ---------------------------------------------------------------- 2. 分离训练
echo "=== [2/8] MC-MixIT 自监督噪声分离训练 ==="
# 外层再包一层 timeout：即使 NCCL 自检自身卡死，也不会无限等
_ddp_check() {
  local secs="$1"; shift
  if command -v timeout >/dev/null 2>&1; then
    timeout "$secs" "$@"
  else
    "$@"
  fi
}

DDP_READY=1
if [[ "${CHECK_DDP:-1}" == "1" && "$NPROC" -gt 1 ]]; then
  echo "=== [2-pre/8] DDP 通信快速自检（gloo → nccl） ==="
  if ! _ddp_check 180 "${TORCHRUN_CMD[@]}" --nproc_per_node="$NPROC" \
        --master_port="$((MASTER_PORT + 10))" \
        scripts/check_ddp.py --backend gloo --timeout-sec 60; then
    echo "  ⚠ gloo 自检失败（进程间 TCP 通信异常）"
    DDP_READY=0
  fi
  if [[ "$DDP_READY" == "1" ]]; then
    if ! _ddp_check 240 "${TORCHRUN_CMD[@]}" --nproc_per_node="$NPROC" \
          --master_port="$((MASTER_PORT + 11))" \
          scripts/check_ddp.py --backend nccl --timeout-sec 90; then
      echo "  ⚠ NCCL 自检失败（GPU 间集合通信不通）"
      DDP_READY=0
    fi
  fi
  if [[ "$DDP_READY" == "1" ]]; then
    echo "  ✅ DDP 通信正常，使用 $NPROC 卡训练"
  fi
fi

if [[ "$DDP_READY" == "0" ]]; then
  if [[ "${AUTO_FALLBACK:-1}" == "1" ]]; then
    echo "=== ⚠ 自动降级：改为单卡训练（不建立 NCCL 进程组，训练可完成但更慢） ==="
    echo "    要恢复多卡：按 README-update.md §9.4.6 排查 NCCL 后设 AUTO_FALLBACK=0 重跑"
    NPROC=1
    WORKERS=0
    export NOISE_SEP_DEVICE=cuda
    CHECK_DDP=0
  else
    echo "❌ AUTO_FALLBACK=0 且 DDP 自检失败，停止。按 README-update.md §9.4.6 排查。" >&2
    exit 1
  fi
fi

TRAIN_ARGS=(--config "$CONFIG")
# 只有在真实 GPU 上才用脚本推断的 batch/worker 覆盖配置；CPU 冒烟保留
# configs/smoke.yaml 里的极小值（batch=1 / workers=0）。
if [[ "$GPU_COUNT" -gt 0 ]]; then
  TRAIN_ARGS+=(--batch-size "$BATCH_SIZE" --num-workers "$WORKERS")
fi
if [[ "$NPROC" -gt 1 ]]; then
  "${TORCHRUN_CMD[@]}" --nproc_per_node="$NPROC" --master_port="$MASTER_PORT" \
    -m noise_sep.train_separation "${TRAIN_ARGS[@]}"
else
  "$PYTHON" -m noise_sep.train_separation "${TRAIN_ARGS[@]}"
fi

# ---------------------------------------------------------------- 3. 离线分离
echo "=== [3/8] 离线分离 + 物理对齐 + 紧凑标签 ==="
"$PYTHON" -m noise_sep.extract --config "$CONFIG"

# ---------------------------------------------------------------- 4. 合成器
echo "=== [4/8] 轻量声学合成器训练（同时产出 synth_database.json） ==="
if [[ "$NPROC" -gt 1 ]]; then
  "${TORCHRUN_CMD[@]}" --nproc_per_node="$NPROC" --master_port="$MASTER_PORT" \
    -m noise_sep.train_synth --config "$CONFIG"
else
  "$PYTHON" -m noise_sep.train_synth --config "$CONFIG"
fi
# train_synth 会在缺失时自动从 separated_database.json 生成 synth_database.json，
# 这是下一步文本模型训练的标签来源；这里显式校验，避免后续报晦涩的 FileNotFound。
"$PYTHON" - "$CONFIG" <<'PY'
import sys
sys.path.insert(0, ".")
from noise_sep.config import Config, resolve
cfg = Config.from_file(sys.argv[1])
p = resolve(cfg["synth.separated_database"]).with_name("synth_database.json")
assert p.is_file(), f"缺少文本训练标签库 {p}；请检查 train_synth 是否成功"
print(f"  文本训练标签库: {p}")
PY

# ---------------------------------------------------------------- 5. 文本条件模型
echo "=== [5/8] 训练「任务场景需求文字 → 参数/阶段」文本条件模型 ==="
# 文本分支只有约 0.2 M 参数、标签来自 2376 条结构化记录，单进程即可；
# 不必占用 DDP 卡，也避免在 V100 老机器上做 NCCL 初始化。
TEXT_ARGS=(--config "$CONFIG" --stage text)
if [[ -n "${TEXT_MAX_STEPS:-}" ]]; then TEXT_ARGS+=(--max-steps "$TEXT_MAX_STEPS" --max-val-steps "$TEXT_MAX_STEPS"); fi
"$PYTHON" -m noise_sep.train_text "${TEXT_ARGS[@]}"

# ---------------------------------------------------------------- 6. 数值模型导出
if [[ "${SKIP_EXPORT:-0}" == "1" ]]; then
  echo "=== [6/8] SKIP_EXPORT=1，跳过 ONNX 导出（请在 L20 机或 WSL 开发机执行） ==="
else
  echo "=== [6a/8] 噪声分离模型本体（TDCN++）ONNX + INT8 量化 ==="
  "$PYTHON" scripts/export_onnx.py --model separation --config "$CONFIG" --quantize \
    || echo "⚠ 分离模型导出跳过（缺少 onnx / onnxruntime；.pt 权重仍可用）"
  echo "=== [6b/8] 参数化声学合成器 ONNX + INT8 量化（兼容旧接口） ==="
  "$PYTHON" scripts/export_onnx.py --model numeric --config "$CONFIG" --quantize \
    || echo "⚠ 数值模型导出跳过（缺少 onnx / onnxruntime；不影响文本模型）"
fi

# ---------------------------------------------------------------- 7. 文本模型导出
if [[ "${SKIP_EXPORT:-0}" == "1" ]]; then
  echo "=== [7/8] SKIP_EXPORT=1，跳过文本 ONNX 导出 ==="
else
  echo "=== [7/8] 文本→音频+频谱 单图 ONNX + 两种 INT8 量化 ==="
  # 需要 torch ≥ 2.6 + onnxscript（4×L20 机 / WSL 开发机）；
  # 2×V100 + Ubuntu 18.04 的 cu118 torch 通常没有 dynamo 导出器，
  # 导出失败时本步只告警，训练产物 .pt 仍完整可用，换机导出即可。
  "$PYTHON" scripts/export_onnx.py --model text --config "$CONFIG" \
    --quantize --torch-quantize \
    || echo "⚠ 文本 ONNX 导出跳过：请在 torch≥2.6 的机器执行 export_onnx.py --model text；已训练的 .pt 可用 TextModelEngine 直接推理"
fi

# ---------------------------------------------------------------- 8. 验收样例
echo "=== [8/8] 需求文字 → 5 s 双通道 WAV + 声谱图 + 1/3 倍频程图 ==="
"$PYTHON" scripts/text_to_noise.py --config "$CONFIG" \
  --text "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节" \
  --out-dir runs/text_demo --stem climb_18000ft --seed 0

echo "✅ 流水线完成："
echo "   分离模型  runs/separation/{best.pt,noise_separator.onnx,noise_separator.int8.onnx}"
echo "   合成器    runs/synth/{best.pt,noise_synthesizer*.onnx}"
echo "   文本模型  runs/text_synth/{best.pt,best.int8.pt,text_noise_synthesizer*.onnx}"
echo "   验收样例  runs/text_demo/climb_18000ft.{wav,json,npz}"
