#!/usr/bin/env python3
"""应急修复：把已有 ONNX 模型的 external data 内联成单文件。

适用于**已经导出了模型、不想重跑训练/导出**的场景：
dynamo 导出会生成 ``<model>.onnx`` + ``<model>.onnx.data``，
若部署包只带了前者，ONNX Runtime 会报 ``cannot get file size ... .onnx.data``。

用法::

    cd "$NOISE"
    python3 scripts/fix_onnx_external_data.py --model-dir runs/text_synth
    python3 scripts/fix_onnx_external_data.py --model-dir runs/text_synth --dry-run

修完再用 ``build_offline_bundle.py`` 重新打包（打包脚本本身也会自动内联，
这里只是给「手里已有坏模型」的情况一个独立工具）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from noise_sep.onnx_external import (  # noqa: E402
    external_locations,
    inline_external_data,
    verify_self_contained,
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="内联 ONNX external data")
    ap.add_argument("--model-dir", default="runs/text_synth")
    ap.add_argument("--dry-run", action="store_true", help="只报告，不修改")
    ap.add_argument("--keep-sidecars", action="store_true", help="内联后保留 .data 文件")
    args = ap.parse_args(argv)

    model_dir = Path(args.model_dir)
    if not model_dir.is_dir():
        print(f"[fix] ❌ 目录不存在: {model_dir}", file=sys.stderr)
        return 2

    models = sorted(model_dir.glob("*.onnx"))
    if not models:
        print(f"[fix] ❌ {model_dir} 下没有 .onnx", file=sys.stderr)
        return 2

    changed = 0
    for path in models:
        locations = external_locations(path)
        if not locations:
            print(f"[fix] ✓ {path.name} 已是自包含单文件")
            continue
        print(f"[fix] {path.name} 引用外部权重: {locations}")
        for loc in locations:
            sidecar = path.parent / loc
            if not sidecar.is_file():
                print(f"[fix] ❌ 缺少 {sidecar}；请把 .data 放回同目录后重试", file=sys.stderr)
                return 1
        if args.dry_run:
            changed += 1
            continue
        _, size = inline_external_data(
            path, remove_sidecars=not args.keep_sidecars
        )
        verify_self_contained(path)
        print(f"[fix] ✓ 已内联 -> {size / 1e6:.1f} MB 单文件")
        changed += 1

    print(f"[fix] 处理完成：{changed} 个模型被内联，目录 {model_dir}")
    if args.dry_run:
        print("[fix] (dry-run，未修改任何文件)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
