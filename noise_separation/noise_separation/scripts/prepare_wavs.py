#!/usr/bin/env python3
"""把 ``backend/noise_clips/<rec>_chX/*.wav`` 整理为立体声样本（可选工具）。

**训练默认不再需要本脚本**：:mod:`noise_sep.dataset` 直接读取
``backend/noise_clips`` 中的每通道片段，并在取样本时重采样/拼成 65,536 Hz
双通道（见 :func:`noise_sep.audio.load_stereo`）。保留本脚本是为了：

* 批量预生成 24 bit / 65.536 kHz 立体声缓存（训练时省去重复重采样）；
* 在离线/低算力环境做一次性的数据格式核对。

输入与根文件夹严格一致：``backend/noise_clips/<rec>_ch{1,2}/…_segNNNN.wav``
（16 bit / 44.1 kHz 单声道 5 s）。输出为可选缓存
``backend/noise_clips_stereo/<recording>/<recording>_segNNNN.wav``：

1. 按 ``recording`` + ``segment`` 配对 ch1 / ch2（0.5 m 间距双麦克风）；
2. 多相滤波重采样到 65,536 Hz（抗混叠），裁剪/补零到 327,680 点；
3. **不做电平归一化**——``leq_*`` 标签来自实测声压级，若随片段归一化，
   音频与 Leq 的物理对应关系会被破坏（``--target-dbfs`` 仅用于消融实验）；
4. 写 24 bit PCM 立体声（左 = ch1，右 = ch2）。

用法::

    python scripts/prepare_wavs.py --dry-run             # 只校验配对与格式
    python scripts/prepare_wavs.py --workers 32          # 生成可选缓存
    python scripts/prepare_wavs.py --limit 8 --dry-run
    python scripts/prepare_wavs.py --force               # 覆盖已存在文件
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from noise_sep.audio import (  # noqa: E402
    DURATION_SEC,
    NUM_SAMPLES,
    SAMPLE_RATE,
    fit_length,
    read_wav,
    resample,
    scale_by_dbfs,
    write_wav,
)

CLIP_RE = re.compile(r"^(recording_\d+)_ch([12])_seg(\d{4})$")


def discover(clips: Path) -> Tuple[List[Tuple[str, int, Path, Path]], List[str]]:
    """扫描目录，返回 ``(recording, segment, ch1, ch2)`` 列表与问题列表。"""
    pairs: List[Tuple[str, int, Path, Path]] = []
    problems: List[str] = []
    for ch1 in sorted(clips.glob("*_ch1/*_ch1_seg*.wav")):
        match = CLIP_RE.match(ch1.stem)
        if not match:
            problems.append(f"无法解析的文件名: {ch1}")
            continue
        rec, _, seg = match.group(1), match.group(2), int(match.group(3))
        ch2 = clips / f"{rec}_ch2" / f"{rec}_ch2_seg{seg:04d}.wav"
        if not ch2.exists():
            problems.append(f"缺少配对通道: {ch2}")
            continue
        pairs.append((rec, seg, ch1, ch2))
    # 反向检查：存在 ch2 却没有 ch1
    for ch2 in sorted(clips.glob("*_ch2/*_ch2_seg*.wav")):
        match = CLIP_RE.match(ch2.stem)
        if match:
            rec, seg = match.group(1), int(match.group(3))
            ch1 = clips / f"{rec}_ch1" / f"{rec}_ch1_seg{seg:04d}.wav"
            if not ch1.exists():
                problems.append(f"缺少配对通道: {ch1}")
    return pairs, problems


def convert_pair(
    ch1: Path,
    ch2: Path,
    *,
    target_dbfs: float | None = None,
) -> np.ndarray:
    """读取一对单声道通道 → ``(2, NUM_SAMPLES)`` float32 立体声。

    单文件若本身是多通道，只取首通道（文档："多于 2 个通道强制截取前 2"）。
    """
    data = []
    for path in (ch1, ch2):
        x, sr = read_wav(path)
        mono = x[0:1]
        if sr != SAMPLE_RATE:
            mono = resample(mono, sr)
        data.append(fit_length(mono, NUM_SAMPLES))
    stereo = np.concatenate(data, axis=0).astype(np.float32)
    if target_dbfs is not None:
        stereo = scale_by_dbfs(stereo, target_dbfs)
    return stereo


def _worker(job: Tuple[str, int, str, str, str, float | None, bool]) -> Tuple[str, int, str]:
    rec, seg, ch1, ch2, dst, target_dbfs, force = job
    dst_path = Path(dst)
    if dst_path.exists() and not force:
        return rec, seg, "skipped"
    stereo = convert_pair(Path(ch1), Path(ch2), target_dbfs=target_dbfs)
    if stereo.shape != (2, NUM_SAMPLES):
        raise RuntimeError(f"{rec} seg{seg} 形状异常: {stereo.shape}")
    if not np.isfinite(stereo).all():
        raise RuntimeError(f"{rec} seg{seg} 含 NaN/Inf")
    # 原子写：先写 .tmp 再改名，中断时不会留下半截 wav
    tmp = dst_path.with_suffix(".wav.tmp")
    write_wav(tmp, stereo, SAMPLE_RATE)
    os.replace(tmp, dst_path)
    return rec, seg, "written"


def prepare_dataset(
    clips: Path,
    out: Path,
    *,
    target_dbfs: float | None = None,
    workers: int = 32,
    limit: int = 0,
    dry_run: bool = False,
    force: bool = False,
    verbose: bool = True,
) -> Dict[str, object]:
    """把 ``clips`` 下的通道对转换为立体声数据集，返回处理统计。"""
    pairs, problems = discover(clips)
    if not pairs:
        raise RuntimeError(f"未找到任何 ch1/ch2 配对：{clips}")
    if limit:
        pairs = pairs[:limit]

    jobs = [
        (rec, seg, str(ch1), str(ch2), str(out / rec / f"{rec}_seg{seg:04d}.wav"), target_dbfs, force)
        for rec, seg, ch1, ch2 in pairs
    ]
    stats: Dict[str, object] = {
        "total": len(jobs),
        "written": 0,
        "skipped": 0,
        "failed": [],
        "problems": problems,
        "elapsed_sec": 0.0,
    }
    if dry_run:
        if verbose:
            print(f"[dry-run] 发现 {len(jobs)} 对片段，未写任何文件")
        for rec, seg, ch1, ch2 in pairs[:5]:
            stereo = convert_pair(ch1, ch2, target_dbfs=target_dbfs)
            assert stereo.shape == (2, NUM_SAMPLES)
        return stats

    start = time.time()
    workers = max(1, min(workers, os.cpu_count() or 1))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_worker, job): job for job in jobs}
        done = 0
        for fut in as_completed(futures):
            job = futures[fut]
            try:
                _, _, status = fut.result()
            except Exception as exc:  # 单个片段失败不中断整体
                stats["failed"].append(f"{job[0]} seg{job[1]}: {exc}")
                continue
            stats[status] = int(stats[status]) + 1  # type: ignore[arg-type]
            done += 1
            if verbose and done % 200 == 0:
                print(f"  {done}/{len(jobs)} …", flush=True)
    stats["elapsed_sec"] = round(time.time() - start, 1)
    return stats


def main(argv=None) -> int:
    from noise_sep.config import REPO_ROOT

    p = argparse.ArgumentParser(description="生成可选的 24bit/65.536kHz 双通道立体声缓存")
    p.add_argument("--clips", default=str(REPO_ROOT / "backend" / "noise_clips"),
                   help="输入：backend/noise_clips（与根文件夹数据一致）")
    p.add_argument("--out", default=str(REPO_ROOT / "backend" / "noise_clips_stereo"),
                   help="输出：可选立体声缓存目录（训练默认直接读输入 clips）")
    p.add_argument("--target-dbfs", type=float, default=None,
                   help="可选：整体 RMS 统一到该 dBFS。默认不做电平校正以保持 Leq 物理对应")
    p.add_argument("--workers", type=int, default=min(32, os.cpu_count() or 1))
    p.add_argument("--limit", type=int, default=0, help="仅处理前 N 对（调试）")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true", help="覆盖已存在的输出")
    args = p.parse_args(argv)

    stats = prepare_dataset(
        Path(args.clips), Path(args.out),
        target_dbfs=args.target_dbfs, workers=args.workers, limit=args.limit,
        dry_run=args.dry_run, force=args.force,
    )
    print(
        f"完成：总数 {stats['total']}，新写 {stats['written']}，跳过 {stats['skipped']}，"
        f"失败 {len(stats['failed'])}，用时 {stats['elapsed_sec']} s"
    )
    for msg in stats["problems"]:
        print(f"[警告] {msg}")
    for msg in stats["failed"][:10]:
        print(f"[失败] {msg}")
    return 0 if not stats["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
