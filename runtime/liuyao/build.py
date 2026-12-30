"""Source package identity for the bundled Liuyao engine, independent of host paths."""
import platform

from xuanshu_mcp import __version__

from .calendar_facts import content_id


# From guocuicui app/plugs/liuyao-alpha3-build.json, checked against the
# installed patched wheel and its package manifest. These identify the engine
# distribution, not the plugin's JS adapter or separately installed assets.
_ENGINE_VERSION = "0.3.0a3"
_SOURCE = {
    "revision": "hecrs-v2-20261104.1",
    "time_revision": "hecrs-calendar-20261207.2",
    "original_wheel_sha256": "fde98f952cac7287f1bc59b81b7ad7a730e3a018a1ed5b89d3b397cc3d4912ff",
    "patched_wheel_sha256": "b5e6571755b72adfa50fbcb0db31003ccbdf2c70eeaf1ad044c47f84046fa042",
    "package_sha256": "1cd2d16378fad0acb11168ff020ed54748a542b8ceeffd5e005f29164d27ccbf",
    "archive_sha256": "fde98f952cac7287f1bc59b81b7ad7a730e3a018a1ed5b89d3b397cc3d4912ff"
}


def _build():
    if __version__ != _ENGINE_VERSION:
        raise RuntimeError("六爻引擎版本与构建清单不一致，请同步更新运行包及其构建信息。")
    fields = {**_SOURCE, "platform_revision": platform.platform()}
    return {**fields, "id": content_id(fields)}


BUILD = _build()
# Existing local charts signed their original two-field descriptor. Never
# change that snapshot or accept an arbitrary earlier version by ID alone.
LEGACY_BUILD = {"id": "liuyao-local-0.3.0-alpha.3-1", "version": "0.3.0a3"}
