"""资源路径解析：让源码树、可编辑安装与 wheel 安装都能找到数据文件.

兼容四种部署形态：
  1. 源码树 / `pip install -e .`：`<repo>/data`、`<repo>/schema`、`<repo>/web`
  2. wheel + data-files：`<sys.prefix>/share/interface-atlas/...`
  3. 用户级安装：`<USER_BASE>/share/interface-atlas/...`
  4. 自定义只读部署：环境变量 `INTERFACE_ATLAS_HOME` 指向资源根目录

找不到时返回源码树路径（便于测试与明确报错），不静默编造数据。
"""
from __future__ import annotations

import os
import site
import sysconfig
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent
ENV_HOME = "INTERFACE_ATLAS_HOME"
SHARE_NAME = "interface-atlas"


def _share_roots() -> list[Path]:
    roots: list[Path] = []
    for scheme in ("nt", "posix_prefix", "posix_user", "osx_framework_user"):
        try:
            data = sysconfig.get_path("data", scheme=scheme)
        except (KeyError, ValueError):
            data = None
        if data:
            roots.append(Path(data) / "share" / SHARE_NAME)
    user_base = getattr(site, "USER_BASE", None)
    if user_base:
        roots.append(Path(user_base) / "share" / SHARE_NAME)
    # 去重并保持顺序
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        key = str(r).lower()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def resource_dir(name: str) -> Path:
    """返回资源目录（data / schema / web）。优先环境变量，其次源码树，最后安装共享目录。"""
    if not name or "/" in name or "\\" in name:
        raise ValueError("资源目录名必须为单段名称")
    candidates: list[Path] = []
    env = os.environ.get(ENV_HOME)
    if env:
        candidates.append(Path(env).expanduser() / name)
    candidates.append(REPO_ROOT / name)
    candidates.append(PACKAGE_DIR / name)
    candidates.append(PACKAGE_DIR / "resources" / name)
    candidates.extend(root / name for root in _share_roots())
    for c in candidates:
        if c.exists():
            return c
    return REPO_ROOT / name


def resource_file(*parts: str) -> Path:
    """组合资源路径：resource_file("data", "evidence_matrix.csv")。"""
    if not parts:
        raise ValueError("至少需要一个路径段")
    base = resource_dir(parts[0])
    return base.joinpath(*parts[1:]) if len(parts) > 1 else base


def describe() -> dict:
    """诊断用：当前解析到的资源目录。"""
    out = {"package_dir": str(PACKAGE_DIR), "repo_root": str(REPO_ROOT),
           "env_home": os.environ.get(ENV_HOME)}
    for name in ("data", "schema", "web"):
        p = resource_dir(name)
        out[name] = {"path": str(p), "exists": p.exists()}
    return out
