#!/usr/bin/env python3
"""构建「基于需求文本的噪声生成」纯内网离线部署包。

部署机 <DEPLOY_HOST>（Ubuntu 22.04 / x86_64 / 完全内网）**不能安装任何
第三方库**，所以本脚本产出的包把依赖以 ``vendor/`` 目录**随包携带**：
把预先下载好的 ``.whl`` 用 ``zipfile`` 解压进去，启动时只设置
``PYTHONPATH`` / ``LD_LIBRARY_PATH``，不执行 ``pip install``、不改系统目录。

在有网的开发机（Win11 + WSL Ubuntu 22.04）执行::

    # 1) 下载 x86_64 / cp311 的 wheels
    #    部署机实测 python3 -V = Python 3.11.11（见 README-update.md §8.8.8），
    #    不是 Ubuntu 22.04 自带的 3.10，因此 ABI 必须是 cp311。
    #    ORT 的 cp311 轮子标签是 manylinux_2_27/2_28_x86_64，
    #    与 numpy 的 manylinux_2_17_x86_64 不同，三个平台标签都要给。
    pip download --only-binary=:all: \\
        --platform manylinux_2_17_x86_64 \\
        --platform manylinux_2_27_x86_64 \\
        --platform manylinux_2_28_x86_64 \\
        --implementation cp --python-version 311 --abi cp311 \\
        -d wheels numpy==1.26.4 onnxruntime==1.20.1
    #    （onnxruntime 的依赖 coloredlogs/flatbuffers/humanfriendly/packaging/
    #      protobuf/sympy/mpmath/pyreadline3 会一并下载）

    # 2) 打包（默认 --python-tag cp311，会校验每个二进制 wheel 的 ABI）
    python scripts/build_offline_bundle.py \\
        --config configs/default.yaml --wheels wheels \\
        --python-tag cp311 --out dist/text_noise_bundle.tar.gz

产物目录结构::

    text_noise_bundle/
    ├── model/       text_noise_synthesizer.onnx / .int8.onnx / metadata
    ├── runtime/     text_noise_server.py（纯标准库 HTTP 服务）
    ├── vendor/      numpy / onnxruntime 及依赖（whl 解压，不是安装）
    ├── start.sh / stop.sh
    ├── README.txt   MANIFEST.sha256
    └── logs/        （运行时生成）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from noise_sep.config import Config, resolve  # noqa: E402
from noise_sep.onnx_external import (  # noqa: E402
    external_locations,
    inline_external_data,
    verify_self_contained,
)

START_SH = r'''#!/usr/bin/env bash
# 纯内网启动：不安装任何依赖，只把随包携带的 vendor/ 挂到 PYTHONPATH。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
PYTHON="${PYTHON:-python3}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8001}"
THREADS="${TEXT_NOISE_THREADS:-2}"
PREFER_QUANTIZED="${PREFER_QUANTIZED:-0}"

EXTRA_ARGS=()
if [[ "$PREFER_QUANTIZED" == "1" ]]; then
  EXTRA_ARGS+=(--prefer-quantized)   # 应急：INT8 模型通常是自包含单文件
fi

export PYTHONPATH="$HERE/vendor${PYTHONPATH:+:$PYTHONPATH}"
export LD_LIBRARY_PATH="$HERE/vendor/onnxruntime/capi${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export TEXT_NOISE_THREADS="$THREADS"
mkdir -p logs

if [[ -f .server.pid ]] && kill -0 "$(cat .server.pid)" 2>/dev/null; then
  echo "[text-noise] 已在运行 (pid $(cat .server.pid))"; exit 0
fi

# 自检 1：vendor 里的两个依赖是否可导入（缺 wheel 时给出明确提示）
"$PYTHON" - <<'PY' || { echo "[text-noise] vendor 依赖不全，请重新执行 build_offline_bundle.py --wheels"; exit 1; }
import numpy, onnxruntime
print("[text-noise] numpy", numpy.__version__, "onnxruntime", onnxruntime.__version__)
PY

# 自检 2：真正加载一次 ONNX 模型，缺 external data（*.onnx.data）会在这里
# 立即失败并给出中文提示，而不是等 nohup 后台进程起来后才发现。
"$PYTHON" runtime/text_noise_server.py --model-dir model "${EXTRA_ARGS[@]}" --check-only || {
  echo "[text-noise] 模型加载自检失败，按上面提示修复后重试"; exit 1
}

nohup "$PYTHON" runtime/text_noise_server.py \
    --model-dir model --host "$HOST" --port "$PORT" --threads "$THREADS" "${EXTRA_ARGS[@]}" \
    > logs/server.log 2>&1 &
echo $! > .server.pid
echo "[text-noise] pid $(cat .server.pid) -> $HOST:$PORT"

for i in $(seq 1 40); do
  if curl -fsS "http://$HOST:$PORT/health" >/dev/null 2>&1; then
    echo "[text-noise] ready"; curl -fsS "http://$HOST:$PORT/health"; echo; exit 0
  fi
  sleep 0.5
done
echo "[text-noise] 启动超时，日志："; tail -40 logs/server.log; exit 1
'''

STOP_SH = r'''#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
if [[ -f .server.pid ]]; then
  PID="$(cat .server.pid)"
  if kill -0 "$PID" 2>/dev/null; then kill "$PID"; echo "[text-noise] stopped $PID"; fi
  rm -f .server.pid
else
  echo "[text-noise] 未运行"
fi
'''

README = r'''基于需求文本的驾驶舱噪声生成 · 纯内网离线包
================================================

【零安装】本包不执行 pip install / apt install。numpy 与 onnxruntime 以
vendor/ 目录随包携带，start.sh 只设置 PYTHONPATH 与 LD_LIBRARY_PATH。
系统只需要：python3、curl、bash。
【ABI】部署机实测 python3 -V = Python 3.11.11，本包 wheel 为 __PYTHON_TAG__ /
x86_64（numpy: manylinux_2_17；onnxruntime: manylinux_2_27/2_28）。
换 Python 版本必须在有网机重新 pip download 并重建本包。
【模型自包含】model/ 下的 .onnx 已把 external data（*.onnx.data）内联为单文件，
打包脚本用 onnx + onnxruntime 做过加载自检；部署端不需要任何 .data 文件。
若看到 "cannot get file size ... *.onnx.data"，说明拿到的是旧版包，请重新打包。

【部署机】<DEPLOY_HOST> / Ubuntu 22.04 / x86_64 / 完全内网
【监听】  127.0.0.1:8001（仅本机；由 Java 后端 8081 反向代理对外）
【前端】  /api/textNoise/* → serve-dist.mjs(5173) → Java(8081) → 本服务(8001)

启动 / 停止 / 自检：
    cd /opt/cockpit-text-noise
    bash start.sh
    bash stop.sh
    curl -s http://127.0.0.1:8001/health
    curl -s -X POST http://127.0.0.1:8001/api/v1/text/synthesize/json \
      -H 'Content-Type: application/json' \
      -d '{"text":"现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节","seed":0}'

接口：
    GET  /health                                 健康检查 + 模型信息
    GET  /api/v1/text/model-info                 输入输出契约
    POST /api/v1/text/synthesize                 → audio/wav (24 bit/2 ch)
    POST /api/v1/text/synthesize/json            → JSON(wav+两张PNG base64、参数、Leq)
    POST /api/v1/text/synthesize/images?kind=spectrogram|third_octave → image/png

产物：5 s / 65536 Hz / 24 bit / 双通道 WAV；声谱图；A 计权 1/3 倍频程谱。
文字中写明的数值（高度、俯仰角、空速等）由图内数值槽解码器如实采用，
JSON 的 stated_by_text 字段可用于审计。

注意：vendor 中的 wheel 必须与部署机 Python 版本/ABI 一致（x86_64 + __PYTHON_TAG__）。
换 Python 版本请在有网机重新 pip download 并重建本包。

排错：
    ImportError: ... cannot open shared object file
        → LD_LIBRARY_PATH 未生效，确认 vendor/onnxruntime/capi/libonnxruntime.so* 存在
    ModuleNotFoundError: No module named 'numpy'
        → wheel 解包不完整，检查 vendor/numpy/ 目录与 MANIFEST.sha256
    Illegal instruction / version `GLIBC_2.27' not found
        → 下错了架构或平台标签，须为 x86_64 + manylinux_2_17/2_27/2_28
    filesystem error: cannot get file size ... [model/xxx.onnx.data]
        → 模型用了 external data 但缺 .data 文件（旧版包）。
          最快：把打包机同目录的 xxx.onnx.data 拷到 model/；
          根治：用新版 build_offline_bundle.py 重新打包（会自动内联）。
    Removing initializer 'val 5000' ...
        → 只是 ORT 的无害优化告警，不是错误，不用处理。
'''


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _write_text(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    if executable:
        path.chmod(0o755)


def build(args: argparse.Namespace) -> Path:
    cfg = Config.from_file(args.config)
    if args.model_dir:
        model_src = Path(args.model_dir)
    else:
        model_src = resolve(cfg.get(
            "text_service.onnx_path", "runs/text_synth/text_noise_synthesizer.onnx"
        )).parent
    fp32 = model_src / "text_noise_synthesizer.onnx"
    if not fp32.is_file():
        raise FileNotFoundError(
            f"找不到 {fp32}；请先运行 "
            "`python scripts/export_onnx.py --model text --config <cfg> --quantize`"
        )
    metadata = model_src / "text_model_metadata.json"
    if not metadata.is_file():
        raise FileNotFoundError(f"缺少 ONNX 元数据 {metadata}")

    out = Path(args.out).resolve()
    stage = Path(tempfile.mkdtemp(prefix="text_noise_bundle_"))
    bundle = stage / "text_noise_bundle"
    (bundle / "model").mkdir(parents=True)
    (bundle / "runtime").mkdir()
    (bundle / "vendor").mkdir()
    (bundle / "logs").mkdir()

    # 关键修复：dynamo 导出的 FP32 图会引用 <model>.onnx.data（external data）。
    # 旧版只拷 .onnx，部署端 ORT 会报 "cannot get file size ... *.onnx.data"。
    # 这里把 external data **内联**进 bundle 内的副本（不改源文件），
    # 并逐个校验产物不再引用任何 sidecar，保证交付永远自包含。
    copied = []
    for src in (fp32, metadata, model_src / "text_noise_synthesizer.int8.onnx"):
        if not src.is_file():
            continue
        dst = bundle / "model" / src.name
        if src.suffix == ".onnx":
            locations = external_locations(src)
            if locations:
                _, size = inline_external_data(src, output=dst)
                print(
                    f"[bundle] 内联 {src.name} 的 external data {locations} "
                    f"-> {size / 1e6:.1f} MB 单文件"
                )
            else:
                shutil.copy2(src, dst)
            verify_self_contained(dst)
        else:
            shutil.copy2(src, dst)
        copied.append(src.name)
    print(f"[bundle] 模型（均已内联、自包含）: {', '.join(copied)}")

    runtime_src = PROJECT_ROOT / "runtime" / "text_noise_server.py"
    if not runtime_src.is_file():
        raise FileNotFoundError(f"缺少运行时 {runtime_src}")
    shutil.copy2(runtime_src, bundle / "runtime" / "text_noise_server.py")

    tag = args.python_tag
    wheels = sorted(Path(args.wheels).glob("*.whl")) if args.wheels else []
    if wheels:
        # 二进制 wheel 的 ABI / 架构必须与部署机一致：cp311 + x86_64。
        # 纯 Python 轮子（*-py3-none-any.whl）不含 -cp3xx- 标签，跳过校验。
        binary = [w for w in wheels if "-cp3" in w.name]
        bad_abi = [w.name for w in binary if f"-{tag}-" not in w.name]
        bad_arch = [w.name for w in binary if "x86_64" not in w.name]
        if bad_abi or bad_arch:
            raise RuntimeError(
                f"wheel 与部署机不匹配（--python-tag {tag} / x86_64）：\n"
                f"  ABI 不符: {bad_abi or '无'}\n  架构不符: {bad_arch or '无'}\n"
                "请在有网机按 README.txt 的 pip download 命令重新下载。"
            )
        if not binary:
            raise RuntimeError("wheels 目录里没有任何二进制轮子，无法在纯内网机导入 numpy/onnxruntime")
        for whl in wheels:
            with zipfile.ZipFile(whl) as zf:
                zf.extractall(bundle / "vendor")
            print(f"[bundle] 解包 wheel: {whl.name}")
        if not (bundle / "vendor" / "onnxruntime").is_dir() or not (
            bundle / "vendor" / "numpy"
        ).is_dir():
            raise RuntimeError(
                "vendor 里缺少 numpy/ 或 onnxruntime/；请确认 wheel 平台为 "
                "x86_64 + manylinux_2_17/2_27/2_28 且 ABI 为 " + tag
            )
        print(f"[bundle] ABI 校验通过: {tag} / x86_64（{len(binary)} 个二进制轮子）")
    else:
        print("[bundle] ⚠ 未提供 --wheels：包内 vendor/ 为空，仅可用于本机联调")

    _write_text(bundle / "start.sh", START_SH, executable=True)
    _write_text(bundle / "stop.sh", STOP_SH, executable=True)
    _write_text(bundle / "README.txt", README.replace("__PYTHON_TAG__", tag))
    _write_text(
        bundle / "bundle.json",
        json.dumps(
            {
                "schema": "cockpit-text-noise-bundle/1.0",
                "config": args.config,
                "model_dir": model_src.as_posix(),
                "models": copied,
                "models_self_contained": True,
                "onnx_external_data_inlined": True,
                "wheels": [w.name for w in wheels],
                "deploy_host": "<DEPLOY_HOST>",
                "deploy_os": "ubuntu22.04 / x86_64",
                "listen": "127.0.0.1:8001",
                "python_abi": f"{tag} (部署机实测 Python 3.11.11；按 python3 -V 调整)",
                "wheel_platform": "x86_64 / manylinux_2_17 + manylinux_2_27 + manylinux_2_28",
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
    )

    # 交付门禁：用 ONNX Runtime 真正加载一次 bundle 里的每个模型。
    # onnx.checker 通过 ≠ ORT 能加载；external data 缺失就是在这里被抓到的。
    if not args.no_verify_load:
        try:
            import onnxruntime as ort
        except ImportError:
            print("[bundle] ⚠ 打包机未安装 onnxruntime，跳过模型加载自检")
        else:
            model_files = sorted((bundle / "model").glob("*.onnx"))
            if not model_files:
                raise RuntimeError("bundle/model/ 下没有任何 .onnx")
            for model_file in model_files:
                ort.InferenceSession(
                    str(model_file), providers=["CPUExecutionProvider"]
                )
                print(f"[bundle] ORT 加载自检 OK: {model_file.name}")
    else:
        print("[bundle] ⚠ --no-verify-load：跳过 ORT 加载自检（不建议用于交付）")

    lines = []
    for path in sorted(bundle.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.sha256":
            lines.append(f"{_sha256(path)}  {path.relative_to(bundle).as_posix()}")
    _write_text(bundle / "MANIFEST.sha256", "\n".join(lines) + "\n")

    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix in (".gz", ".tgz"):
        with tarfile.open(out, "w:gz") as tar:
            tar.add(bundle, arcname=bundle.name)
        print(f"[bundle] ✅ 打包完成: {out} ({out.stat().st_size / 1e6:.1f} MB)")
    else:
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(bundle, out)
        print(f"[bundle] ✅ 目录已生成: {out}")
    shutil.rmtree(stage, ignore_errors=True)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="构建纯内网离线部署包")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--model-dir", default=None, help="覆盖模型目录（默认取 text_service.onnx_path）")
    p.add_argument("--wheels", default=None, help="预下载的 x86_64 wheel 目录")
    p.add_argument("--python-tag", default="cp311",
                   help="部署机 Python ABI 标签（默认 cp311 = 实测 Python 3.11.11）")
    p.add_argument("--no-verify-load", action="store_true",
                   help="跳过打包后的 ONNX Runtime 加载自检（不建议用于交付）")
    p.add_argument("--out", default="dist/text_noise_bundle.tar.gz")
    args = p.parse_args(argv)
    try:
        build(args)
    except Exception as exc:
        print(f"[bundle] 失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
