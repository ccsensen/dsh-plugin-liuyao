"""Build compatibility across a plugin update without migrating stored charts."""
from unittest.mock import patch

import pytest

from liuyao import service
from liuyao.errors import QueryError
from liuyao.store import open_store


@pytest.mark.parametrize("supported", [True, False])
def test_snapshot_reuse_requires_known_build(tmp_path, monkeypatch, supported):
    monkeypatch.setenv("LIUYAO_DATA_DIR", str(tmp_path))
    question = "面试能否通过？"
    args = dict(mode="manual", line_values=[6, 7, 8, 9, 8, 7],
                context=dict(matter=question, matter_scope="specific_matter"),
                datetime="2026-12-22T12:00:00+08:00", timezone="Asia/Shanghai")
    old = dict(service.LEGACY_BUILD)
    if not supported:
        old["version"] = "unknown"
    with open_store("u") as store, patch.object(service, "BUILD", old):
        original = service.execute(store, dict(name="liuyao_calculate_v2", args=args,
                                               turn="cast", source=question))
    read = dict(name="liuyao__result_read", args=dict(record_id=original["record_id"]),
                turn="read", source=question)
    analyze = dict(name="liuyao_analyze_v2", turn="analyze", source=question,
                   args=dict(chart_id=original["chart_id"], analyses=["hexagram"], parameters={}))
    with open_store("u") as store:
        before = service.execute(store, read)
        assert before["chart_build"] == old
        if supported:
            assert service.execute(store, analyze)["result"]["data"]["analyses"]["hexagram"]
        else:
            with pytest.raises(QueryError) as exc:
                service.execute(store, analyze)
            assert exc.value.code == "VERSION_MISMATCH"
        assert service.execute(store, read) == before
