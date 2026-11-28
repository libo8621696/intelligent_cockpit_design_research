"""文本分支训练入口：需求文字 → 12 维参数 / 阶段 → 声学合成器。

两阶段训练（与 docx 的「先语音后融合」思路一致）：

* **Stage A**（``--stage text``，默认）：冻结声学主干，只训练文本编码器与
  条件头；监督是 (文字 → 参数, 阶段)。参数损失按「句子是否明确写出该字段」
  加权（``stated_mask``），未写字段权重降到 ``inferred_weight``。
* **Stage B**（``--stage joint``）：解冻全部参数，同时用
  :class:`~noise_sep.losses.CombinedSynthLoss` 的声学项（谱模板 / 调制 / Leq）
  与文本项微调，使文本预测的参数与真实声学标签一致。

用法::

    # 前置：声学合成器已训练（runs/synth/best.pt）与标签库已生成
    python -m noise_sep.train_text --config configs/default.yaml

    # 4×L20 / 2×V100
    torchrun --nproc_per_node=4 -m noise_sep.train_text --config configs/default.yaml

    # 冒烟（CPU，约 1 分钟）
    python -m noise_sep.train_text --config configs/smoke.yaml --smoke

产物（``runs/text_synth/``）::

    best.pt / last.pt          # schema 2.0：model + text + normalizer + metadata
    normalizer.json
    text_model_metadata.json   # 与 ONNX 导出同名的元数据（便于部署端读取）
    train_text_config.json
    history.json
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
from .losses import CombinedSynthLoss, SynthesizerLoss, TextConditionLoss
from .networks import LightweightNoiseSynthesizer
from .stages import NUM_STAGES, STAGE_NAMES
from .synth import split_synth_records
from .text_dataset import TextSynthesizerDataset
from .text_model import TextConditionedNoiseSynthesizer

CALIBRATION_OFFSET_DB = 112.82


def _move(batch: Dict[str, Any], device: torch.device) -> Dict[str, Any]:
    return {
        k: v.to(device, non_blocking=True) if torch.is_tensor(v) else v
        for k, v in batch.items()
    }


def _build_acoustic(cfg: Config, checkpoint: Optional[Path]) -> LightweightNoiseSynthesizer:
    model = LightweightNoiseSynthesizer(
        param_dim=len(FEATURE_KEYS),
        num_stages=int(cfg.get("model.num_stages", NUM_STAGES)),
        n_fft=int(cfg.get("synth.n_fft", 2048)),
        time_frames=int(cfg.get("synth.time_frames", 641)),
        hidden=tuple(cfg.get("synth.hidden", [256, 512, 1024])),
        rank=int(cfg.get("synth.rank", 32)),
        time_rank=int(cfg.get("synth.time_rank", 8)),
    )
    if checkpoint is not None:
        ckpt = torch.load(str(checkpoint), map_location="cpu", weights_only=False)
        if "model" not in ckpt:
            raise ValueError(f"{checkpoint} 不是声学合成器 checkpoint（缺少 'model'）")
        model.load_state_dict(ckpt["model"])
    return model


def _build_text_model(
    cfg: Config, acoustic: LightweightNoiseSynthesizer, length: int
) -> TextConditionedNoiseSynthesizer:
    return TextConditionedNoiseSynthesizer(
        acoustic,
        embed_dim=int(cfg.get("text_synth.embed_dim", 96)),
        conv_channels=tuple(cfg.get("text_synth.conv_channels", [96, 128, 128])),
        dilations=tuple(cfg.get("text_synth.dilations", [1, 2, 4])),
        kernel_size=int(cfg.get("text_synth.conv_kernel", 5)),
        dropout=float(cfg.get("text_synth.dropout", 0.1)),
        adapter_dim=int(cfg.get("text_synth.adapter_dim", 16)),
        use_adapter=bool(cfg.get("text_synth.adapter", True)),
        use_slots=bool(cfg.get("text_synth.use_slots", True)),
        slot_length=length,
        slot_window=int(cfg.get("text_synth.slot_window", 24)),
    )


def _load_normalizer(cfg: Config, records) -> ParameterNormalizer:
    path = resolve(cfg.get("synth.normalizer", "runs/separation/normalizer.json"))
    if path.exists():
        return ParameterNormalizer.load(path)
    from .synth import normalizer_from_records

    log(init_runtime(), f"[数据] 未找到 {path}，用合成器记录现场拟合归一化器")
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
        kw.update(prefetch_factor=2)
        ctx = os.environ.get("NOISE_SEP_DATALOADER_CTX", "").strip().lower()
        if ctx in ("fork", "forkserver", "spawn"):
            kw["multiprocessing_context"] = ctx
    if sampler is not None:
        kw["sampler"] = sampler
    else:
        kw["shuffle"] = shuffle
    return DataLoader(**kw), sampler


def _predict(model, batch: Dict[str, Any]) -> Dict[str, torch.Tensor]:
    """文本路径前向：文字是唯一条件来源（无 API 覆盖、use_text=1）。"""
    text_ids = batch["text_ids"]
    batch_size = text_ids.shape[0]
    dtype = model.slot_mean.dtype
    zeros_p = torch.zeros(batch_size, model.param_dim, dtype=dtype, device=text_ids.device)
    zeros_s = torch.zeros(batch_size, model.num_stages, dtype=dtype, device=text_ids.device)
    ones = torch.ones(batch_size, 1, dtype=dtype, device=text_ids.device)
    return model(text_ids, zeros_p, zeros_p, zeros_s, zeros_s, ones)


def _evaluate(
    model, loader, criterion, device, stage: str, max_steps: int = 0
) -> Dict[str, float]:
    model.eval()
    totals: Dict[str, float] = {}
    n = 0
    with torch.no_grad():
        for batch in loader:
            batch = _move(batch, device)
            pred = _predict(model, batch)
            if stage == "joint":
                loss, parts = criterion(pred, batch)
            else:
                loss, parts = criterion(pred, batch)
            totals["loss"] = totals.get("loss", 0.0) + float(loss)
            for key, value in parts.items():
                totals[key] = totals.get(key, 0.0) + float(value)
            n += 1
            if max_steps and n >= max_steps:
                break
    if n == 0:
        return {"loss": math.nan}
    return {k: v / n for k, v in totals.items()}


def run(args: argparse.Namespace, override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = Config.from_file(args.config)
    if override:
        cfg = cfg.merged(Config(override))
    seed = int(cfg.get("train.seed", 0))
    torch.manual_seed(seed)

    runtime = init_runtime()
    stage = str(args.stage or cfg.get("text_synth.stage", "text"))
    if stage not in ("text", "joint"):
        raise ValueError(f"未知训练阶段 {stage!r}；仅支持 'text' 或 'joint'")

    synth_db = Path(
        args.synth_database
        or resolve(cfg["synth.separated_database"]).with_name("synth_database.json")
    )
    if not synth_db.exists():
        raise FileNotFoundError(
            f"找不到合成器标签库 {synth_db}；请先运行 "
            "`python -m noise_sep.extract` 与 `python -m noise_sep.train_synth --build-labels`"
        )
    with synth_db.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if args.limit:
        payload["records"] = payload["records"][: args.limit]
        payload["num_records"] = len(payload["records"])

    split = split_synth_records(
        payload, val_fraction=float(cfg.get("text_synth.val_fraction", 0.1)), seed=seed
    )
    normalizer = _load_normalizer(cfg, split.train_records)

    length = int(cfg.get("text_synth.max_len", 192))
    common = dict(
        synth_json=synth_db,
        normalizer=normalizer,
        max_len=length,
        seed=seed,
    )
    train_set = TextSynthesizerDataset(
        records=split.train_records,
        variants=tuple(cfg.get("text_synth.variants", ["full", "medium", "sparse"])),
        augment=True,
        # Stage B 需要谱模板/调制标签；Stage A 只学「文字→参数/阶段」，
        # 不加载整库标签（否则每个样本要先读 npz，训练会被 I/O 拖慢）。
        with_labels=(stage == "joint"),
        **common,
    )
    val_set = TextSynthesizerDataset(
        records=split.val_records,
        variants=("full",),
        augment=False,
        with_labels=(stage == "joint"),
        **common,
    )

    num_workers = int(cfg.get("text_synth.num_workers", 4))
    train_loader, sampler = _loader(
        train_set, int(cfg.get("text_synth.batch_size", 32)), runtime, True, num_workers
    )
    val_loader, _ = _loader(
        val_set, int(cfg.get("text_synth.batch_size", 32)), runtime, False,
        max(0, num_workers // 2),
    )

    acoustic_ckpt = resolve(
        args.acoustic_checkpoint
        or cfg.get("text_synth.acoustic_checkpoint", cfg.get("synth.checkpoint", "runs/synth/best.pt"))
    )
    if not acoustic_ckpt.exists():
        raise FileNotFoundError(
            f"找不到声学合成器权重 {acoustic_ckpt}；请先运行 `python -m noise_sep.train_synth`"
        )
    model = _build_text_model(cfg, _build_acoustic(cfg, acoustic_ckpt), length)
    model.set_normalizer(normalizer.mean, normalizer.std)

    # 可选的文本分支热启动（续训）
    init_text = args.init_text or cfg.get("text_synth.init_checkpoint")
    if init_text:
        init_path = resolve(init_text)
        if init_path.exists():
            ckpt = torch.load(str(init_path), map_location="cpu", weights_only=False)
            text_state = ckpt.get("text") or {}
            if "encoder" in text_state:
                model.text_encoder.load_state_dict(text_state["encoder"])
            if "head" in text_state:
                model.text_head.load_state_dict(text_state["head"])
            log(runtime, f"[初始化] 文本分支热启动 ← {init_path}")

    if stage == "text":
        for param in model.acoustic_parameters():
            param.requires_grad_(False)
        trainable = model.text_parameters()
        criterion = TextConditionLoss(
            w_param=float(cfg.get("text_synth.w_param", 1.0)),
            w_stage=float(cfg.get("text_synth.w_stage", 0.5)),
            inferred_weight=float(cfg.get("text_synth.inferred_weight", 0.7)),
        )
    else:
        for param in model.parameters():
            param.requires_grad_(True)
        trainable = list(model.parameters())
        criterion = CombinedSynthLoss(
            SynthesizerLoss(
                w_template=float(cfg.get("synth.w_template", 1.0)),
                w_mod=float(cfg.get("synth.w_modulation", 0.5)),
                w_leq=float(cfg.get("synth.w_leq", 1.0)),
            ),
            TextConditionLoss(
                w_param=float(cfg.get("text_synth.w_param", 1.0)),
                w_stage=float(cfg.get("text_synth.w_stage", 0.5)),
                inferred_weight=float(cfg.get("text_synth.inferred_weight", 0.7)),
            ),
            w_text=float(cfg.get("text_synth.w_text", 1.0)),
        )

    wrapped = wrap_model(model, runtime)
    lr = float(cfg.get(f"text_synth.{stage}_lr", cfg.get("text_synth.lr", 1e-3)))
    optimizer = torch.optim.AdamW(
        trainable,
        lr=lr,
        weight_decay=float(cfg.get("text_synth.weight_decay", 1e-4)),
    )
    epochs = int(
        cfg.get(f"text_synth.{stage}_epochs", cfg.get("text_synth.epochs", 30))
    )
    steps_per_epoch = max(1, math.ceil(len(train_loader)))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=max(1, epochs * steps_per_epoch), eta_min=lr * 0.01
    )
    grad_clip = float(cfg.get("train.grad_clip", 5.0))

    out_dir = Path(args.output_dir) if args.output_dir else resolve(
        cfg.get("text_synth.checkpoint", "runs/text_synth/best.pt")
    ).parent
    metadata = {
        "schema": "text-noise-synth-model/2.0",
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
        "text_max_len": length,
        "normalizer": normalizer.to_dict(),
        "tokenizer": {"tokenizer": "byte-utf8-v1", "byte_offset": 3},
        "text": {
            "embed_dim": int(cfg.get("text_synth.embed_dim", 96)),
            "conv_channels": list(cfg.get("text_synth.conv_channels", [96, 128, 128])),
            "dilations": list(cfg.get("text_synth.dilations", [1, 2, 4])),
            "conv_kernel": int(cfg.get("text_synth.conv_kernel", 5)),
            "adapter_dim": int(cfg.get("text_synth.adapter_dim", 16)),
            "adapter": bool(cfg.get("text_synth.adapter", True)),
            "use_slots": bool(cfg.get("text_synth.use_slots", True)),
            "slot_window": int(cfg.get("text_synth.slot_window", 24)),
            "dropout": float(cfg.get("text_synth.dropout", 0.1)),
        },
        "render": {
            "sample_rate": int(cfg.get("synth.sample_rate", 65536)),
            "duration_sec": float(cfg.get("infer.duration_sec", 5.0)),
            "n_fft": int(cfg.get("synth.n_fft", 2048)),
            "hop_length": int(cfg.get("synth.hop_length", 512)),
            "phase_mode": str(cfg.get("text_synth.phase_mode", "sign")),
            "leq_range": list(cfg.get("infer.leq_range", [40.0, 120.0])),
        },
    }
    if runtime.is_main:
        out_dir.mkdir(parents=True, exist_ok=True)
        normalizer.save(out_dir / "normalizer.json")
        with (out_dir / "train_text_config.json").open("w", encoding="utf-8") as fh:
            json.dump(cfg.to_dict(), fh, ensure_ascii=False, indent=2)
        log(
            runtime,
            f"[数据] 文本训练 {len(train_set)} 条 / 验证 {len(val_set)} 条；"
            f"阶段 {stage}；设备 {runtime.device}，world_size={runtime.world_size}；"
            f"文本参数 {unwrap(model).count_text_parameters()/1e3:.1f} k",
        )

    best = math.inf
    history = []
    start = time.time()
    for epoch in range(epochs):
        if sampler is not None:
            sampler.set_epoch(epoch)
        train_set.set_epoch(epoch)
        wrapped.train()
        if stage == "text":  # DDP 下也要保证声学主干处于 eval（无 dropout，安全）
            unwrap(wrapped).acoustic.eval()
        running: Dict[str, float] = {}
        n_batches = 0
        for i, batch in enumerate(train_loader):
            batch = _move(batch, runtime.device)
            optimizer.zero_grad(set_to_none=True)
            pred = _predict(wrapped, batch)
            loss, parts = criterion(pred, batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable, grad_clip)
            optimizer.step()
            scheduler.step()
            running["loss"] = running.get("loss", 0.0) + float(loss.detach())
            for key, value in parts.items():
                running[key] = running.get(key, 0.0) + float(value)
            n_batches += 1
            if args.max_steps and n_batches >= args.max_steps:
                break
            if runtime.is_main and n_batches % int(cfg.get("train.log_every", 20)) == 0:
                log(
                    runtime,
                    f"epoch {epoch} step {i+1}/{len(train_loader)} "
                    f"loss={running['loss']/n_batches:.5f} "
                    f"lr={scheduler.get_last_lr()[0]:.2e}",
                )

        metrics = _evaluate(
            wrapped, val_loader, criterion, runtime.device, stage,
            max_steps=args.max_val_steps,
        )
        if runtime.distributed:
            metrics["loss"] = float(
                reduce_mean(
                    torch.tensor([metrics["loss"]], device=runtime.device), runtime
                )
            )
        history.append(
            {"epoch": epoch, **metrics, "train_loss": running.get("loss", 0.0) / max(1, n_batches)}
        )
        log(
            runtime,
            f"[验证] epoch {epoch}: " + " ".join(f"{k}={v:.5f}" for k, v in metrics.items()),
        )

        if runtime.is_main:
            bare = unwrap(wrapped)
            state = {
                "model": cpu_state_dict(bare.acoustic),
                "text": _cpu_state(bare.text_state_dict()),
                "normalizer": normalizer.to_dict(),
                "config": cfg.to_dict(),
                "metadata": metadata,
                "epoch": epoch,
                "stage": stage,
                "metrics": metrics,
            }
            torch.save(state, out_dir / "last.pt")
            if metrics["loss"] < best:
                best = metrics["loss"]
                torch.save(state, out_dir / "best.pt")
                with (out_dir / "text_model_metadata.json").open(
                    "w", encoding="utf-8"
                ) as fh:
                    json.dump(metadata, fh, ensure_ascii=False, indent=2)
                log(runtime, f"  ↑ 最优文本模型已保存（val={best:.5f}）")
            with (out_dir / "history.json").open("w", encoding="utf-8") as fh:
                json.dump(history, fh, ensure_ascii=False, indent=2)
        if args.smoke:
            break

    elapsed = time.time() - start
    if runtime.is_main:
        log(runtime, f"[完成] 用时 {elapsed/60:.1f} min，最优验证损失 {best:.5f}，输出 {out_dir}")
    cleanup()
    return {"best_val_loss": best, "history": history, "out_dir": str(out_dir)}


def _cpu_state(state: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in state.items():
        if isinstance(value, dict):
            out[key] = _cpu_state(value)
        elif torch.is_tensor(value):
            out[key] = value.detach().cpu()
        else:
            out[key] = value
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="文本条件噪声合成器训练")
    p.add_argument("--config", default="configs/default.yaml")
    p.add_argument("--stage", default=None, choices=("text", "joint"))
    p.add_argument("--synth-database", default=None)
    p.add_argument("--acoustic-checkpoint", default=None,
                   help="声学合成器权重（默认取配置 synth.checkpoint）")
    p.add_argument("--init-text", default=None, help="文本分支热启动 checkpoint")
    p.add_argument("--output-dir", default=None)
    p.add_argument("--limit", type=int, default=0)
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
    stage = args.stage
    if stage is None:
        # 未显式指定时按配置里的阶段决定覆盖哪个 epochs 键
        try:
            from .config import Config as _Config

            stage = str(_Config.from_file(args.config).get("text_synth.stage", "text"))
        except Exception:  # pragma: no cover - 配置文件缺失时交给 run() 报错
            stage = "text"
    override: Dict[str, Any] = {}
    # --epochs 必须覆盖「当前阶段」的 epochs 键（text_epochs / joint_epochs），
    # 否则配置里的默认值会一直生效、命令行参数形同虚设。
    if args.epochs is not None:
        override[f"text_synth.{stage if stage in ('text', 'joint') else 'text'}_epochs"] = args.epochs
    if args.batch_size is not None:
        override["text_synth.batch_size"] = args.batch_size
    if args.lr is not None:
        override[f"text_synth.{stage if stage in ('text', 'joint') else 'text'}_lr"] = args.lr
    if args.num_workers is not None:
        override["text_synth.num_workers"] = args.num_workers
    # 去掉 None 值，避免覆盖配置
    override = {k: v for k, v in override.items() if v is not None}
    run(args, override or None)


if __name__ == "__main__":
    main()
