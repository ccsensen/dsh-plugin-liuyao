from copy import deepcopy

from liuyao.liuyao_effects import analysis_supplements


def sample():
    row = {"爻位": 2, "地支": "丑", "动静": "static", "旺衰": {"值": "囚"},
           "旬空": {"成立": True}, "月破": {"成立": False},
           "月建作用": {"关系": "克"}, "日辰作用": {"关系": "受生"},
           "出空": {"状态": "candidate"}, "填实": {"状态": "candidate"}}
    basic = {"爻": [row], "日月": {"下一交节UTC微秒": 1794045124338730}}
    graph = {}
    return {"chart_sha256": "a", "chart": {"基础关系事实": basic, "高级关系事实": {"关系图": graph}}}, row, basic, graph


def evaluate(chart):
    before = deepcopy(chart)
    data = analysis_supplements(chart, {"actual_input": {"chart_sha256": "a"}})
    assert chart == before
    return data.get("void_break_effects", [])


def test_liuyao_void_weak_supported_moving():
    chart, row, _, _ = sample()
    item, = evaluate(chart)
    assert item["status"] == "weak"
    assert item["recovery"][0]["timing_conditions"] == ["出空", "填实"]
    assert "月建克制" in item["recovery"][0]["recheck"]
    row["月建作用"]["关系"] = "受克"
    row["动静"] = "moving"
    assert evaluate(chart)[0]["status"] == "moving_void"
    row["旺衰"]["值"] = "相"
    row["月建作用"]["关系"] = "生"
    assert evaluate(chart)[0]["status"] == "supported"
    row["日破"] = {"成立": True}
    assert evaluate(chart)[0]["status"] == "restricted"


def test_liuyao_release_of_one_does_not_clear_other():
    chart, row, _, graph = sample()
    row["月破"]["成立"] = True
    row["日辰作用"]["关系"] = "生"
    row["动静"] = "moving"
    graph["动变"] = [{"参与方": ["本卦2爻", "之卦2爻"], "关系": "回头克"}]
    item, = evaluate(chart)
    assert item["status"] == "restricted"
    empty, broken = item["recovery"]
    assert "月破" in empty["recheck"] and "旬空" in broken["recheck"]
    assert broken["timing_conditions"] == ["出月"]
    assert all("回头克待核" in r["recheck"] for r in item["recovery"])
    row["旬空"]["成立"] = False
    assert evaluate(chart)[0]["flags"] == ["月破"]


def test_liuyao_support_direction_and_change_layer():
    chart, row, basic, graph = sample()
    basic["动静生克"] = [
        {"参与爻": [2, 1], "源动静": "moving", "关系": "克"},
        {"参与爻": [3, 2], "源动静": "moving", "关系": "生"}]
    graph["墓绝"] = [{"参与方": ["2爻"], "关系": "入动墓"}]
    basic["变爻"] = [dict(row, 地支="子", 动静=None, 出空={}, 填实={})]
    main, changed = evaluate(chart)
    assert main["potential"] == ["3爻动生"] and "入动墓待核" in main["limits"]
    assert main["status"] == "restricted" and not main["support"]
    assert changed["layer"] == "变爻" and changed["status"] == "pending"
    assert changed["limits"] == ["月建克制"] and not changed["potential"]
    assert not changed["recovery"][0]["timing_conditions"]


def test_liuyao_missing_or_mismatched_facts():
    chart, row, _, _ = sample()
    del row["旺衰"]
    assert evaluate(chart)[0]["status"] == "unknown"
    assert not analysis_supplements(chart, {"actual_input": {"chart_sha256": "other"}})
    row["旬空"]["成立"] = False
    assert not evaluate(chart)
