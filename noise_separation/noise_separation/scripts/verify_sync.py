#!/usr/bin/env python3
"""校验训练机 / 部署机上的代码是否就是开发机打包的那一版。

用法（解压 code_patch.tgz 之后）::

    cd "$PROJECT_ROOT/noise_separation/noise_separation"
    python3 scripts/verify_sync.py

检查：
  1. ``CODE_SYNC.json`` 是否存在（不存在 = 补丁包没解压）；
  2. 新版独有文件 ``check_ddp.py`` / ``verify_sync.py`` 是否存在；
  3. ``run_pipeline.sh`` 里的 ``CODE_REV`` 是否与补丁包一致；
  4. 清单里每个文件的 sha256 是否一致。

任一项不符即返回非 0，并给出中文修复提示。`run_pipeline.sh` 会在启动阶段
自动调用本脚本（严格模式），从根上避免"照着新文档跑旧代码"。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SYNC_FILE = "CODE_SYNC.json"
REQUIRED_NEW_FILES = (
    "scripts/check_ddp.py",
    "scripts/verify_sync.py",
    "scripts/make_sync_bundle.py",
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="校验代码同步状态")
    ap.add_argument("--sync", default=SYNC_FILE)
    ap.add_argument("--strict", action="store_true",
                    help="严格模式：任何不一致都返回非 0（run_pipeline.sh 使用）")
    args = ap.parse_args(argv)

    base = Path(__file__).resolve().parents[1]
    sync_path = Path(args.sync)
    if not sync_path.is_absolute():
        sync_path = base / sync_path

    missing_required = [f for f in REQUIRED_NEW_FILES if not (base / f).is_file()]
    if missing_required:
        print(f"[sync] ❌ 缺少新版文件: {', '.join(missing_required)}", file=sys.stderr)
        print("[sync]    本机仍是旧版代码。请按 README-update.md §9.13 第 1 步", file=sys.stderr)
        print("[sync]    生成 code_patch.tgz、拷到本机、解压后再运行。", file=sys.stderr)
        return 1

    if not sync_path.is_file():
        print(f"[sync] ⚠ 未找到 {sync_path.name}；关键文件都在，但无法做逐文件校验。", flush=True)
        print("[sync]    建议用 make_sync_bundle.py 生成带清单的补丁包。", flush=True)
        return 1 if args.strict else 0

    data = json.loads(sync_path.read_text(encoding="utf-8"))
    rev = str(data.get("code_rev", "unknown"))
    root = (base / str(data.get("repo_root_relative_from_sync_file", "../.."))).resolve()

    errors: list[str] = []
    files: dict[str, str] = dict(data.get("files", {}))
    for rel, expected in files.items():
        p = root / rel
        if not p.is_file():
            errors.append(f"缺失 {rel}")
        elif _sha256(p) != expected:
            errors.append(f"内容不一致 {rel}")

    # 版本号也要和磁盘上的脚本一致（防止补丁包与脚本错配）
    pipeline = base / "scripts/run_pipeline.sh"
    m = re.search(r'CODE_REV="([^"]+)"', pipeline.read_text(encoding="utf-8")) if pipeline.is_file() else None
    disk_rev = m.group(1) if m else "unknown"
    if disk_rev != rev:
        errors.append(f"CODE_REV 不一致：补丁包={rev}，run_pipeline.sh={disk_rev}")

    print(f"[sync] CODE_REV={rev} | 项目根={root} | 清单文件={len(files)}")
    if errors:
        print(f"[sync] ❌ 校验失败（{len(errors)} 项）：", file=sys.stderr)
        for line in errors[:10]:
            print(f"[sync]    - {line}", file=sys.stderr)
        if len(errors) > 10:
            print(f"[sync]    ... 另有 {len(errors) - 10} 项", file=sys.stderr)
        print("[sync] 请重新生成并解压 code_patch.tgz（README-update.md §9.13 第 1 步）", file=sys.stderr)
        return 1
    print("[sync] ✅ 代码与开发机一致，可以继续。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
