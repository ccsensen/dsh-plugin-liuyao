from copy import deepcopy

import pytest

from liuyao.liuyao_effects import analysis_supplements, role_effects


def sample():
    chart = {"chart_sha256": "a", "chart": {
        "基础关系事实": {"爻": [{"爻位": 1, "旺衰": {"值": "囚"}}]},
        "高级关系事实": {"关系图": {}},
    }}
    target = {"用神爻位": 4, "角色事实": {}, "生克裁决": {"作用路径": []}}
    item = {"role": "官", "analysis": {"目标": [target]}}
    analyses = {"strength_factors": {"strength": {"event": [item]}}}
    return chart, {"actual_input": {"chart_sha256": "a"}, "data": {"analyses": analyses}}, target


def add(target, role, pos, ability, *paths):
    target["角色事实"][role] = [{"爻位": pos, "活动状态": "static",
                             "作用资格": {"作用状态": ability}, "状态摘要": {"旬空": True}}]
    for dest, relation, status in paths:
        target["生克裁决"]["作用路径"].append({
            "源": f"{role}爻{pos}", "目标": dest, "关系": relation, "状态": status,
            "中断点": ["用神无根"] if status == "blocked" else [],
        })


@pytest.mark.parametrize("ability,path,status", [
    ("effective", "blocked", "blocked"), ("ineffective", "inactive", "inactive"),
    ("mixed_unresolved", "unresolved", "mixed_unresolved"),
    ("insufficient_evidence", "unresolved", "unresolved"), ("effective", "effective", "effective"),
])
def test_liuyao_qualification_and_path(ability, path, status):
    chart, result, target = sample()
    add(target, "元神", 1, ability, ("用神", "生", path))
    target["角色事实"]["忌神"] = []
    original = deepcopy(result)
    group, = analysis_supplements(chart, result)["role_effects"]
    line, = group["lines"]
    assert group["absent"] == ["忌神"] and not group["conditional"]
    assert (line["status"], line["strength"], line["activity"], line["flags"]) == (status, "囚", "static", ["旬空"])
    if path == "blocked":
        assert line["paths"][0]["limits"] == ["用神无根"]
    assert result == original
    chart["chart_sha256"] = "other"
    assert not analysis_supplements(chart, result)


def test_liuyao_binding_tomb_and_return_only_for_owner():
    chart, result, target = sample()
    add(target, "元神", 1, "effective", ("用神", "生", "effective"))
    add(target, "忌神", 2, "effective", ("用神", "克", "effective"))
    chart["chart"]["高级关系事实"]["关系图"] = {
        "合住冲开": [{"参与方": ["1爻", "2爻"], "条件": {"合源": ["2爻"], "冲开源": ["日辰"]}}],
        "墓绝": [{"参与方": ["1爻"], "关系": "入动墓"}, {"参与方": ["2爻"], "关系": "日绝"}],
        "动变": [{"参与方": ["本卦1爻"], "关系": "回头克"}, {"参与方": ["本卦2爻"], "关系": "回头生"}],
    }
    yuan, ji = role_effects(chart, result)[0]["lines"]
    assert yuan["status"] == "conditional" and "合绊或冲开、入动墓、回头克" in yuan["note"]
    assert yuan["conditions"][0]["opening"] == ["日辰"]
    assert ji["status"] == "effective" and ji["conditions"][-1]["relation"] == "回头生"


def test_liuyao_indirect_and_redirected():
    chart, result, target = sample()
    add(target, "忌神", 2, "mixed_unresolved", ("元神", "生", "redirected_continuous_generation"))
    add(target, "仇神", 3, "effective", ("忌神", "生", "effective"), ("元神", "克", "effective"))
    ji, chou = role_effects(chart, result)[0]["lines"]
    assert ji["status"] == "missing_target" and chou["paths"][1]["status"] == "missing_target"
    add(target, "元神", 1, "effective", ("用神", "生", "effective"))
    _, ji, chou = role_effects(chart, result)[0]["lines"]
    assert "非直接克用" in ji["note"] and "转生效力待核" in ji["note"]
    assert [p["target"] for p in chou["paths"]] == ["忌神", "元神"]


def test_liuyao_candidates_separate_and_selected_precedence():
    chart, result, target = sample()
    add(target, "仇神", 3, "relational_only")
    analyses = result["data"]["analyses"]
    choices = [{"爻位": p, "来源层": "本卦明爻"} for p in (4, 5)]
    branches = [{"role": "官", "candidate": c,
                 "conditional_role_facts": {"目标": [{**target, "用神爻位": c["爻位"]}]}} for c in choices]
    candidates = {"event": [{"role": "官", "selection": {"目标": [{"候选": choices}]}}],
                  "traditional_readings": {"branches": branches}}
    analyses["use_candidates"] = {"candidates": candidates}
    analyses["strength_factors"]["candidates"] = candidates
    groups = role_effects(chart, result)
    assert [(g["position"], g["conditional"]) for g in groups] == [(4, False), (5, True)]
    assert groups[1]["lines"][0]["status"] == "relational_only"
    branches[1]["candidate"] = {"爻位": 5, "来源层": "伏神"}
    assert len(role_effects(chart, result)) == 1
