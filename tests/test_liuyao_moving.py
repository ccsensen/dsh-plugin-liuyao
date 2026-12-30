from copy import deepcopy

import pytest

from liuyao.liuyao_effects import analysis_supplements
from liuyao.liuyao_moving import moving_effects


def sample():
    original = {"爻位": 1, "爻值": 6, "动静": "moving", "地支": "寅", "五行": "木",
                "旺衰": {"值": "旺"}, "日辰作用": {"关系": "生"}, "月建作用": {"关系": "同行"}}
    changed = {**original, "地支": "卯"}
    static = {**original, "爻位": 2, "爻值": 7, "动静": "static", "暗动候选": {"成立": True}}
    basic = {"爻": [original, static], "变爻": [changed, {**changed, "爻位": 2}]}
    edge = {"参与方": ["本卦1爻", "之卦1爻"], "关系": "化进神", "条件": {"状态": "matched"},
            "资格": {"状态": "unresolved"}, "顺序": {"状态": "unresolved"}}
    edges = [edge]
    chart = {"动爻": [1], "基础关系事实": basic, "高级关系事实": {"关系图": {"动变": edges}},
             "动变对应": {"爻": [{"爻位": 1, "发动": True, "本卦": {"六亲": "官"}, "之卦": {"六亲": "官"}}]}}
    return {"chart": chart, "chart_sha256": "a"}, basic, edges


def test_liuyao_moving_dedup_and_position():
    chart, basic, edges = sample()
    edge = edges[0]
    edges.extend([deepcopy(edge), {**edge, "关系": "化墓"},
                  {**edge, "关系": "回头克", "参与方": ["本卦1爻", "之卦2爻"]},
                  {**edge, "关系": "回头生", "参与方": ["本卦2爻", "之卦2爻"]}])
    basic["爻"].append(deepcopy(basic["爻"][0]))
    before = deepcopy(chart)
    line, = analysis_supplements(chart, {})["moving_effects"]
    assert line["position"] == 1 and line["progression"] == ["化进神"]
    assert line["other"] == ["化墓"] and not line["return_effect"]
    assert len(line["evidence"]) == 2 and line["original"]["relative"] == "官"
    assert chart == before
    assert not analysis_supplements(chart, {"actual_input": {"chart_sha256": "b"}})


@pytest.mark.parametrize("relation", ["回头生", "回头克"])
def test_liuyao_return_conditions_and_roles(relation):
    chart, basic, edges = sample()
    edges[0].update({"关系": relation, "资格": {"状态": "effective"}})
    groups = [{"scope": "event", "role": "官", "position": 1, "conditional": True, "lines": []},
              {"scope": "subject", "role": "世", "position": 3, "conditional": False,
               "lines": [{"position": 1, "role": "忌神"}]}]
    line, = moving_effects(chart, groups)
    assert line["return_effect"] == [relation] and line["status"] == "effective"
    assert [c["roles"] for c in line["contexts"]] == [["用神"], ["忌神"]]
    assert line["contexts"][0]["conditional"]
    basic["变爻"][0]["月破"] = {"成立": True}
    assert moving_effects(chart, groups)[0]["status"] == "conditional"
    edges[0]["资格"]["状态"] = "blocked"
    assert moving_effects(chart, groups)[0]["evidence"][0]["status"] == "blocked"


def test_liuyao_advance_and_retreat():
    chart, basic, edges = sample()
    basic["爻"][0]["旬空"] = {"成立": True}
    basic["变爻"][0]["月破"] = {"成立": True}
    line, = moving_effects(chart, [])
    assert "本爻旬空" in str(line["checks"]) and "变爻月破" in str(line["checks"])
    assert "不判已进" in str(line["checks"])
    edges[0]["关系"] = "化退神"
    line, = moving_effects(chart, [])
    assert "近事未必即退" in str(line["checks"])


def test_liuyao_empty_relation_not_missing_chart():
    chart, basic, edges = sample()
    edges.clear()
    assert moving_effects(chart, [])[0]["status"] == "no_match"
    basic["变爻"].clear()
    assert moving_effects(chart, [])[0]["status"] == "incomplete"
    chart["chart"]["动爻"] = []
    assert not moving_effects(chart, [])
