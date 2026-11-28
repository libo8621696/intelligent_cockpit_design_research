"""离线分离与物理对齐：用训练好的 MC-MixIT 权重为数据库中的每个片段解耦出三路分量。

流程（文档 §“自动化等效声级贡献度解耦与 JSON 回写”）：

1. 对每个混合片段 ``m`` 做一次前向，得到 3 路双通道估计；
2. 用 :mod:`noise_sep.physics` 的物理先验把置换对齐到
   ``(aerodynamic, engine, hvac)``；
3. 按能量守恒把该片段的总 LAeq 分解为
   ``leq_aerodynamic / leq_engine / leq_hvac``；
4. 抽取**紧凑合成器标签**（谱模板 + 时域调制，约 20 KB/片段）并可选保存
   分离波形与完整幅度谱包络。

输出 ``runs/separated/separated_database.json``：在原始数据库记录上追加
``leq_aerodynamic``、``leq_engine``、``leq_hvac`` 以及 ``label_path``。
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch
from torch.utils.data import DataLoader

from .audio import SAMPLE_RATE, write_wav
from .config import Config
from .dataset import MMomDataset, ParameterNormalizer
from .distributed import init_runtime, log
from .networks import MultichannelTDCN
from .physics import align_sources, summarize_tracks
from .stages import NUM_STAGES, STAGE_NAMES
from .synth import spectral_labels


def load_separator(checkpoint: str | Path, device: torch.device) -> MultichannelTDCN:
    ckpt = torch.load(checkpoint, map_location="cpu", weights_only=False)
    cfg = ckpt.get("config", {})
    mcfg = cfg.get("model", {})
    model = MultichannelTDCN(
        n_src=int(mcfg.get("n_src", 3)),
        in_chan=int(mcfg.get("in_chan", 2)),
        channels=int(mcfg.get("channels", 256)),
        bottleneck=int(mcfg.get("bottleneck", 128)),
        kernel_size=int(mcfg.get("kernel_size", 128)),
        stride=int(mcfg.get("stride", 64)),
        num_blocks=int(mcfg.get("num_blocks", 8)),
        num_repeats=int(mcfg.get("num_repeats", 4)),
        mixture_consistency=str(mcfg.get("mixture_consistency", "magsq")),
    )
    model.load_state_dict(ckpt["model"])
    model.to(device).eval()
    return model


def envelope(x: torch.Tensor, n_fft: int, hop_length: int) -> np.ndarray:
    """``[2, T]`` → 归一化幅度谱包络 ``[2, F, frames]``（float16 存储省一半空间）。"""
    window = torch.hann_window(n_fft, device=x.device)
    spec = torch.stft(x, n_fft=n_fft, hop_length=hop_length, window=window, return_complex=True)
    mag = spec.abs()
    scale = mag.amax(dim=(1, 2), keepdim=True) + 1e-9
    return (mag / scale).cpu().numpy().astype(np.float16)


def run_extraction(
    db_path: str | Path,
    checkpoint: str | Path,
    output_dir: str | Path,
    *,
    sample_rate: int = SAMPLE_RATE,
    n_fft: int = 2048,
    hop_length: int = 512,
    save_audio: bool = True,
    save_envelopes: bool = False,
    limit: int = 0,
    per_recording: int = 0,
) -> Dict[str, Any]:
    runtime = init_runtime()
    device = runtime.device
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = out_dir / "audio"
    label_dir = out_dir / "labels"
    label_dir.mkdir(exist_ok=True)
    if save_audio:
        audio_dir.mkdir(exist_ok=True)
    env_dir = out_dir / "envelopes"
    if save_envelopes:
        env_dir.mkdir(exist_ok=True)

    model = load_separator(checkpoint, device)
    norm_path = Path(checkpoint).parent / "normalizer.json"
    normalizer = ParameterNormalizer.load(norm_path) if norm_path.exists() else None
    dataset = MMomDataset(
        db_path,
        normalizer=normalizer,
        stage_grouped=True,
        random_second=False,
    )
    normalizer = dataset.normalizer
    normalizer.save(out_dir / "normalizer.json")
    if per_recording and per_recording > 0:
        # 每条录音只取前 N 段：既覆盖多个飞行阶段/录音，又让冒烟跑得完
        counts: Dict[str, int] = {}
        subset = []
        for rec in dataset.records:
            name = str(rec["recording"])
            if counts.get(name, 0) >= per_recording:
                continue
            counts[name] = counts.get(name, 0) + 1
            subset.append(rec)
        dataset = MMomDataset(
            db_path, records=subset, normalizer=normalizer,
            stage_grouped=True, random_second=False,
        )
    db_meta = dataset.meta
    duration_sec = float(db_meta.get("duration_sec", 5.0))
    time_frames = 1 + int(round(duration_sec * sample_rate)) // hop_length
    loader = DataLoader(dataset, batch_size=1, shuffle=False, num_workers=0)

    records: List[Dict[str, Any]] = []
    log(runtime, f"[分离] 开始处理 {len(dataset)} 条片段，设备 {device}")
    for b, batch in enumerate(loader):
        if limit and b >= limit:
            break
        m = batch["m1"].to(device)
        idx = int(batch["idx1"][0])
        meta = dataset.records[idx]
        with torch.no_grad():
            sources = model(m)  # [1,3,2,T]
        src = sources[0].cpu().numpy()
        aligned, scores, order = align_sources(src, sample_rate, return_scores=True)

        summary = summarize_tracks(aligned, sample_rate, float(meta["leq"]))
        rec = copy.deepcopy(meta)
        rec.update({
            "leq_aerodynamic": round(summary["leq_aerodynamic"], 2),
            "leq_engine": round(summary["leq_engine"], 2),
            "leq_hvac": round(summary["leq_hvac"], 2),
            "source_order": [int(o) for o in order],
            "alignment_scores": np.round(scores, 4).tolist(),
            "component_rms": [round(float(v), 6) for v in summary["rms"]],
            "component_features": summary["features"],
        })

        stem = f"{meta['recording']}_seg{int(meta['segment']):04d}"
        if save_audio:
            for name, track in zip(("aero", "engine", "hvac"), aligned):
                write_wav(audio_dir / f"{stem}_{name}.wav", track, sample_rate)
            rec["separated_audio"] = {
                name: str((audio_dir / f"{stem}_{name}.wav").relative_to(out_dir))
                for name in ("aero", "engine", "hvac")
            }

        # 紧凑标签：谱模板 + 时域调制 + 三路 Leq，训练时无需再读整张谱
        labels = spectral_labels(
            aligned, n_fft=n_fft, hop_length=hop_length, time_frames=time_frames
        )
        label_path = label_dir / f"{stem}.npz"
        np.savez_compressed(
            label_path,
            template=labels["template"],
            modulation=labels["modulation"],
            leq=np.array(
                [
                    summary["leq_aerodynamic"],
                    summary["leq_engine"],
                    summary["leq_hvac"],
                ],
                dtype=np.float32,
            ),
        )
        rec["label_path"] = str(label_path.relative_to(out_dir))

        if save_envelopes:
            env_path = env_dir / f"{stem}.npz"
            np.savez_compressed(
                env_path,
                aero=envelope(torch.from_numpy(aligned[0]), n_fft, hop_length),
                engine=envelope(torch.from_numpy(aligned[1]), n_fft, hop_length),
                hvac=envelope(torch.from_numpy(aligned[2]), n_fft, hop_length),
            )
            rec["envelope_path"] = str(env_path.relative_to(out_dir))
        records.append(rec)
        if (b + 1) % 100 == 0:
            log(runtime, f"  {b + 1}/{len(dataset)} …")

    payload = {
        "schema": "separated-database/1.1",
        "source_database": str(Path(db_path).name),
        "checkpoint": str(checkpoint),
        "sample_rate": sample_rate,
        "n_fft": n_fft,
        "hop_length": hop_length,
        "time_frames": time_frames,
        "feature_keys": db_meta.get("feature_keys"),
        "stage_names": list(STAGE_NAMES),
        "num_stages": NUM_STAGES,
        "source_names": ["aero", "engine", "hvac"],
        "records": records,
    }
    out_path = out_dir / "separated_database.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    leq = np.array([[r["leq_aerodynamic"], r["leq_engine"], r["leq_hvac"]] for r in records])
    log(runtime, f"[分离] 完成 {len(records)} 条；平均分量 Leq "
                 f"气动={leq[:, 0].mean():.1f} 发动机={leq[:, 1].mean():.1f} 环控={leq[:, 2].mean():.1f} dB(A)")
    log(runtime, f"[分离] 输出 {out_path}")
    return payload


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="MC-MixIT 离线分离与 Leq 回写")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--database", default=None)
    p.add_argument("--checkpoint", default=None)
    p.add_argument("--output-dir", default=None)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--per-recording", type=int, default=0,
                   help="每条录音只取前 N 段（覆盖多录音的快速验证）")
    p.add_argument("--no-audio", action="store_true")
    p.add_argument("--save-envelopes", action="store_true",
                   help="额外保存完整幅度谱包络（很大，默认只存紧凑标签）")
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    from .config import resolve

    cfg = Config.from_file(args.config)
    database = args.database or str(resolve(cfg["data.database"]))
    checkpoint = args.checkpoint or str(resolve(cfg["separate.checkpoint"]))
    output_dir = args.output_dir or str(resolve(cfg["separate.output_dir"]))
    run_extraction(
        database,
        checkpoint,
        output_dir,
        n_fft=int(cfg.get("synth.n_fft", 2048)),
        hop_length=int(cfg.get("synth.hop_length", 512)),
        save_audio=(not args.no_audio) and bool(cfg.get("separate.save_audio", True)),
        save_envelopes=args.save_envelopes,
        limit=args.limit or int(cfg.get("separate.limit", 0)),
        per_recording=args.per_recording
        or int(cfg.get("separate.per_recording", 0)),
    )


if __name__ == "__main__":
    main()
