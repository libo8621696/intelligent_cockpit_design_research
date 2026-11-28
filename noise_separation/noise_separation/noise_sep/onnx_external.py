"""ONNX external data 工具：检测、内联、校验，保证交付的模型**自包含**。

背景：``torch.onnx.export(dynamo=True)`` 在 initializer 较大时会把权重写到
``<model>.onnx.data``，``.onnx`` 只保留图结构与 ``location`` 引用。
若离线包只拷了 ``.onnx``，ONNX Runtime 会报：

    filesystem error: cannot get file size: No such file or directory
    [model/text_noise_synthesizer.onnx.data]

本模块提供把 external data 内联回单个 ``.onnx`` 的能力。生产模型约 50 MB，
远低于 protobuf 的 2 GB 上限，内联是安全且最稳妥的做法。

用法::

    from noise_sep.onnx_external import external_locations, inline_external_data

    external_locations("text_noise_synthesizer.onnx")   # -> ['....onnx.data']
    inline_external_data("text_noise_synthesizer.onnx")  # 原地内联，单文件
    inline_external_data(src, output=dst)                # 不改源文件，写到 dst
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Iterator

__all__ = ["external_locations", "inline_external_data", "verify_self_contained"]


def _graphs(graph, onnx_mod) -> Iterator:
    """遍历主图与所有子图（If / Loop / Scan 等）里的 initializer。"""
    yield graph
    for node in graph.node:
        for attr in node.attribute:
            if attr.type == onnx_mod.AttributeProto.GRAPH and attr.HasField("g"):
                yield from _graphs(attr.g, onnx_mod)
            for sub in attr.graphs:
                yield from _graphs(sub, onnx_mod)


def external_locations(path: str | Path) -> list[str]:
    """返回模型引用的 external data 文件名（不读取 sidecar 内容）。

    用 ``load_external_data=False`` 加载，因此即使 ``.data`` 文件缺失也能调用，
    适合在打包前做检查。
    """
    import onnx

    model = onnx.load_model(str(path), load_external_data=False)
    locations: set[str] = set()
    for graph in _graphs(model.graph, onnx):
        for init in graph.initializer:
            for entry in init.external_data:
                if entry.key == "location" and entry.value:
                    locations.add(entry.value)
    return sorted(locations)


def _clear_external_data(model, onnx_mod) -> None:
    """清掉 TensorProto.external_data 字段，让序列化时把权重写进 raw_data。"""
    for graph in _graphs(model.graph, onnx_mod):
        for init in graph.initializer:
            if init.external_data:
                del init.external_data[:]


def inline_external_data(
    path: str | Path,
    *,
    output: str | Path | None = None,
    remove_sidecars: bool = False,
) -> tuple[list[str], int]:
    """把 external data 内联成单个 ``.onnx`` 文件。

    Args:
        path: 源 ``.onnx``。
        output: 目标路径；缺省则**原地覆盖**源文件。
        remove_sidecars: 原地内联成功后是否删除 ``.data`` 文件。

    Returns:
        ``(被内联的 sidecar 文件名列表, 输出文件字节数)``。
        没有 external data 时返回 ``([], 文件大小)``，并把源文件复制到 output。
    """
    import onnx

    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"找不到 ONNX 模型: {src}")
    dst = Path(output) if output is not None else src
    locations = external_locations(src)

    if not locations:
        if dst.resolve() != src.resolve():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        return [], dst.stat().st_size

    for location in locations:
        sidecar = src.parent / location
        if not sidecar.is_file():
            raise FileNotFoundError(
                f"模型 {src.name} 引用外部权重 {location}，但文件不存在: {sidecar}\n"
                "请把 <模型名>.onnx.data 与 .onnx 放在同一目录，或重新导出模型。"
            )

    model = onnx.load_model(str(src), load_external_data=True)
    _clear_external_data(model, onnx)
    dst.parent.mkdir(parents=True, exist_ok=True)
    onnx.save_model(model, str(dst), save_as_external_data=False)

    remaining = external_locations(dst)
    if remaining:
        raise RuntimeError(f"内联后仍存在 external data 引用: {dst} -> {remaining}")
    onnx.checker.check_model(str(dst))

    if remove_sidecars and dst.resolve() == src.resolve():
        for location in locations:
            (src.parent / location).unlink(missing_ok=True)
    return locations, dst.stat().st_size


def verify_self_contained(path: str | Path) -> None:
    """打包/交付前的硬校验：模型不得再引用任何 external data。"""
    locations = external_locations(path)
    if locations:
        raise RuntimeError(
            f"{Path(path).name} 仍引用外部权重 {locations}；"
            "请先用 inline_external_data() 内联，或把 sidecar 一并打包。"
        )
