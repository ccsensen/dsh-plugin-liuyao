from liuyao.assets import load_json
from copy import deepcopy

import pytest

from liuyao.liuyao_effects import analysis_supplements


HIDDEN_SOURCE = load_json("annotations/judgment-notes.json")["sources"]["hidden"]


def sample():
    placement = {"状态": "matched", "爻位": 5, "飞神地支": "申", "伏神地支": "子", "飞对伏五行": "生"}
    line = {"爻位": 5, "地支": "申", "旺衰": {"值": "旺"}, "动静": "static"}
    chart = {"chart_sha256": "same", "chart": {
        "基础关系事实": {"爻": [line]},
        "高级关系事实": {"关系图": {"飞伏": [{"关系": "飞伏定位", "条件": placement}]}}}}
    candidate = {"来源层": "本宫伏神", "爻位": 5, "地支": "子", "六亲": "妻", "五行": "水",
                 "飞神": {"地支": "申", "六亲": "子", "五行": "金"},
                 "有效性": {"状态": "usable_recast_preferred", "月令旺衰": "相",
                         "有用事实": [{"规则": "飞神生伏", "事实": "金生水", "出处": HIDDEN_SOURCE}]}}
    target = {"六亲": "妻", "候选": [candidate]}
    block = {"candidates": {"event": [{"role": "妻", "selection": {"目标": [target]}}]}}
    result = {"actual_input": {"chart_sha256": "same"}, "data": {"analyses": {
        "use_candidates": block, "strength_factors": block}}}
    return chart, result, target, placement, line


@pytest.mark.parametrize("direction,label", [
    ("生", "飞生伏"), ("克", "飞克伏"), ("受生", "伏生飞"), ("受克", "伏克飞"), ("同行", "飞伏比和")])
def test_liuyao_hidden_direction_and_location(direction, label):
    chart, result, target, placement, line = sample()
    placement["飞对伏五行"] = direction
    before = deepcopy((chart, result))
    item, = analysis_supplements(chart, result)["hidden_effects"]
    assert item["relation"] == label and item["position"] == 5
    assert item["hidden"]["strength"] == "相" and item["flying"]["strength"] == "旺"
    assert (chart, result) == before
    placement["飞神地支"] = "酉"
    item, = analysis_supplements(chart, result)["hidden_effects"]
    assert item["status"] == "insufficient_evidence" and not item["relation"]


def test_liuyao_hidden_evidence_and_release():
    chart, result, target, _, line = sample()
    assessment = target["候选"][0]["有效性"]
    def effect():
        item, = analysis_supplements(chart, result)["hidden_effects"]
        return item
    assert effect()["status"] == "usable_recast_preferred"
    assessment["有用事实"].append({"规则": "日月动爻冲克飞神", "事实": "来源=日辰"})
    assert effect()["status"] == "conditional"
    assert "削弱飞生伏" in str(effect()["checks"])
    assessment["无用事实"] = [{"规则": "伏神值空"}, {"规则": "伏神月破"}, {"规则": "旺相飞神克伏"}]
    assessment["状态"] = "mixed_unresolved"
    item = effect()
    assert item["status"] == "mixed_unresolved" and "出处" in item["support"][0]
    assert all(k in str(item["checks"]) for k in ("出空", "解破", "冲开"))
    assessment.update({"状态": "unusable", "有用事实": []})
    assert effect()["status"] == "unusable"
    target["候选"][0].pop("有效性")
    assert effect()["status"] == "insufficient_evidence"


def test_liuyao_hidden_calendar_and_scope():
    chart, result, target, _, line = sample()
    target.update({"状态": "calendar_substitute_selected", "伏神备查": target.pop("候选")})
    item, = analysis_supplements(chart, result)["hidden_effects"]
    assert item["status"] == "reference_only" and not item["support"] and not item["checks"]
    block = result["data"]["analyses"]["use_candidates"]["candidates"]
    block["subject"] = deepcopy(block["event"])
    assert {i["scope"] for i in analysis_supplements(chart, result)["hidden_effects"]} == {"subject", "event"}
    chart["chart_sha256"] = "other"
    assert not analysis_supplements(chart, result)


def test_liuyao_hidden_does_not_inherit_flying_flags():
    chart, result, target, _, line = sample()
    line.update({"旬空": {"成立": True}, "日冲": {"成立": True}})
    item, = analysis_supplements(chart, result)["hidden_effects"]
    assert item["flying"]["day_clash"] == "pending"
    assert "旬空" in item["flying"]["flags"] and "出空" not in str(item["checks"])
    target["候选"][0]["来源层"] = "本卦明爻"
    assert "hidden_effects" not in analysis_supplements(chart, result)
