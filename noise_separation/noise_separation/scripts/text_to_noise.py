#!/usr/bin/env python3
"""任务场景需求文字 → 噪声音频 + 频谱：命令行工具（无需 Web 依赖）。

这是「基于需求文本的噪声生成」最轻量的使用方式：只依赖
``numpy / scipy / torch / pillow``，有 ``onnxruntime`` 时自动改用静态图。

示例::

    python scripts/text_to_noise.py \
        --text "现在在18000英尺高度，开始大推力爬升，俯仰角为5度，修正空速250节" \
        --out-dir runs/text_demo --stem climb_18000ft

产物（``--out-dir`` 下）::

    <stem>.wav                  24 bit / 65.536 kHz / 双通道 / 5 s
    <stem>_spectrogram.png      实测声谱图
    <stem>_third_octave.png     实测 A 计权 1/3 倍频程谱
    <stem>_spectrum.npz         frequencies / times / spectrogram_db / third_octave_db
    <stem>.json                 融合后参数、三路 Leq、阶段、文字解析字段、耗时

退出码：0 成功；1 引擎不可用；2 参数/输入错误。
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from noise_sep.audio import write_wav  # noqa: E402
from noise_sep.config import Config, resolve  # noqa: E402
from noise_sep.database import FEATURE_KEYS  # noqa: E402
from noise_sep.infer import load_text_engine  # noqa: E402
from noise_sep.stages import STAGE_NAMES  # noqa: E402


def _result_payload(result, sample_rate: int, engine: str, text: str) -> dict:
    spectra = result.measured_spectra(sample_rate)
    return {
        "text": text,
        "engine": engine,
        "sample_rate": sample_rate,
        "duration_sec": float(result.audio.shape[-1]) / float(sample_rate),
        "channels": int(result.audio.shape[0]),
        "bits_per_sample": 24,
        "stage": STAGE_NAMES[result.stage_idx],
        "stage_probs": [float(v) for v in np.asarray(result.stage_probs).reshape(-1)],
        "stage_fused": (
            None if result.stage_fused is None
            else [float(v) for v in np.asarray(result.stage_fused).reshape(-1)]
        ),
        "leq": {
            "aero": float(result.leq[0]),
            "engine": float(result.leq[1]),
            "hvac": float(result.leq[2]),
            "total": float(result.total_leq),
        },
        "params": {
            key: float(value)
            for key, value in zip(FEATURE_KEYS, np.asarray(result.params_abs).reshape(-1))
        },
        "stated_by_text": result.stated_features(),
        "third_octave_centers": [float(v) for v in spectra.third_octave_centers],
        "third_octave_db": [float(v) for v in spectra.third_octave_db],
        "elapsed_ms": float(result.elapsed_ms),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="任务场景需求文字 → 噪声 WAV + 频谱图")
    p.add_argument("--text", default=None, help="任务场景需求文字（中文）")
    p.add_argument("--text-file", default=None, help="从 UTF-8 文本文件读取需求")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--out-dir", default="runs/text_demo")
    p.add_argument("--stem", default=None, help="输出文件名主干（默认 text_<时间戳>）")
    p.add_argument("--duration", type=float, default=None,
                   help="输出时长（秒）；图内固定渲染 5 s，更长时循环拼接 + 淡入淡出")
    p.add_argument("--seed", type=int, default=None, help="相位纹理种子（同种子完全可复现）")
    p.add_argument("--no-images", action="store_true", help="只输出 wav/npz/json")
    p.add_argument("--engine", default="auto", choices=("auto", "onnx", "torch"))
    args = p.parse_args(argv)

    text = args.text
    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8")
    if not text or not str(text).strip():
        print("需要 --text 或 --text-file（非空）", file=sys.stderr)
        return 2
    text = unicodedata.normalize("NFKC", str(text)).strip()

    cfg = Config.from_file(args.config)
    try:
        engine = load_text_engine(
            cfg,
            prefer_onnx=args.engine != "torch",
            prefer_quantized=bool(cfg.get("text_service.prefer_quantized", True)),
        )
    except Exception as exc:
        print(f"文本模型引擎加载失败: {exc}", file=sys.stderr)
        return 1
    if args.engine == "onnx" and not type(engine).__name__.startswith("TextOnnx"):
        print(
            "⚠ 未找到可用的文本 ONNX 模型，已回退 PyTorch 引擎"
            f"（{type(engine).__name__}）——先执行 scripts/export_onnx.py --model text",
            file=sys.stderr,
        )

    seed = args.seed if args.seed is not None else cfg.get("text_service.default_seed")
    result = engine.synthesize(text, seed=seed, duration_sec=args.duration)
    sample_rate = int(engine.metadata.get("sample_rate", 65536))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.stem or "text_noise"
    wav_path = out_dir / f"{stem}.wav"
    write_wav(wav_path, result.audio, sample_rate)

    spectra = result.measured_spectra(sample_rate)
    np.savez(
        out_dir / f"{stem}_spectrum.npz",
        frequencies=spectra.frequencies,
        times=spectra.times,
        spectrogram_db=spectra.spectrogram_db.astype(np.float32),
        third_octave_centers=spectra.third_octave_centers,
        third_octave_db=spectra.third_octave_db.astype(np.float32),
    )
    if not args.no_images:
        spec_png, third_png = result.spectrum_pngs(sample_rate)
        (out_dir / f"{stem}_spectrogram.png").write_bytes(spec_png)
        (out_dir / f"{stem}_third_octave.png").write_bytes(third_png)

    payload = _result_payload(result, sample_rate, type(engine).__name__, text)
    (out_dir / f"{stem}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"已生成 {wav_path}  {payload['duration_sec']:.2f} s  {sample_rate} Hz / 24 bit / 2 ch\n"
        f"  阶段 {payload['stage']}  分量 Leq="
        f"{[round(float(v), 2) for v in np.asarray(result.leq).reshape(-1)]} dB(A)  "
        f"混合 Leq={result.total_leq:.2f} dB(A)  用时 {result.elapsed_ms:.1f} ms"
    )
    if payload["stated_by_text"]:
        print("  文字明确给出的字段: " + ", ".join(
            f"{k}={v:g}" for k, v in payload["stated_by_text"].items()
        ))
    print(f"  频谱 / 参数: {out_dir / (stem + '_spectrum.npz')} 、{out_dir / (stem + '.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
