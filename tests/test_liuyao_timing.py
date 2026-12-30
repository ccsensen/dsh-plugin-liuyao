from liuyao.timing_labels import TIMING_LABELS
from copy import deepcopy

from liuyao.liuyao_effects import analysis_supplements, record_supplements


def sample():
    line = {"爻位": 2, "旬空": {"成立": False}, "月破": {"成立": False}}
    chart = {"chart_sha256": "a", "chart": {"基础关系事实": {"爻": [line]}}}
    source = {"position": 2, "branch": "午", "layer": "本卦明爻", "lineId": "a:line:2"}
    use = {"role": "官", "targetRefs": ["a:line:2"], "target": {"value": {"sources": [source]}}}
    window = {"role": "官", "position": 2, "lineId": "a:line:2", "rule": TIMING_LABELS["timing-static"],
              "startAt": "2026-10-10T23:00:00+08:00", "endExclusive": "2026-10-11T23:00:00+08:00",
              "conditions": {"current": {"root_state": "rooted"}}, "deadline": {"status": "within"},
              "possibleManifestation": {"value": "收到录用通知"}}
    timing = {"final_decision": {"can_enter_04e": True}, "scene": {"event_condition": "收到录用通知",
              "question_proposed_at": "2026-10-01T00:00:00+08:00",
              "observation_deadline": "2026-11-01T00:00:00+08:00"}}
    front = {"useAnalysis": {"event": use}, "timing": {"chartSha256": "a", "windows": {"w": window}}}
    result = {"actual_input": {"chart_sha256": "a"}, "data": {"analyses": {
        "frontend": front, "timing_candidates": {"timing": timing}}}}
    return chart, result, line, front, window


def effects(chart, result):
    before = deepcopy((chart, result))
    data = analysis_supplements(chart, result, {"matter": "求职"})["timing_effects"]
    assert (chart, result) == before
    return data


def test_liuyao_three_stages_and_remaining_checks():
    chart, result, line, front, window = sample()
    def first():
        return effects(chart, result)["groups"][0]["windows"][0]
    assert first()["stage"] == "可能结果"
    line["旬空"]["成立"] = line["月破"]["成立"] = True
    assert first()["stage"] == "事项推进"
    window["rule"] = TIMING_LABELS["timing-void"]
    assert first()["stage"] == "条件解除" and first()["recheck"] == ["月破"]
    window["rule"] = TIMING_LABELS["timing-month-break"]
    assert first()["recheck"] == ["旬空"]
    front["timing"]["windows"]["same"] = dict(window, rule=TIMING_LABELS["timing-void"])
    assert len(effects(chart, result)["groups"][0]["windows"]) == 2


def test_liuyao_scope_candidates_and_no_misassignment():
    chart, result, line, front, window = sample()
    use = front["useAnalysis"]["event"]
    sources = use.pop("target")["value"]["sources"]
    use["candidates"] = sources + [dict(sources[0], position=5, lineId="a:line:5")]
    groups = effects(chart, result)["groups"]
    assert [g["position"] for g in groups] == [2, 5]
    assert all(not g["windows"] and not g["selected"] for g in groups)
    front["useAnalysis"]["subject"] = {"role": "官", "target": {"value": {"sources": sources}}}
    assert effects(chart, result)["groups"][0]["windows"][0]["stage"] == "事项推进"
    window["lineId"] = "b:line:2"
    assert effects(chart, result)["excluded_count"] == 1


def test_liuyao_partial_outside_official_and_hash():
    chart, result, line, front, window = sample()
    window["deadline"] = {"status": "partial", "overlap": {
        "startAt": "2026-10-11T00:00:00+08:00", "endExclusive": "2026-10-11T10:00:00+08:00"}}
    hit, = effects(chart, result)["groups"][0]["windows"]
    assert hit["start"] == window["deadline"]["overlap"]["startAt"] and hit["stage"] == "事项推进"
    window["deadline"]["status"] = "outside"
    assert effects(chart, result)["excluded_count"] == 1
    ctx = {"timing": {"schedule_type": "official_release"}}
    assert "timing_effects" not in analysis_supplements(chart, result, ctx)
    assert not record_supplements({"context": ctx, "timing_effects": {"stale": True}})
    front["timing"]["chartSha256"] = "other"
    assert not analysis_supplements(chart, result)
