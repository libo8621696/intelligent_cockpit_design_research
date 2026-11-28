"""轻量化减法合成器训练入口。

输入 16 维（12 维飞行参数 + 4 维阶段 One-Hot），输出：

* ``template`` ``[B,3,2,F]`` —— 三路声源在双通道下的归一化谱模板；
* ``modulation`` ``[B,3,2,T]`` —— 5 s 内能量起伏；
* ``leq`` ``[B,3]`` —— 三路 LAeq（dB(A)）。

训练标签来自 MC-MixIT 分离结果（:mod:`noise_sep.extract`），因此整条链路
仍然不需要任何纯净源 ground truth。

用法::

    # 1) 先从分离结果构建紧凑标签库（若 extract 已生成 labels/ 可直接跳过）
    python -m noise_sep.train_synth --build-labels

    # 2) 单卡 / CPU 训练
    python -m noise_sep.train_synth --config configs/default.yaml

    # 3) 4×L20 DDP（V100 环境改为 --nproc_per_node=2）
    torchrun --nproc_per_node=4 -m noise_sep.train_synth --config configs/default.yaml

    # 4) 30 秒冒烟
    python -m noise_sep.train_synth --smoke --max-steps 2
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

import torch
from torch.utils.data import DataLoader
from torch.utils.data.distributed import DistributedSampler

from .config import Config, resolve
from .database import FEATURE_KEYS
from .dataset import ParameterNormalizer
from .distributed import (
    cleanup,
    cpu_state_dict,
    init_runtime,
    log,
    reduce_mean,
    unwrap,
    wrap_model,
)
from .losses import SynthesizerLoss
from .networks import LightweightNoiseSynthesizer
from .stages import NUM_STAGES, STAGE_NAMES
from .synth import (
    SynthesizerDataset,
    build_synth_database,
    normalizer_from_records,
    split_synth_records,
)

CALIBRATION_OFFSET_DB = 112.82


def _move(batch: Dict[str, Any], device: torch.device) -> Dict[str, Any]:
    return {k: v.to(device, non_blocking=True) for k, v in batch.items()}


def _build_model(cfg: Config) -> LightweightNoiseSynthesizer:
    return LightweightNoiseSynthesizer(
        param_dim=12,
        num_stages=int(cfg.get("model.num_stages", NUM_STAGES)),
        n_fft=int(cfg.get("synth.n_fft", 2048)),
        time_frames=int(cfg.get("synth.time_frames", 641)),
        hidden=tuple(cfg.get("synth.hidden", [256, 512, 1024])),
        rank=int(cfg.get("synth.rank", 32)),
        time_rank=int(cfg.get("synth.time_rank", 8)),
    )


def _prepare_database(cfg: Config, args: argparse.Namespace, runtime) -> Path:
    """返回紧凑合成器数据库路径；必要时从分离结果现场构建。"""
    separated = Path(args.separated_database or resolve(cfg["synth.separated_database"]))
    synth_db = Path(
        args.synth_database
        or resolve(cfg["synth.separated_database"]).with_name("synth_database.json")
    )
    if args.build_labels or not synth_db.exists():
        if not separated.exists():
            raise FileNotFoundError(
                f"找不到分离结果 {separated}；请先运行 "
                "`python -m noise_sep.extract --config configs/default.yaml`"
            )
        log(runtime, f"[标签] 从 {separated} 构建 {synth_db}")
        build_synth_database(separated, synth_db, limit=args.limit)
    return synth_db


def _load_normalizer(cfg: Config, records) -> ParameterNormalizer:
    path = resolve(cfg.get("synth.normalizer", "runs/separation/normalizer.json"))
    if path.exists():
        return ParameterNormalizer.load(path)
    return normalizer_from_records(records)


def _loader(dataset, batch_size: int, runtime, shuffle: bool, num_workers: int):
    sampler = None
    if runtime.distributed:
        sampler = DistributedSampler(
            dataset, num_replicas=runtime.world_size, rank=runtime.rank, shuffle=shuffle
        )
    kw = dict(
        dataset=dataset,
        batch_size=batch_size,
        num_workers=max(0, num_workers),
        pin_memory=runtime.device.type != "cpu",
        drop_last=shuffle and runtime.distributed,
    )
    if num_workers > 0:
        # 同 train_separation：每 epoch 重新 fork，让 set_epoch 生效
        kw.update(prefetch_factor=2)
        ctx = os.environ.get("NOISE_SEP_DATALOADER_CTX", "").strip().lower()
        if ctx in ("fork", "forkserver", "spawn"):
            kw["multiprocessing_context"] = ctx
    if sampler is not None:
        kw["sampler"] = sampler
    else:
        kw["shuffle"] = shuffle
    return DataLoader(**kw), sampler


def _evaluate(model, loader, criterion, device, max_steps: int = 0) -> Dict[str, float]:
    model.eval()
    totals: Dict[str, float] = {"loss": 0.0, "template": 0.0, "modulation": 0.0, "leq": 0.0}
    n = 0
    with torch.no_grad():
        for batch in loader:
            batch = _move(batch, device)
            pred = model(batch["params"], batch["stage"])
            loss, parts = criterion(pred, batch)
            totals["loss"] += float(loss)
            for key in ("template", "modulation", "leq"):
                totals[key] += parts[key]
            n += 1
            if max_steps and n >= max_steps:
                break
    model.train()
    if n == 0:
        return {k: math.nan for k in totals}
    return {k: v / n for k, v in totals.items()}


def run(args: argparse.Namespace, override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = Config.from_file(args.config)
    if override:
        cfg = cfg.merged(Config(override))
    seed = int(cfg.get("train.seed", 0))
    torch.manual_seed(seed)

    runtime = init_runtime()
    synth_db = _prepare_database(cfg, args, runtime)
    with synth_db.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if args.limit:
        payload["records"] = payload["records"][: args.limit]
        payload["num_records"] = len(payload["records"])

    split = split_synth_records(
        payload, val_fraction=float(cfg.get("synth.val_fraction", 0.1)), seed=seed
    )
    normalizer = _load_normalizer(cfg, split.train_records)

    common = dict(
        synth_json=synth_db,
        normalizer=normalizer,
        n_fft=int(cfg.get("synth.n_fft", 2048)),
        time_frames=int(cfg.get("synth.time_frames", 641)),
    )
    train_set = SynthesizerDataset(
        records=split.train_records, augment=True, seed=seed, **common
    )
    val_set = SynthesizerDataset(
        records=split.val_records, augment=False, seed=seed, **common
    )

    num_workers = int(cfg.get("synth.num_workers", 4))
    train_loader, sampler = _loader(
        train_set, int(cfg.get("synth.batch_size", 32)), runtime, True, num_workers
    )
    val_loader, _ = _loader(
        val_set, int(cfg.get("synth.batch_size", 32)), runtime, False, max(0, num_workers // 2)
    )

    model = wrap_model(_build_model(cfg), runtime)
    criterion = SynthesizerLoss(
        w_template=float(cfg.get("synth.w_template", 1.0)),
        w_mod=float(cfg.get("synth.w_modulation", 0.5)),
        w_leq=float(cfg.get("synth.w_leq", 1.0)),
    ).to(runtime.device)

    lr = float(cfg.get("synth.lr", 1e-3))
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=lr,
        weight_decay=float(cfg.get("synth.weight_decay", 1e-4)),
    )
    epochs = int(cfg.get("synth.epochs", 60))
    steps_per_epoch = max(
        1, math.ceil(len(train_loader) / max(1, int(cfg.get("train.grad_accum", 1))))
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=max(1, epochs * steps_per_epoch), eta_min=lr * 0.01
    )
    grad_clip = float(cfg.get("train.grad_clip", 5.0))

    out_dir = Path(args.output_dir) if args.output_dir else resolve(
        cfg.get("synth.checkpoint", "runs/synth/best.pt")
    ).parent
    metadata = {
        "schema": "noise-synth-model/1.0",
        "feature_keys": payload.get("feature_keys", FEATURE_KEYS),
        "stage_names": list(STAGE_NAMES),
        "num_stages": NUM_STAGES,
        "source_names": ["aero", "engine", "hvac"],
        "sample_rate": int(cfg.get("synth.sample_rate", 65536)),
        "n_fft": int(cfg.get("synth.n_fft", 2048)),
        "hop_length": int(cfg.get("synth.hop_length", 512)),
        "time_frames": int(cfg.get("synth.time_frames", 641)),
        "hidden": list(cfg.get("synth.hidden", [256, 512, 1024])),
        "rank": int(cfg.get("synth.rank", 32)),
        "time_rank": int(cfg.get("synth.time_rank", 8)),
        "calibration_offset_db": CALIBRATION_OFFSET_DB,
        "wave_scale": float(cfg.get("data.wave_scale", 0.5)),
        "normalizer": normalizer.to_dict(),
    }
    if runtime.is_main:
        out_dir.mkdir(parents=True, exist_ok=True)
        normalizer.save(out_dir / "normalizer.json")
        with (out_dir / "synth_metadata.json").open("w", encoding="utf-8") as fh:
            json.dump(metadata, fh, ensure_ascii=False, indent=2)
        with (out_dir / "train_synth_config.json").open("w", encoding="utf-8") as fh:
            json.dump(cfg.to_dict(), fh, ensure_ascii=False, indent=2)
        log(
            runtime,
            f"[数据] 合成器训练 {len(train_set)} 条 / 验证 {len(val_set)} 条；"
            f"设备 {runtime.device}，world_size={runtime.world_size}，"
            f"模型 {unwrap(model).count_parameters()/1e6:.2f} M 参数 "
            f"({unwrap(model).size_mb():.1f} MB)",
        )

    best = math.inf
    history = []
    start = time.time()
    for epoch in range(epochs):
        if sampler is not None:
            sampler.set_epoch(epoch)
        train_set.set_epoch(epoch)
        model.train()
        running = {"loss": 0.0, "template": 0.0, "modulation": 0.0, "leq": 0.0}
        n_batches = 0
        for i, batch in enumerate(train_loader):
            batch = _move(batch, runtime.device)
            optimizer.zero_grad(set_to_none=True)
            pred = model(batch["params"], batch["stage"])
            loss, parts = criterion(pred, batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), grad_clip)
            optimizer.step()
            scheduler.step()
            running["loss"] += float(loss.detach())
            for key in ("template", "modulation", "leq"):
                running[key] += parts[key]
            n_batches += 1
            if args.max_steps and n_batches >= args.max_steps:
                break
            if runtime.is_main and n_batches % int(cfg.get("train.log_every", 20)) == 0:
                log(
                    runtime,
                    f"epoch {epoch} step {i+1}/{len(train_loader)} "
                    f"loss={running['loss']/n_batches:.5f} "
                    f"template={running['template']/n_batches:.4f} "
                    f"leq={running['leq']/n_batches:.4f} "
                    f"lr={scheduler.get_last_lr()[0]:.2e}",
                )

        metrics = _evaluate(
            model, val_loader, criterion, runtime.device, max_steps=args.max_val_steps
        )
        if runtime.distributed:
            metrics["loss"] = float(
                reduce_mean(torch.tensor([metrics["loss"]], device=runtime.device), runtime)
            )
        history.append(
            {"epoch": epoch, **metrics, "train_loss": running["loss"] / max(1, n_batches)}
        )
        log(runtime, f"[验证] epoch {epoch}: " + " ".join(f"{k}={v:.5f}" for k, v in metrics.items()))

        if runtime.is_main:
            state = cpu_state_dict(model)
            torch.save(
                {
                    "model": state,
                    "config": cfg.to_dict(),
                    "metadata": metadata,
                    "epoch": epoch,
                    "metrics": metrics,
                },
                out_dir / "last.pt",
            )
            if metrics["loss"] < best:
                best = metrics["loss"]
                torch.save(
                    {
                        "model": state,
                        "config": cfg.to_dict(),
                        "metadata": metadata,
                        "epoch": epoch,
                        "metrics": metrics,
                    },
                    out_dir / "best.pt",
                )
                log(runtime, f"  ↑ 最优合成器已保存（val={best:.5f}）")
            with (out_dir / "history.json").open("w", encoding="utf-8") as fh:
                json.dump(history, fh, ensure_ascii=False, indent=2)
        if args.smoke:
            break

    elapsed = time.time() - start
    if runtime.is_main:
        log(runtime, f"[完成] 用时 {elapsed/60:.1f} min，最优验证损失 {best:.5f}，输出 {out_dir}")
    cleanup()
    return {"best_val_loss": best, "history": history, "out_dir": str(out_dir)}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="轻量化噪声幅度谱合成器训练")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--synth-database", default=None, help="紧凑合成器数据库（默认 runs/separated/synth_database.json）")
    p.add_argument("--separated-database", default=None, help="分离结果 separated_database.json")
    p.add_argument("--output-dir", default=None)
    p.add_argument("--build-labels", action="store_true", help="从分离结果重建紧凑标签库")
    p.add_argument("--limit", type=int, default=0, help="只用前 N 条（调试）")
    p.add_argument("--epochs", type=int, default=None)
    p.add_argument("--batch-size", type=int, default=None)
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--num-workers", type=int, default=None)
    p.add_argument("--max-steps", type=int, default=0)
    p.add_argument("--max-val-steps", type=int, default=0)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--local-rank", "--local_rank", type=int, default=-1,
                   help="torchrun 注入（脚本实际读取 LOCAL_RANK 环境变量）")
    return p


def main(argv=None) -> None:
    args, unknown = build_parser().parse_known_args(argv)
    if unknown:
        print(f"[warn] 忽略未知启动参数: {unknown}", flush=True)
    override: Dict[str, Any] = {}
    if args.epochs is not None:
        override["synth.epochs"] = args.epochs
    if args.batch_size is not None:
        override["synth.batch_size"] = args.batch_size
    if args.lr is not None:
        override["synth.lr"] = args.lr
    if args.num_workers is not None:
        override["synth.num_workers"] = args.num_workers
    run(args, override or None)


if __name__ == "__main__":
    main()
