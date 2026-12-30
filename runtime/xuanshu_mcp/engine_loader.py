"""Optional engine discovery without importing Streamlit applications."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import import_module, metadata
from pathlib import Path
from types import ModuleType

from .errors import EngineUnavailableError

ENGINE_ENV = {"liuyao":"LIUYAO_ENGINE_PATH"}


@contextmanager
def engine_path(system: str) -> Iterator[Path | None]:
    """Temporarily prepend a configured legacy project directory."""

    raw_path = os.environ.get(ENGINE_ENV[system])
    path = Path(raw_path).expanduser().resolve() if raw_path else None
    if path and not path.is_dir():
        raise EngineUnavailableError(f"配置的 {system} 引擎目录不存在：{path}")

    inserted = str(path) if path and str(path) not in sys.path else None
    if inserted:
        sys.path.insert(0, inserted)
    try:
        yield path
    finally:
        if inserted and inserted in sys.path:
            sys.path.remove(inserted)


def import_engine(module_name: str, system: str) -> tuple[ModuleType, Path | None]:
    """Import an optional engine and translate import failures."""

    with engine_path(system) as path:
        try:
            return import_module(module_name), path
        except (ImportError, ModuleNotFoundError) as exc:
            env_name = ENGINE_ENV[system]
            raise EngineUnavailableError(
                f"无法加载 {system} 引擎；请安装对应 extra 或设置 {env_name}",
                detail=str(exc),
            ) from exc


def package_version(distribution: str) -> str:
    """Return installed package version without making it a hard dependency."""

    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return "local"
