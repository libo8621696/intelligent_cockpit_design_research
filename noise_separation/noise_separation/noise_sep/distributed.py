"""DDP/单卡统一的分布式训练基础设施。

目标环境：

* **4×NVIDIA L20 + Ubuntu 22.04**（单机 4 卡 NCCL DDP）；
* **2×NVIDIA V100 + Ubuntu 18.04**（单机 2 卡 NCCL DDP）；
* 单卡 / CPU 用于调试与冒烟。

用法::

    torchrun --nproc_per_node=4 -m noise_sep.train_separation   # L20
    torchrun --nproc_per_node=2 -m noise_sep.train_separation   # V100
    python -m noise_sep.train_separation                        # 单进程调试

设备选择：显式 ``NOISE_SEP_DEVICE`` → CUDA → CPU。只支持 NVIDIA CUDA
（L20/V100）与 CPU 调试，不包含其他加速器后端。

注意：文档示例用 ``DistributedDataParallel(dp, device_ids=[rank])`` 在 CPU 上
会直接报错，这里通过 :func:`wrap_model` 统一处理。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterator, Optional

import torch
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel as DDP


@dataclass
class Runtime:
    rank: int = 0
    world_size: int = 1
    local_rank: int = 0
    device: torch.device = torch.device("cpu")
    distributed: bool = False

    @property
    def is_main(self) -> bool:
        return self.rank == 0

    def barrier(self) -> None:
        if self.distributed:
            dist.barrier()


def select_device(local_rank: int = 0) -> torch.device:
    """设备优先级：显式 ``NOISE_SEP_DEVICE`` → CUDA → CPU。

    L20 / V100 都走标准 CUDA 路径；``NOISE_SEP_DEVICE=cpu`` 用于无卡机器
    冒烟。任何其他取值都会直接报错，避免在未知后端上静默运行。
    """
    forced = os.environ.get("NOISE_SEP_DEVICE", "").strip().lower()
    if forced:
        if forced == "cpu":
            return torch.device("cpu")
        if forced.startswith("cuda"):
            if not torch.cuda.is_available():
                raise RuntimeError("指定了 CUDA 设备，但 torch.cuda 不可用")
            # 支持 "cuda" / "cuda:0" / "cuda:1"
            return torch.device(forced) if ":" in forced else torch.device("cuda", local_rank)
        raise ValueError(
            f"不支持的设备 {forced!r}；仅支持 cuda[:N] 与 cpu"
        )
    if torch.cuda.is_available():
        return torch.device("cuda", local_rank)
    return torch.device("cpu")


def init_runtime(backend: Optional[str] = None) -> Runtime:
    """初始化（可选）进程组并返回运行上下文。"""
    world_size = int(os.environ.get("WORLD_SIZE", "1"))
    distributed = world_size > 1
    local_rank = int(os.environ.get("LOCAL_RANK", "0"))
    device = select_device(local_rank)

    if distributed:
        if not dist.is_initialized():
            if backend is None:
                backend = "nccl" if device.type == "cuda" else "gloo"
            # 显式拉长超时：4 卡首次 cuFFT/NCCL 初始化 + 4712 条 wav 归一化
            # 可能超过 NCCL watchdog 默认时限，watchdog 会直接 abort(SIGABRT)。
            # 显式 device_id 也能避免 NCCL 误绑到 cuda:0（torch>=2.0）。
            timeout = timedelta(
                minutes=float(os.environ.get("NOISE_SEP_DDP_TIMEOUT_MIN", "5"))
            )
            kwargs = dict(backend=backend, timeout=timeout)
            # torch>=2.3 支持 device_id；个别 NCCL/驱动组合在 eager init 阶段
            # 会卡在首个 ALLGATHER。设 NOISE_SEP_DDP_DEVICE_ID=0 可回到旧路径，
            # 与 scripts/check_ddp.py（不传 device_id）形成对照。
            use_device_id = os.environ.get("NOISE_SEP_DDP_DEVICE_ID", "1") != "0"
            if backend == "nccl" and device.type == "cuda" and use_device_id:
                kwargs["device_id"] = device
            try:
                dist.init_process_group(**kwargs)
            except TypeError:  # torch < 2.0 不支持 device_id 参数
                kwargs.pop("device_id", None)
                try:
                    dist.init_process_group(**kwargs)
                except TypeError:  # 更老的版本连 timeout 都不接受
                    dist.init_process_group(backend=backend)
        rank = dist.get_rank()
        if rank == 0:
            print(
                f"[ddp] backend={backend} world_size={world_size} "
                f"device={device} timeout={os.environ.get('NOISE_SEP_DDP_TIMEOUT_MIN', '5')}min "
                f"device_id={os.environ.get('NOISE_SEP_DDP_DEVICE_ID', '1')}",
                flush=True,
            )
            if backend == "nccl":
                print(
                    "[ddp] 下一个动作是首次 NCCL 集合通信；若在此之后卡住，"
                    "是 NCCL 传输层问题（P2P/IB/网卡/共享内存），不是模型代码；"
                    "请跑 scripts/check_ddp.py --backend nccl 定位。",
                    flush=True,
                )
    else:
        rank = 0

    if device.type == "cuda":
        torch.cuda.set_device(device)
        torch.backends.cudnn.benchmark = True

    return Runtime(
        rank=rank,
        world_size=world_size,
        local_rank=local_rank,
        device=device,
        distributed=distributed,
    )


def wrap_model(
    model: torch.nn.Module, runtime: Runtime, find_unused_parameters: bool = False
) -> torch.nn.Module:
    """按设备类型正确包装 DDP；CPU/gloo 下不传 ``device_ids``。"""
    model = model.to(runtime.device)
    if not runtime.distributed:
        return model
    if runtime.device.type == "cpu":
        return DDP(model, find_unused_parameters=find_unused_parameters)
    device_index = runtime.device.index
    return DDP(
        model,
        device_ids=[runtime.local_rank if device_index is None else device_index],
        find_unused_parameters=find_unused_parameters,
    )


def unwrap(model: torch.nn.Module) -> torch.nn.Module:
    return model.module if isinstance(model, DDP) else model


def cpu_state_dict(model: torch.nn.Module) -> dict:
    """权重先搬到 CPU 再序列化，保证 L20 训练的权重可直接在 V100/CPU 上加载。"""
    return {k: v.detach().cpu() for k, v in unwrap(model).state_dict().items()}


@contextmanager
def main_process_first(runtime: Runtime) -> Iterator[None]:
    """仅主进程执行下载/写文件，其余进程等待。"""
    if runtime.distributed:
        if runtime.is_main:
            yield
            runtime.barrier()
        else:
            runtime.barrier()
            yield
    else:
        yield


def cleanup() -> None:
    if dist.is_available() and dist.is_initialized():
        dist.destroy_process_group()


def log(runtime: Runtime, message: str) -> None:
    if runtime.is_main:
        print(message, flush=True)


def reduce_mean(value: torch.Tensor, runtime: Runtime) -> torch.Tensor:
    if not runtime.distributed:
        return value
    value = value.clone().detach()
    dist.all_reduce(value, op=dist.ReduceOp.SUM)
    return value / runtime.world_size
