from copy import deepcopy

import pytest

from liuyao.liuyao_effects import analysis_supplements


def sample(strength="旺"):
    row = {"爻位": 4, "地支": "申", "动静": "static", "旺衰": {"值": strength},
           "旬空": {"成立": False}, "月破": {"成立": False}, "日冲": {"成立": True},
           "月建作用": {"关系": "同行"}, "日辰作用": {"关系": "受克"}}
    edges = [{"参与爻": [4, 2], "源动静": "static", "关系": "生"},
             {"参与爻": [4, 3], "源动静": "static", "关系": "克"}]
    chart = {"chart_sha256": "same", "chart": {"动爻": [], "之卦": {"卦": "乾"},
             "基础关系事实": {"爻": [row], "动静生克": edges}}}
    target = {"用神爻位": 2, "角色事实": {"元神": [{"爻位": 4, "活动状态": "static"}]}}
    item = {"role": "官", "analysis": {"目标": [target]}}
    result = {"actual_input": {"chart_sha256": "same"}, "data": {"analyses": {
        "strength_factors": {"strength": {"event": [item]}}}}}
    return chart, result, row, edges


@pytest.mark.parametrize("strength,expected", [
    ("旺", "dark_moving"), ("相", "dark_moving"), ("休", "day_break"),
    ("囚", "day_break"), ("死", "day_break"), (None, "pending")])
def test_liuyao_clash_actions_and_raw_unchanged(strength, expected):
    chart, result, row, edges = sample(strength)
    before = deepcopy((chart, result))
    data = analysis_supplements(chart, result)
    effect, = data["day_clash_effects"]
    assert effect["status"] == expected
    group, = data["role_effects"]
    assert group["lines"][0]["day_clash"] == expected
    if expected == "dark_moving":
        assert effect["actions"] == [{"target": 2, "relation": "生"}, {"target": 3, "relation": "克"}]
        assert group["dark_actions"] == ["4爻暗动生"]
    else:
        assert not effect["actions"] and not group["dark_actions"]
    assert (chart, result) == before


def test_liuyao_clash_support_requires_direction_and_eligibility():
    chart, result, row, edges = sample("休")
    row["日破"] = {"成立": True}
    edges.append({"参与爻": [1, 4], "关系": "生", "源动静": "moving"})
    def status():
        return analysis_supplements(chart, result)["day_clash_effects"][0]["status"]
    assert status() == "pending"
    edges[-1]["作用资格"] = "effective"
    assert status() == "dark_moving"
    row["日辰作用"]["关系"] = "克"
    assert status() == "pending"
    edges[-1]["作用资格"] = "blocked"
    assert status() == "day_break"
    row["日辰作用"]["关系"] = "生"
    assert status() == "dark_moving"


@pytest.mark.parametrize("flag", ["旬空", "月破"])
def test_liuyao_clash_pending_overrides_simple_flag(flag):
    chart, result, row, _ = sample()
    row[flag] = row["日破"] = {"成立": True}
    data = analysis_supplements(chart, result)
    assert data["day_clash_effects"][0]["status"] == "pending"
    assert "日破" not in data["void_break_effects"][0]["limits"]
    assert "待判断" in data["void_break_effects"][0]["note"]


def test_liuyao_no_moving_changed_or_unrelated_clashes():
    chart, result, row, _ = sample()
    chart["chart"]["基础关系事实"]["变爻"] = [deepcopy(row)]
    row["动静"] = "moving"
    assert "day_clash_effects" not in analysis_supplements(chart, result)
    row["动静"] = "static"
    row["日冲"]["成立"] = False
    assert "day_clash_effects" not in analysis_supplements(chart, result)
    row["日冲"]["成立"] = True
    chart["chart_sha256"] = "other"
    assert not analysis_supplements(chart, result)


def test_liuyao_clash_candidate_and_void_receive_dark_support():
    chart, result, row, edges = sample()
    basic = chart["chart"]["基础关系事实"]
    basic["爻"].append({**row, "爻位": 2, "旬空": {"成立": True}, "日冲": {"成立": False}})
    choices = [{"目标六亲": "官", "来源层": "本卦明爻", "爻位": pos, "旺衰": "旺",
                "发动": False, "暗动": False, "旬空": pos == 2, "月破": False} for pos in (2, 4)]
    target = {"六亲": "官", "候选": choices}
    result["data"]["analyses"]["use_candidates"] = {"candidates": {
        "event": [{"role": "官", "selection": {"目标": [target]}}]}}
    data = analysis_supplements(chart, result)
    first, second = data["candidate_comparisons"][0]["lines"]
    assert second["dark_moving"] and not second["moving"]
    assert "4爻暗动生" in first["conditional_relations"]
    assert "4爻暗动生" in data["void_break_effects"][0]["potential"]
