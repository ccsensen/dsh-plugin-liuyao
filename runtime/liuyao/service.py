"""Local V2 calculate/analyze adapter. Preserve the original chart for each follow-up."""
from datetime import datetime
from hashlib import sha256
from uuid import uuid4
from time import time

from .scope import answer_scope_fields, presentation_fields

from xuanshu_mcp import calendar_input, liuyao_stateless as engine
from xuanshu_mcp.liuyao_knowledge import search_liuyao_knowledge
from . import horary_timing, reply
from .build import BUILD, LEGACY_BUILD
from .calendar_request import snapshot, validate_inquiry_day
from .errors import QueryError
from .liuyao_analysis_input import apply_matter_focus, append_frontend_analysis, validate_dialogue_timing
from .liuyao_effects import analysis_view, safe_analysis_supplements, safe_timing_annotations
from .store import encode


def bind_result(row):
    # Older SQLite records also have the full result, but their hash covered
    # only a shortened view. Rebind on read without rewriting user history.
    row["raw_hash"] = sha256(encode(row["result"]).encode()).hexdigest()
    return row


def receipt(data, conversation_id):
    data.update(conversation_id=conversation_id, created_at=time())
    bind_result(data)
    data.update(answer_scope_fields(data["context"]))
    data.update(presentation_fields(data["context"]))
    return data


def calculate(store, args, turn, source, conversation_id=None, fingerprint=None):
    context = args.pop("context").copy()
    general = context["matter_scope"] == "life_general"
    quote = context.get("user_request_quote", "").strip()
    if general and (not quote or quote not in source or not ("六爻" in quote or "liuyao" in quote.lower())):
        raise QueryError("泛问仅在本轮明确点名六爻时起卦，请提供用户原话。")
    matter = context.get("matter", "").strip() or source.strip()[:300]
    if not matter:
        raise QueryError("请在 context.matter 中说明所问事项。")
    context["matter"] = matter
    timing = context.get("timing")
    horary_timing.normalize_input(timing, "liuyao")
    stated = (timing or {}).get("stated_timeframe")
    if stated and (len(stated["quote"].strip()) < 2 or stated["quote"] not in source):
        raise QueryError("时间范围须逐字引用用户原话。", code="TIMING_QUOTE_NOT_FOUND")
    # MCP clients without host call IDs keep the existing turn_id contract.
    fingerprint = fingerprint or sha256(encode([args, context]).encode()).hexdigest()
    saved = store.previous_cast(turn, fingerprint, general)
    if saved:
        return bind_result(saved)
    clock = snapshot("liuyao", args, BUILD)
    civil = clock["resolved"]["civil"]
    with calendar_input.at(clock):
        result = engine.calculate(args["mode"], civil, clock["resolved"]["place"]["timezone"],
                                  args.get("line_values"), args.get("entropy_hex"),
                                  args.get("day_boundary", engine.DAY_BOUNDARY))
    chart = result["data"]["portable_chart"]
    table = horary_timing.build("liuyao", chart, datetime.fromisoformat(civil), timing)
    data = dict(ok=True, system="liuyao", kind="calculate", tool="liuyao_calculate_v2",
                chart_id="ly_" + uuid4().hex, context=context, result=result)
    if table is not None:
        data["timing_candidates"] = table
    if table and table.get("candidates"):
        data.update(safe_timing_annotations(chart, table, {
            "chart_id": data["chart_id"], "chart_sha256": chart.get("chart_sha256"), "matter": matter,
        }))
    data["chart_build"] = (chart.get("engine") or {}).get("build") or {"status": "unknown"}
    return store.save(receipt(data, conversation_id), "calculate", turn, fingerprint)


