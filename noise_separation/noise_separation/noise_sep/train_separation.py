"""MC-MixIT 自监督分离训练入口。

用法::

    # 4×L20（Ubuntu 22.04）
    torchrun --nproc_per_node=4 -m noise_sep.train_separation \
        --database data/noise_database.json --config configs/default.yaml --batch-size 2

    # 2×V100（Ubuntu 18.04）
    torchrun --nproc_per_node=2 -m noise_sep.train_separation \
        --database data/noise_database.json --config configs/default.yaml --batch-size 2

    # 单卡 / CPU 冒烟
    python -m noise_sep.train_separation --config configs/default.yaml --smoke

训练只依赖 ``m1 + m2`` 与两组采样到的混合；不需要任何纯净源标签。每个
epoch 末在验证录音上计算树损失，并保存最优权重与参数归一化统计量。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path
from typing import Any, Dict

import torch
from torch.utils.data import DataLoader
from torch.utils.data.distributed import DistributedSampler

from .config import Config, resolve
from .dataset import DEFAULT_WAVE_SCALE, make_datasets
from .distributed import (
    cleanup,
    cpu_state_dict,
    init_runtime,
    log,
    reduce_mean,
    wrap_model,
)
from .losses import MCMixITLoss
from .networks import MultichannelTDCN


def _build_datasets(cfg: Config, db_path: Path, val_fraction: float, seed: int):
    """构建训练/验证集（按录音切分，两侧记录互不重叠）。

    归一化器只在训练录音上拟合。使用 :func:`make_datasets` 让训练/验证各自
    持有自己的记录池，避免旧实现「两侧共享全库配对池」造成的验证录音泄漏。
    """
    return make_datasets(
        db_path,
        val_fraction=val_fraction,
        seed=seed,
        stage_grouped=bool(cfg.get("data.stage_grouped", True)),
        wave_scale=float(cfg.get("data.wave_scale", DEFAULT_WAVE_SCALE)),
    )


def _loader(dataset, batch_size: int, runtime, shuffle: bool, num_workers: int = 2):
    """构建 DataLoader。

    WAV 解码 + 重采样是 CPU 密集型（每片段约 0.2 s），必须开启多 worker，
    否则 L20/V100 会长期空转。注意这里**不启用** ``persistent_workers``：
    每 epoch 需要重新 fork，才能把 ``set_epoch`` 的新随机种子带进 worker。
    """
    sampler = None
    if runtime.distributed:
        sampler = DistributedSampler(dataset, num_replicas=runtime.world_size, rank=runtime.rank, shuffle=shuffle)
    kw = dict(
        dataset=dataset,
        batch_size=batch_size,
        num_workers=max(0, num_workers),
        pin_memory=runtime.device.type != "cpu",
        drop_last=shuffle and runtime.distributed,
    )
    if num_workers > 0:
        # 不启用 persistent_workers：每个 epoch 需要重新 fork，让 worker 内的
        # dataset 副本拿到 set_epoch() 的新随机种子；否则 m2 配对会在所有
        # epoch 重复同一序列（MixIT 的负样本多样性直接受损）。
        kw.update(prefetch_factor=2)
        # CUDA 已在 init_runtime() 里初始化；worker 内同时 import torch 与
        # scipy.signal.resample_poly（BLAS/OpenMP）。若 conda 环境存在两套
        # OpenMP 运行时，fork 出来的子进程会直接 C++ abort(SIGABRT)。
        # 保持默认 fork（行为不变），但允许现场切 forkserver/spawn 排查：
        #   NOISE_SEP_DATALOADER_CTX=forkserver  或先设 WORKERS=0
        ctx = os.environ.get("NOISE_SEP_DATALOADER_CTX", "").strip().lower()
        if ctx in ("fork", "forkserver", "spawn"):
            kw["multiprocessing_context"] = ctx
    if sampler is not None:
        kw["sampler"] = sampler
    else:
        kw["shuffle"] = shuffle
    return DataLoader(**kw), sampler


def _move(batch: Dict[str, Any], device: torch.device) -> Dict[str, Any]:
    return {k: v.to(device, non_blocking=True) if torch.is_tensor(v) else v for k, v in batch.items()}


def _make_grad_scaler(enabled: bool):
    """兼容 torch 1.13（Ubuntu 18.04 / V100 常见）与 torch 2.x 的 GradScaler。"""
    try:
        return torch.amp.GradScaler("cuda", enabled=enabled)
    except (AttributeError, TypeError):  # pragma: no cover - 旧版本 torch
        return torch.cuda.amp.GradScaler(enabled=enabled)


def _make_autocast(enabled: bool):
    """返回可调用的 autocast 上下文工厂（兼容新旧 torch）。"""
    from contextlib import nullcontext

    if not enabled:
        return nullcontext
    if hasattr(torch, "autocast"):
        return lambda: torch.autocast(device_type="cuda", dtype=torch.float16)
    return torch.cuda.amp.autocast  # pragma: no cover - torch < 1.10


def _evaluate(model, loader, criterion, device, max_steps: int = 0) -> Dict[str, float]:
    model.eval()
    totals = {"loss": 0.0, "time": 0.0, "spatial": 0.0, "snr": 0.0}
    n = 0
    with torch.no_grad():
        for batch in loader:
            batch = _move(batch, device)
            estimates = model(batch["mom"])
            loss, parts = criterion(estimates, torch.stack([batch["m1"], batch["m2"]], dim=1), return_components=True)
            totals["loss"] += float(loss)
            totals["time"] += parts["time"]
            totals["spatial"] += parts["spatial"]
            totals["snr"] += parts["snr"]
            n += 1
            if max_steps and n >= max_steps:
                break
    model.train()
    if n == 0:
        return {k: math.nan for k in totals}
    return {k: v / n for k, v in totals.items()}


def run(args: argparse.Namespace, cfg_override: Dict[str, Any] | None = None) -> Dict[str, Any]:
    cfg = Config.from_file(args.config)
    if cfg_override:
        cfg = cfg.merged(Config(cfg_override))
    seed = int(cfg.get("train.seed", 0))
    torch.manual_seed(seed)

    runtime = init_runtime()
    db_path = resolve(args.database)
    train_set, val_set, norm, full = _build_datasets(
        cfg, db_path, float(cfg.get("train.val_fraction", 0.1)), seed
    )
    num_workers = int(cfg.get("data.num_workers", cfg.get("train.num_workers", 2)))
    train_loader, sampler = _loader(
        train_set, int(cfg.get("train.batch_size", 2)), runtime,
        shuffle=True, num_workers=num_workers,
    )
    val_loader, _ = _loader(
        val_set, int(cfg.get("train.val_batch_size", 1)), runtime,
        shuffle=False, num_workers=max(0, num_workers // 2),
    )

    model = MultichannelTDCN(
        n_src=int(cfg.get("model.n_src", 3)),
        in_chan=int(cfg.get("model.in_chan", 2)),
        channels=int(cfg.get("model.channels", 256)),
        bottleneck=int(cfg.get("model.bottleneck", 128)),
        kernel_size=int(cfg.get("model.kernel_size", 128)),
        stride=int(cfg.get("model.stride", 64)),
        num_blocks=int(cfg.get("model.num_blocks", 8)),
        num_repeats=int(cfg.get("model.num_repeats", 4)),
        mixture_consistency=str(cfg.get("model.mixture_consistency", "magsq")),
    )
    model = wrap_model(model, runtime)

    criterion = MCMixITLoss(
        n_src=int(cfg.get("model.n_src", 3)),
        n_mix=2,
        lambda_time=float(cfg.get("loss.lambda_time", 1.0)),
        lambda_spatial=float(cfg.get("loss.lambda_spatial", 0.2)),
        lambda_snr=float(cfg.get("loss.lambda_snr", 1.0)),
        lambda_div=float(cfg.get("loss.lambda_div", 0.05)),
        n_fft=int(cfg.get("loss.n_fft", 2048)),
        hop_length=int(cfg.get("loss.hop_length", 512)),
    ).to(runtime.device)

    lr = float(cfg.get("train.lr", 1e-3))
    weight_decay = float(cfg.get("train.weight_decay", 1e-5))
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.Adam(params, lr=lr, weight_decay=weight_decay)
    epochs = int(cfg.get("train.epochs", 30))
    steps_per_epoch = math.ceil(len(train_loader) / max(1, int(cfg.get("train.grad_accum", 1))))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=max(1, epochs * steps_per_epoch), eta_min=lr * 0.01
    )
    grad_clip = float(cfg.get("train.grad_clip", 5.0))
    grad_accum = int(cfg.get("train.grad_accum", 1))
    # AMP 仅在 CUDA（L20 / V100）上开启；V100 用 fp16 即可，无需 bf16。
    amp = bool(cfg.get("train.amp", False)) and runtime.device.type == "cuda"
    scaler = _make_grad_scaler(amp)
    autocast_ctx = _make_autocast(amp)

    out_dir = Path(args.output_dir) if args.output_dir else resolve(
        cfg.get("separate.checkpoint", "runs/separation/best.pt")
    ).parent
    if runtime.is_main:
        out_dir.mkdir(parents=True, exist_ok=True)
        norm.save(out_dir / "normalizer.json")
        with (out_dir / "train_config.json").open("w", encoding="utf-8") as fh:
            json.dump(cfg.to_dict(), fh, ensure_ascii=False, indent=2)
        log(runtime, f"[数据] 训练 {len(train_set)} 条 / 验证 {len(val_set)} 条；"
                     f"设备 {runtime.device}，world_size={runtime.world_size}")

    best = math.inf
    history = []
    global_step = 0
    start = time.time()
    for epoch in range(epochs):
        if sampler is not None:
            sampler.set_epoch(epoch)
        train_set.set_epoch(epoch)
        model.train()
        running = {"loss": 0.0, "time": 0.0, "spatial": 0.0}
        optimizer.zero_grad(set_to_none=True)
        n_batches = 0
        for i, batch in enumerate(train_loader):
            batch = _move(batch, runtime.device)
            with autocast_ctx():
                estimates = model(batch["mom"])
            loss, parts = criterion(estimates, torch.stack([batch["m1"], batch["m2"]], dim=1), return_components=True)
            scaled = loss / grad_accum
            scaler.scale(scaled).backward() if amp else scaled.backward()
            if (i + 1) % grad_accum == 0:
                if amp:
                    scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(params, grad_clip)
                if amp:
                    scaler.step(optimizer)
                    scaler.update()
                else:
                    optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                scheduler.step()
                global_step += 1
            running["loss"] += float(loss.detach())
            running["time"] += parts["time"]
            running["spatial"] += parts["spatial"]
            n_batches += 1
            if args.max_steps and n_batches >= args.max_steps:
                break
            if runtime.is_main and n_batches % int(cfg.get("train.log_every", 20)) == 0:
                log(
                    runtime,
                    f"epoch {epoch} step {i + 1}/{len(train_loader)} "
                    f"loss={running['loss'] / n_batches:.4f} "
                    f"time={running['time'] / n_batches:.4f} "
                    f"scm={running['spatial'] / n_batches:.5f} "
                    f"lr={scheduler.get_last_lr()[0]:.2e}",
                )

        metrics = _evaluate(
            model, val_loader, criterion, runtime.device,
            max_steps=args.max_val_steps,
        )
        if runtime.distributed:
            tensor = torch.tensor([metrics["loss"]], device=runtime.device)
            metrics["loss"] = float(reduce_mean(tensor, runtime))
        history.append({"epoch": epoch, **metrics, "train_loss": running["loss"] / max(1, n_batches)})
        log(runtime, f"[验证] epoch {epoch}: " + " ".join(f"{k}={v:.4f}" for k, v in metrics.items()))

        if runtime.is_main:
            torch.save(
                {
                    "model": cpu_state_dict(model),
                    "config": cfg.to_dict(),
                    "epoch": epoch,
                    "metrics": metrics,
                },
                out_dir / "last.pt",
            )
            if metrics["loss"] < best:
                best = metrics["loss"]
                torch.save(
                    {
                        "model": cpu_state_dict(model),
                        "config": cfg.to_dict(),
                        "epoch": epoch,
                    },
                    out_dir / "best.pt",
                )
                log(runtime, f"  ↑ 最优模型已保存（val={best:.4f}）")
            with (out_dir / "history.json").open("w", encoding="utf-8") as fh:
                json.dump(history, fh, ensure_ascii=False, indent=2)
        if args.smoke and epoch >= 0:
            break

    elapsed = time.time() - start
    if runtime.is_main:
        log(runtime, f"[完成] 用时 {elapsed / 60:.1f} min，最优验证损失 {best:.4f}，输出目录 {out_dir}")
    cleanup()
    return {"best_val_loss": best, "history": history, "out_dir": str(out_dir)}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="MC-MixIT 多通道自监督分离训练")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--database", default="data/noise_database.json")
    p.add_argument("--output-dir", default=None,
                   help="默认取配置 separate.checkpoint 所在目录")
    p.add_argument("--smoke", action="store_true", help="仅跑 1 个 epoch 做快速自检")
    p.add_argument("--epochs", type=int, default=None, help="覆盖配置中的训练轮数")
    p.add_argument("--batch-size", type=int, default=None, help="每卡 batch（L20 建议 4，V100 建议 2）")
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--num-workers", type=int, default=None)
    p.add_argument("--max-steps", type=int, default=0,
                   help="每 epoch 最多训练多少 batch（0 = 全量，调试用）")
    p.add_argument("--max-val-steps", type=int, default=0,
                   help="每 epoch 最多验证多少 batch（0 = 全量，调试用）")
    # torchrun 部分版本会注入 --local-rank / --local_rank；显式接收，避免
    # argparse 抛 SystemExit(2) 被 elastic agent 当成 worker 崩溃。
    p.add_argument("--local-rank", "--local_rank", type=int, default=-1,
                   help="torchrun 注入（脚本实际读取 LOCAL_RANK 环境变量）")
    return p


def main(argv=None) -> None:
    # parse_known_args 兜底：不同 torch 版本还可能注入别的启动参数
    args, unknown = build_parser().parse_known_args(argv)
    if unknown:
        print(f"[warn] 忽略未知启动参数: {unknown}", flush=True)
    override: Dict[str, Any] = {}
    if args.epochs is not None:
        override["train.epochs"] = args.epochs
    if args.batch_size is not None:
        override["train.batch_size"] = args.batch_size
    if args.lr is not None:
        override["train.lr"] = args.lr
    if args.num_workers is not None:
        override["data.num_workers"] = args.num_workers
    run(args, override or None)


if __name__ == "__main__":
    main()
