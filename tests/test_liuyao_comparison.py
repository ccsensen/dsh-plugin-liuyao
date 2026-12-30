from copy import deepcopy

import pytest

from liuyao.liuyao_comparison import compare_candidates


def sample():
    rows = [{"爻位": i, "月建作用": {"关系": "同行"}, "日辰作用": {"关系": "生"},
             "日破": {"成立": False}} for i in (2, 5)]
    chart = {"chart_sha256": "same", "chart": {"基础关系事实": {"爻": rows, "动静生克": []}}}
    lines = [{"目标六亲": "官", "来源层": "本卦明爻", "爻位": i, "发动": False,
              "暗动": False, "旺衰": "旺", "旬空": False, "月破": False} for i in (2, 5)]
    target = {"六亲": "官", "候选": lines, "选定爻位": [], "状态": "multiple_visible_unresolved"}
    block = {"candidates": {"event": [{"role": "官", "selection": {"目标": [target]}}]}}
    result = {"actual_input": {"chart_sha256": "same"}, "data": {"analyses": {
        "use_candidates": block, "strength_factors": block}}}
    return chart, result, target


@pytest.mark.parametrize("change,expected", [
    ({"旬空": True}, 5), ({"月破": True}, 5), ({"发动": True}, 2), ({"旺衰": "休"}, 5),
    ({"发动": True, "旬空": True}, None), ({"暗动": True}, None), ({}, None),
    ({"月破": None, "旺衰": "死"}, None),
])
def test_conditional_preference_never_modifies_original(change, expected):
    chart, result, target = sample()
    target["候选"][0].update(change)
    original = deepcopy((chart, result))
    group, = compare_candidates(chart, result)
    assert (chart, result) == original
    assert group["preferred_position"] == expected
    assert group["selected_positions"] == []
    assert len(group["lines"]) == 2 and all(line["notes"] for line in group["lines"])
    if change.get("旬空"):
        assert "填实" in str(group["lines"][0]["notes"])
    if change.get("月破"):
        assert "解破" in str(group["lines"][0]["notes"])
    target["候选"].reverse()
    assert compare_candidates(chart, result)[0]["preferred_position"] == expected


def test_incoming_only_separate_conditional_and_preserve_provider():
    chart, result, target = sample()
    basic = chart["chart"]["基础关系事实"]
    basic["爻"][0]["月建作用"]["关系"] = "克"
    assert compare_candidates(chart, result)[0]["preferred_position"] == 5
    basic["动静生克"] = [{"参与爻": [1, 2], "源动静": "moving", "关系": "生"},
                        {"参与爻": [2, 1], "源动静": "moving", "关系": "克"}]
    chart["chart"]["高级关系事实"] = {"关系图": {"动变": [
        {"参与方": ["本卦5爻", "之卦5爻"], "关系": "回头克"}]}}
    group, = compare_candidates(chart, result)
    a, b = group["lines"]
    assert a["controlled_by"] == ["月建克"] and a["supported_by"] == ["日辰生"]
    assert a["conditional_relations"] == ["1爻动生"]
    assert b["conditional_relations"] == ["回头克"]
    assert group["preferred_position"] is None
    target.update(选定爻位=[2], 状态="selected", 说明="已按人物身份确定")
    group, = compare_candidates(chart, result)
    assert group["selected_positions"] == [2] and group["preferred_position"] is None
    assert group["provider_note"] == "已按人物身份确定"


def test_scopes_separate_no_mixed_layers_or_unrelated_chart():
    chart, result, target = sample()
    candidates = result["data"]["analyses"]["use_candidates"]["candidates"]
    candidates["subject"] = candidates["event"]
    assert [g["scope"] for g in compare_candidates(chart, result)] == ["subject", "event"]
    assert not compare_candidates(dict(chart, chart_sha256="other"), result)
    target["候选"][1]["来源层"] = "伏神"
    assert not compare_candidates(chart, result)
    target["候选"].pop()
    assert not compare_candidates(chart, result)


def test_reverse_relation_is_not_support_or_restraint():
    chart, result, _ = sample()
    row = chart["chart"]["基础关系事实"]["爻"][0]
    row["月建作用"]["关系"] = "受克"
    row["日辰作用"]["关系"] = "受生"
    group, = compare_candidates(chart, result)
    assert group["lines"][0]["controlled_by"] == group["lines"][0]["supported_by"] == []
    assert group["preferred_position"] == 5