def analyze(store, args, turn, fingerprint=""):
    saved = store.load(args["chart_id"], chart=True)
    original = saved["result"]["data"]["portable_chart"]
    context = saved["context"]
    clock = original["actual_input"]["calendar_snapshot"]
    if clock["build"] not in (BUILD, LEGACY_BUILD):
        raise QueryError("请用生成此盘的运行版本分析。", code="VERSION_MISMATCH")
    names = args["analyses"]
    if not names or len(set(names)) != len(names):
        raise QueryError("分析项不能为空或重复")
    params = args["parameters"]
    if set(params) - set(names) - {"focus_target"}:
        raise QueryError("参数请放在本次请求的分析项内。")
    native = dict(portable_chart=original, analyses=names, parameters=params)
    timing = context.get("timing") or {}
    official = timing.get("schedule_type") == "official_release"
    timing_request = None
    if "timing_candidates" in names:
        timing_request = validate_dialogue_timing(native, context)
        if not official:
            validate_inquiry_day(clock, params)
    native, focus = apply_matter_focus(native)
    native = append_frontend_analysis(native, question=context["matter"], source="current_conversation",
                                      chart=original, focus_decision=focus)
    # Official dates replace the requested candidates only. Keep the
    # frontend's calendar evidence and citation paths available for reading.
    if official and "timing_candidates" in names:
        native["analyses"] = [k for k in native["analyses"] if k != "timing_candidates"]
        native["parameters"].pop("timing_candidates", None)
    with calendar_input.at(clock):
        result = engine.analyze(**native)
    if official and "timing_candidates" in names:
        result["data"]["analyses"]["timing_candidates"] = {
            "headline": horary_timing.OFFICIAL_HEADLINE,
            "official_schedule": timing.get("official_schedule"), "candidates": []}
    extra = safe_analysis_supplements(original, result, context, timing_request, focus)
    data = dict(ok=True, system="liuyao", kind="analyze", tool="liuyao_analyze_v2",
                chart_id=saved["chart_id"], context=context, result=result, **extra)
    # Keep the input binding private for reply checks. Older records may lack it.
    receipt(data, saved.get("conversation_id"))
    data["_review_request"] = args
    return with_analysis(store.save(data, "analyze", turn, fingerprint))


def with_analysis(row):
    public = {k: v for k, v in row.items() if k != "_review_request"}
    return {**public, **analysis_view(public)}


def review(store, args, source):
    saved = store.load(args["record_id"])
    row = with_analysis(saved)
    if "_review_request" in saved:
        row["arguments"] = saved["_review_request"]
    base = store.load(row["chart_id"], chart=True)
    envelope = {"results": [base] if row["kind"] == "calculate" else [base, row]}
    question = source or row["context"]["matter"]
    text = reply.checked_hexagram_names(args["text"], envelope)
    text = reply.checked_line_names(text, reply.line_values(envelope), question)
    text = reply.checked_reply(text, envelope, question, followup=True)
    return {"ok": True, "chart_id": row["chart_id"], "text": text, "changed": text != args["text"]}


def execute(store, req):
    name, args = req["name"], req["args"]
    source, turn = req["source"], req["turn"]
    fingerprint = ""
    if req.get("call_id") and name in ("liuyao_calculate_v2", "liuyao_analyze_v2"):
        kind = "calculate" if name == "liuyao_calculate_v2" else "analyze"
        fingerprint, prior = store.previous_call(turn, kind, req["call_id"], args)
        if prior is not None:
            return bind_result(prior) if kind == "calculate" else with_analysis(prior)
    if name == "liuyao_calculate_v2":
        return calculate(store, args, turn, source, req.get("session_id"), fingerprint)
    if name == "liuyao_analyze_v2":
        return analyze(store, args, turn, fingerprint)
    if name == "liuyao__history":
        return {"ok": True, "records": store.history(args.get("chart_id"), args.get("limit", 10))}
    if name == "liuyao__result_read":
        return with_analysis(bind_result(store.load(args["record_id"])))
    if name == "liuyao__check_reply":
        return review(store, args, source)
    if name == "liuyao__evidence":
        row = store.load(args["chart_id"], chart=True)
        return {"ok": True, "chart_id": row["chart_id"], "matter": row["context"]["matter"],
                "evidence": search_liuyao_knowledge(query=args["query"], domain=args.get("domain"))}
    raise QueryError("未知工具。")
