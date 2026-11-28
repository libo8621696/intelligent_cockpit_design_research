#!/usr/bin/env python3
"""导出 ONNX 模型（静态图）+ 可选 INT8 动态量化。

两种模型可选（``--model``）：

* ``text``（默认，**推荐**）——「任务场景需求文字 → 噪声音频 + 频谱」单张图：

      输入：text_bytes [B,L] int64（UTF-8 字节，右侧补 0）、audio_seed [B] int64
      输出：audio [B,2,N]、spectrogram_db [B,F,T]、third_octave_db [B,31]、
            leq [B,3]、total_leq [B]、stage_probs [B,4]、params_norm [B,12]、
            params_abs [B,12]、stage_fused [B,4]、slot_values [B,12]、slot_mask [B,12]

* ``numeric`` —— 旧版参数化声学模型（需先在 Python 侧把文字解析成 12 维参数）：

      输入：flight_params [B,12]、flight_stage [B,4]
      输出：template [B,3,2,1025]、modulation [B,3,2,641]、leq [B,3]

* ``separation`` —— MC-MixIT 噪声分离模型本体（TDCN++，训练产物 best.pt）：

      输入：mixture [1,2,327680]（5 s / 65536 Hz 双麦混合波形）
      输出：sources [1,3,2,327680]（气动 / 发动机 / 环控，三路之和 = 输入）

用法::

    # 文本模型：FP32 + INT8（默认）
    python scripts/export_onnx.py --model text --config configs/default.yaml --quantize

    # 只导出 FP32
    python scripts/export_onnx.py --model text --config configs/default.yaml --no-quantize

    # 数值模型
    python scripts/export_onnx.py --model numeric --config configs/default.yaml --quantize

    # 噪声分离模型本体（MC-MixIT / TDCN++）
    python scripts/export_onnx.py --model separation --config configs/default.yaml --quantize

    # 指定路径
    python scripts/export_onnx.py --model text \
        --checkpoint runs/text_synth/best.pt \
        --onnx runs/text_synth/text_noise_synthesizer.onnx \
        --quantize --quantized-onnx runs/text_synth/text_noise_synthesizer.int8.onnx
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from noise_sep.config import Config, resolve  # noqa: E402
from noise_sep.infer import (  # noqa: E402
    export_onnx,
    export_separation_onnx,
    export_text_model_onnx,
    quantize_onnx,
    quantize_text_model_torch,
    text_quantization_exclusions,
)


def _size_mb(path: Path) -> str:
    return f"{path.stat().st_size / 1e6:.2f} MB"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="导出噪声模型 ONNX / INT8")
    p.add_argument("--model", default="text", choices=("text", "numeric", "separation"),
                   help="text = 文字→音频+频谱单图（默认）；numeric = 旧版 12 维参数模型；"
                        "separation = MC-MixIT 噪声分离模型本体")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--checkpoint", default=None)
    p.add_argument("--onnx", default=None)
    p.add_argument("--quantized-onnx", default=None)
    p.add_argument("--metadata", default=None, help="元数据 JSON 输出路径")
    p.add_argument("--quantize", dest="quantize", action="store_true", default=True,
                   help="导出后生成动态 INT8 量化模型（默认开启）")
    p.add_argument("--no-quantize", dest="quantize", action="store_false")
    p.add_argument("--torch-quantize", action="store_true",
                   help="文本模型额外生成 PyTorch 动态 INT8（*.int8.pt，无需 onnxruntime）")
    p.add_argument("--opset", type=int, default=17)
    p.add_argument("--seq-len", type=int, default=None,
                   help="文本模型固定输入长度（默认取 checkpoint 的 text_max_len=192）")
    p.add_argument("--length", type=int, default=None,
                   help="分离模型固定波形长度（默认 5 s × 65536 Hz = 327680）")
    args = p.parse_args(argv)

    cfg = Config.from_file(args.config)

    if args.model == "text":
        prefix = "text_synth"
        checkpoint = args.checkpoint or resolve(
            cfg.get("text_synth.checkpoint", "runs/text_synth/best.pt")
        )
        output = args.onnx or resolve(
            cfg.get("text_service.onnx_path", "runs/text_synth/text_noise_synthesizer.onnx")
        )
        quantized = args.quantized_onnx or resolve(
            cfg.get("text_service.quantized_onnx_path",
                    "runs/text_synth/text_noise_synthesizer.int8.onnx")
        )
        metadata = args.metadata or resolve(
            cfg.get("text_service.metadata", "runs/text_synth/text_model_metadata.json")
        )
    elif args.model == "separation":
        prefix = "separation"
        checkpoint = args.checkpoint or resolve(
            cfg.get("separate.checkpoint", "runs/separation/best.pt")
        )
        output = args.onnx or resolve(
            cfg.get("separate.onnx_path", "runs/separation/noise_separator.onnx")
        )
        quantized = args.quantized_onnx or resolve(
            cfg.get("separate.quantized_onnx_path",
                    "runs/separation/noise_separator.int8.onnx")
        )
        metadata = args.metadata or Path(output).parent / "separation_metadata.json"
    else:
        prefix = "synth"
        checkpoint = args.checkpoint or resolve(
            cfg.get("synth.checkpoint", "runs/synth/best.pt")
        )
        output = args.onnx or resolve(
            cfg.get("synth.onnx_path", "runs/synth/noise_synthesizer.onnx")
        )
        quantized = args.quantized_onnx or resolve(
            cfg.get("synth.quantized_onnx_path", "runs/synth/noise_synthesizer.int8.onnx")
        )
        metadata = args.metadata or None

    if not Path(checkpoint).is_file():
        print(
            f"找不到 {prefix} checkpoint: {checkpoint}\n"
            + (
                "请先训练文本模型：python -m noise_sep.train_text --config ..."
                if args.model == "text"
                else "请先训练噪声分离模型：python -m noise_sep.train_separation --config ..."
                if args.model == "separation"
                else "请先训练声学合成器：python -m noise_sep.train_synth --config ..."
            ),
            file=sys.stderr,
        )
        return 2

    # PyTorch 量化只依赖 torch，可先于 ONNX 导出完成
    if args.model == "text" and args.torch_quantize:
        try:
            qpt = quantize_text_model_torch(checkpoint)
            print(f"✅ 已导出 PyTorch INT8 {qpt}（{_size_mb(qpt)}）")
        except Exception as exc:
            print(f"⚠ PyTorch INT8 量化失败: {exc}", file=sys.stderr)

    try:
        if args.model == "text":
            path = export_text_model_onnx(
                checkpoint, output, opset=args.opset, metadata_path=metadata,
                seq_len=args.seq_len,
            )
        elif args.model == "separation":
            path = export_separation_onnx(
                checkpoint, output, opset=args.opset,
                length=args.length or 327680,
                sample_rate=int(cfg.get("synth.sample_rate", 65536)),
                wave_scale=float(cfg.get("data.wave_scale", 0.5)),
            )
        else:
            path = export_onnx(checkpoint, output, opset=args.opset)
    except Exception as exc:
        print(f"ONNX 导出失败: {exc}", file=sys.stderr)
        return 1
    print(f"✅ 已导出 FP32 {path}（{_size_mb(Path(path))}）")
    # 量化排除节点的收集属于「可选优化」，任何失败都不能让已成功导出的
    # FP32 模型被误判为导出失败（旧版把它们放在同一个 try 里，量化分析抛错
    # 时脚本会打印「ONNX 导出失败」并返回非零退出码）。
    exclude = ()
    if args.model == "text":
        try:
            exclude = text_quantization_exclusions(path)
        except Exception as exc:  # pragma: no cover - 取决于 onnx 版本
            print(f"⚠ 量化排除节点分析失败（FP32 模型不受影响）: {exc}", file=sys.stderr)
    meta_path = Path(metadata) if metadata else Path(path).parent / "synth_metadata.json"
    print(f"   元数据: {meta_path}")

    if args.quantize:
        try:
            qpath = quantize_onnx(path, quantized, exclude_nodes=exclude)
        except Exception as exc:
            print(f"⚠ ONNX INT8 量化跳过: {exc}", file=sys.stderr)
            if args.model == "text" and not args.torch_quantize:
                print(
                    "   提示：离线环境可加 `--torch-quantize` 生成 *.int8.pt"
                    "（只依赖 torch，引擎会自动优先加载）。",
                    file=sys.stderr,
                )
            return 0
        print(f"✅ 已导出 ONNX INT8 {qpath}（{_size_mb(Path(qpath))}）")
        if exclude:
            print(f"   量化排除节点 {len(exclude)} 个（Gather/Conv/大 MatMul）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
