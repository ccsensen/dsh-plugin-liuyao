"""Dialogue scope fields shared with the professional tool receipt."""
PRESENTATION_SCOPE = "current_focus_separate_section"
PRESENTATION_STATEMENT = ("此盘是人生泛问下经用户点名而起的此刻关注盘：只回答此刻关注的这件事，"
                          "在叙述中点明是就此事所起之课，不作人生领域或年度证据，不必单列一节。")
ANSWER_SCOPE_EXCLUSIONS = (
    "人生或多年走势", "跨年的季节窗口", "推定婚期", "用本命盘筛日子",
)
ANSWER_SCOPE_STATEMENT = ("只回答所问的这一件事，不由此盘推人生或多年走势、给跨年季节窗口、推定婚期或用本命盘筛日子。"
                          "择日另用择日对照工具。")


def presentation_fields(context):
    """Label derived from the stored context; the stored provider result is never edited."""
    if isinstance(context, dict) and context.get("matter_scope") == "life_general":
        return {"presentation_scope": PRESENTATION_SCOPE, "presentation_statement": PRESENTATION_STATEMENT}
    return {}


def answer_scope_fields(context):
    matter = context.get("matter") if isinstance(context, dict) else None
    return {"answer_scope": {"matter": matter, "only_this_matter": True,
                             "not_from_this_chart": list(ANSWER_SCOPE_EXCLUSIONS),
                             "statement": ANSWER_SCOPE_STATEMENT}}
