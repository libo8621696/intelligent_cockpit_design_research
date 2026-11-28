"""轻量 YAML 配置加载：支持 ``a.b.c`` 形式的点号访问与深度合并。"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any, Dict, Mapping

import yaml


class Config(Mapping[str, Any]):
    """只读配置对象。

    ``Config({"train": {"lr": 1e-3}})["train.lr"]`` 返回 ``0.001``；缺省键返回
    ``default`` 而不是抛异常，方便实验时增删字段。

    构造时会把**含点号的键展开成嵌套字典**：``Config({"train.lr": 0.1})``
    等价于 ``Config({"train": {"lr": 0.1}})``。训练脚本的命令行覆盖全部写作
    ``override["train.epochs"] = ...``，若不做展开，``merged()`` 会把它当成
    一个与嵌套 ``train`` 并列的扁平键，``cfg.get("train.epochs")`` 读到的仍是
    旧值——命令行参数会静默失效（本模块早期版本即此缺陷）。
    """

    def __init__(self, data: Dict[str, Any] | None = None):
        self._data: Dict[str, Any] = _expand_dotted(copy.deepcopy(data or {}))

    @classmethod
    def from_file(cls, path: str | Path) -> "Config":
        with Path(path).open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}
        if not isinstance(raw, dict):
            raise TypeError(f"{path} 顶层必须是映射")
        return cls(raw)

    def get(self, key: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def __getitem__(self, key: str) -> Any:
        value = self.get(key, _MISSING)
        if value is _MISSING:
            raise KeyError(key)
        return value

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def to_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(self._data)

    def merged(self, other: "Config") -> "Config":
        """返回 ``self`` 被 ``other`` 深度覆盖后的新配置。"""
        return Config(_deep_merge(self._data, other._data))


_MISSING = object()


def _expand_dotted(data: Dict[str, Any]) -> Dict[str, Any]:
    """把 ``{"a.b.c": v}`` 展开为 ``{"a": {"b": {"c": v}}}``（原地构造新字典）。

    已存在的嵌套键与点号键同时出现时，点号键优先（它来自命令行覆盖）。
    """
    out: Dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            value = _expand_dotted(value)
        if not isinstance(key, str) or "." not in key:
            if isinstance(out.get(key), dict) and isinstance(value, dict):
                out[key] = _deep_merge(out[key], value)
            else:
                out[key] = value
            continue
        parts = key.split(".")
        node = out
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        leaf = parts[-1]
        if isinstance(node.get(leaf), dict) and isinstance(value, dict):
            node[leaf] = _deep_merge(node[leaf], value)
        else:
            node[leaf] = value
    return out


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 兼容旧布局：noise_separation/ 的上一级（历史数据曾放在这里）
WORKSPACE_ROOT = PROJECT_ROOT.parent


def find_repo_root(start: str | Path | None = None) -> Path:
    """定位仓库根目录（内含 ``backend/cockpit.db`` 与 ``backend/noise_clips``）。

    本数据包在实际部署中可能被解压成 ``repo/noise_separation/noise_separation``
    或 ``repo/noise_separation`` 两种层级，因此不能写死 ``..`` 的层数：从项目
    目录逐级向上，找到第一个含 ``backend/`` 的目录即为仓库根。可用环境变量
    ``NOISE_SEP_DATA_ROOT`` 显式覆盖（离线部署或有多个数据副本时使用）。
    """
    override = os.environ.get("NOISE_SEP_DATA_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    base = Path(start or PROJECT_ROOT).resolve()
    for candidate in (base, *base.parents):
        if (candidate / "backend").is_dir() or (candidate / "backend" / "cockpit.db").is_file():
            return candidate
    # 兜底：旧版结构（数据在 noise_separation/ 同级）
    return base.parent


# 仓库根目录：backend/（SQLite + noise_clips）所在目录
REPO_ROOT = find_repo_root()


def resolve(path: str | Path, root: str | Path | None = None) -> Path:
    """把配置中的相对路径统一解析到项目根目录。"""
    p = Path(path)
    if p.is_absolute():
        return p
    return Path(root or PROJECT_ROOT) / p


def resolve_repo(path: str | Path) -> Path:
    """解析**仓库根目录相对路径**（如 ``backend/cockpit.db``）。"""
    p = Path(path)
    if p.is_absolute():
        return p
    parts = p.parts
    if parts and parts[0] == ".":
        parts = parts[1:]
    return REPO_ROOT.joinpath(*parts)


def resolve_data(path: str | Path) -> Path:
    """解析数据库中的 ``file_path`` / ``ch2_path``。

    新数据库写成 ``./backend/noise_clips/…``（相对**仓库根目录**）；同时兼容
    旧版 ``./wav_data/…``（相对 ``noise_separation/`` 的上一级）。解析顺序为
    仓库根 → 旧工作区根，取第一个真实存在的路径；都不存在时返回仓库根路径，
    便于错误信息直接显示期望位置。
    """
    p = Path(path)
    if p.is_absolute():
        return p
    parts = p.parts
    if parts and parts[0] == ".":
        parts = parts[1:]
    candidates = [REPO_ROOT.joinpath(*parts), WORKSPACE_ROOT.joinpath(*parts)]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]
