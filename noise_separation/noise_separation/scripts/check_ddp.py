#!/usr/bin/env python3
"""DDP 通信快速自检：30~90 秒内判断 NCCL / gloo 是否可用，**不跑训练**。

用途：训练流水线在阶段 2 首个 NCCL ALLGATHER 卡死时，用本脚本把
「进程间 TCP 通信」与「GPU 间 NCCL 通信」拆开定位，避免每次等 30 分钟超时。

用法（先 cd 到 noise_separation/noise_separation）::

    # ① gloo：只验证进程间 TCPStore / rendezvous，与 GPU、NCCL 无关
    torchrun --nproc_per_node=4 --master_port=29504 \
      scripts/check_ddp.py --backend gloo

    # ② nccl：验证 GPU 间集合通信（这才是 L20 上最容易卡住的一环）
    CUDA_VISIBLE_DEVICES=0,1,2,3 NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=INIT,ENV \
      torchrun --nproc_per_node=4 --master_port=29504 \
      scripts/check_ddp.py --backend nccl --timeout-sec 90

    # ③ 直接 python 运行只做环境检查（不建进程组，不验证通信）
    python scripts/check_ddp.py --backend gloo

判读：

    gloo 通过 + nccl 失败  → NCCL/PCIe/IB/共享内存问题，与模型代码无关
    两者都失败            → torchrun 端口、主机名解析或多机网络问题
    两者都通过            → 训练脚本本身（DDP 包装、数据加载、损失）
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import time
from datetime import timedelta
from pathlib import Path

import torch
import torch.distributed as dist


def _env_report(rank: int, local_rank: int, world: int) -> None:
    if rank != 0:
        return
    print("[check] ---- 环境 ----", flush=True)
    print(f"[check] host={socket.gethostname()} torch={torch.__version__} "
          f"world_size={world}", flush=True)
    print(f"[check] cuda_available={torch.cuda.is_available()} "
          f"device_count={torch.cuda.device_count() if torch.cuda.is_available() else 0}", flush=True)
    print(f"[check] CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES', '<未设置，全部可见>')}", flush=True)
    for key in ("NCCL_DEBUG", "NCCL_DEBUG_SUBSYS", "NCCL_P2P_DISABLE",
                "NCCL_IB_DISABLE", "NCCL_SHM_DISABLE", "NCCL_SOCKET_IFNAME",
                "MASTER_ADDR", "MASTER_PORT"):
        print(f"[check] {key}={os.environ.get(key, '<未设置>')}", flush=True)
    try:
        usage = shutil.disk_usage("/dev/shm")
        print(f"[check] /dev/shm total={usage.total / 1024 ** 2:.0f} MiB "
              f"free={usage.free / 1024 ** 2:.0f} MiB", flush=True)
    except OSError:
        print("[check] /dev/shm 不可访问（容器里常见问题）", flush=True)
    print("[check] ----------------", flush=True)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="DDP/NCCL 通信快速自检")
    p.add_argument("--backend", default=os.environ.get("CHECK_DDP_BACKEND", "nccl"),
                   choices=("nccl", "gloo"))
    p.add_argument("--timeout-sec", type=int, default=60,
                   help="集合通信超时（秒）；超时后 NCCL watchdog 会 abort，便于快速失败")
    args = p.parse_args(argv)

    rank = int(os.environ.get("RANK", "0"))
    local_rank = int(os.environ.get("LOCAL_RANK", "0"))
    world = int(os.environ.get("WORLD_SIZE", "1"))
    _env_report(rank, local_rank, world)
    if "WORLD_SIZE" not in os.environ:
        print("[check] 直接以 python 启动，只做环境检查（未建立进程组）。", flush=True)
        print("[check] 验证集合通信请用：torchrun --nproc_per_node=4 "
              "--master_port=29504 scripts/check_ddp.py --backend gloo", flush=True)
        return 0
    print(f"[check] rank={rank}/{world} local_rank={local_rank} "
          f"backend={args.backend} timeout={args.timeout_sec}s", flush=True)

    if args.backend == "nccl" and not torch.cuda.is_available():
        print("[check] ❌ 请求 nccl 但 torch.cuda 不可用；请检查驱动/CUDA_VISIBLE_DEVICES",
              file=sys.stderr, flush=True)
        return 2

    t0 = time.time()
    try:
        dist.init_process_group(
            args.backend,
            timeout=timedelta(seconds=args.timeout_sec),
        )
    except Exception as exc:  # init 阶段的错误一般能正常抛出
        print(f"[check] ❌ init_process_group({args.backend}) 失败: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1

    if args.backend == "nccl":
        torch.cuda.set_device(local_rank)
        device = torch.device("cuda", local_rank)
    else:
        device = torch.device("cpu")

    x = torch.tensor([float(rank + 1)], device=device)
    try:
        dist.all_reduce(x, op=dist.ReduceOp.SUM)
    except Exception as exc:
        print(f"[check] ❌ all_reduce({args.backend}) 失败: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        print("[check] 若为 collective timeout / NCCL 错误，"
              "按 README-update.md §9.4.6 处理（P2P/IB/网卡/共享内存）",
              file=sys.stderr, flush=True)
        return 1
    expected = float(sum(range(1, world + 1)))
    got = float(x.item())
    ok = abs(got - expected) < 1e-6
    if rank == 0:
        elapsed = time.time() - t0
        print(f"[check] all_reduce got={got:.0f} expected={expected:.0f} "
              f"ok={ok} elapsed={elapsed:.1f}s", flush=True)
        print(f"[check] {'✅ 通信正常' if ok else '❌ 通信结果异常'} "
              f"(backend={args.backend})", flush=True)
    dist.destroy_process_group()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
