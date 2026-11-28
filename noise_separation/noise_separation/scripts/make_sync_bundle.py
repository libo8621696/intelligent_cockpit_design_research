#!/usr/bin/env python3
"""生成「代码补丁包」——把改过的文件从开发机同步到训练机 / 部署机。

背景：2026-11-12 的两份失败日志都是**训练机还在跑旧版代码**导致的。
本脚本把所有改动文件打成一个 tar.gz，并写入 ``CODE_SYNC.json``
（版本号 + 每个文件的 sha256），目标机解压后用 ``verify_sync.py`` 校验，
版本不对就直接报错，避免"照着新文档跑旧代码"。

用法（在 Win11/WSL 开发机执行）::

    cd "$NOISE"
    python scripts/make_sync_bundle.py --out dist/code_patch.tgz

    # 把 dist/code_patch.tgz 拷到训练机 / 部署机，然后在目标机执行：
    #   cd "$PROJECT_ROOT"
    #   tar xzf /tmp/code_patch.tgz
    #   cd noise_separation/noise_separation
    #   python3 scripts/verify_sync.py

包内路径全部相对**项目根**（同时含 frontend/ 与 backend/ 的那一层），
所以解压目标就是 ``$PROJECT_ROOT``，不会多出一层目录。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tarfile
from datetime import datetime, timezone
from pathlib import Path

# 相对项目根的打包清单（glob）。覆盖训练、量化、离线包、前后端全部改动。
PATTERNS = (
    "noise_separation/noise_separation/scripts/*.py",
    "noise_separation/noise_separation/scripts/*.sh",
    "noise_separation/noise_separation/noise_sep/*.py",
    "noise_separation/noise_separation/configs/*.yaml",
    "noise_separation/noise_separation/runtime/*.py",
    "noise_separation/noise_separation/tests/*.py",
    "noise_separation/noise_separation/requirements.txt",
    "backend/src/main/java/com/cockpit/controller/TextNoiseController.java",
    "frontend/src/views/ModuleTextNoise.vue",
    "frontend/src/router/index.ts",
    "frontend/src/views/Home.vue",
    "frontend/src/components/Layout.vue",
    "README-update.md",
)
SYNC_NAME = "noise_separation/noise_separation/CODE_SYNC.json"
DEFAULT_REV = "unknown"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def find_repo_root(start: Path) -> Path:
    """向上找含 backend/ 的目录（与 noise_sep.config.find_repo_root 一致）。"""
    base = start.resolve()
    for candidate in (base, *base.parents):
        if (candidate / "backend").is_dir():
            return candidate
    raise RuntimeError(f"从 {base} 向上找不到含 backend/ 的项目根；请用 --root 指定")


def read_code_rev(root: Path) -> str:
    """从 run_pipeline.sh 里读 CODE_REV，保证版本号只有一处定义。"""
    p = root / "noise_separation/noise_separation/scripts/run_pipeline.sh"
    if not p.is_file():
        return DEFAULT_REV
    m = re.search(r'CODE_REV="([^"]+)"', p.read_text(encoding="utf-8"))
    return m.group(1) if m else DEFAULT_REV


def collect(root: Path) -> list[Path]:
    files: set[Path] = set()
    for pattern in PATTERNS:
        for p in root.glob(pattern):
            if p.is_file() and "__pycache__" not in p.parts:
                files.add(p.resolve())
    return sorted(files)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成代码同步补丁包")
    ap.add_argument("--root", default=None, help="项目根（默认自动探测）")
    ap.add_argument("--out", default="dist/code_patch.tgz")
    args = ap.parse_args(argv)

    here = Path(__file__).resolve().parent
    root = Path(args.root).resolve() if args.root else find_repo_root(here)
    files = collect(root)
    if not files:
        print("[sync] ❌ 没有匹配到任何文件，请检查 --root", flush=True)
        return 1

    rev = read_code_rev(root)
    rel_files = {p.relative_to(root).as_posix(): _sha256(p) for p in files}
    sync = {
        "schema": "cockpit-code-sync/1.0",
        "code_rev": rev,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo_root_relative_from_sync_file": "../..",
        "files": rel_files,
    }

    out = Path(args.out)
    if not out.is_absolute():
        out = root / "noise_separation/noise_separation" / out
    out.parent.mkdir(parents=True, exist_ok=True)
    sync_bytes = (json.dumps(sync, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    # 开发机也落一份，便于本机直接跑 verify_sync.py / run_pipeline.sh 自检
    (root / SYNC_NAME).write_bytes(sync_bytes)

    with tarfile.open(out, "w:gz") as tar:
        for p in files:
            tar.add(p, arcname=p.relative_to(root).as_posix())
        info = tarfile.TarInfo(SYNC_NAME)
        info.size = len(sync_bytes)
        info.mtime = int(datetime.now(timezone.utc).timestamp())
        import io

        tar.addfile(info, io.BytesIO(sync_bytes))

    print(f"[sync] 项目根  : {root}")
    print(f"[sync] 版本    : CODE_REV={rev}")
    print(f"[sync] 文件数  : {len(files)}")
    print(f"[sync] ✅ 补丁包: {out} ({out.stat().st_size / 1024:.0f} KiB)")
    print("[sync] 目标机执行（把补丁包拷到目标机 /tmp/ 后）：")
    print('[sync]   cd "$PROJECT_ROOT" && tar xzf /tmp/code_patch.tgz')
    print('[sync]   cd "$PROJECT_ROOT/noise_separation/noise_separation" && python3 scripts/verify_sync.py --strict')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
