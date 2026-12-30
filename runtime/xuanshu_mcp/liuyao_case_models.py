"""Inputs for binding a Liuyao question, casting trace and frozen chart."""

from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from .liuyao_coin_cast import CastingTrace
from .liuyao_question_models import FrozenInput, RequestKey, Text, Timestamp


class CastTiming(FrozenInput):
    time_source: Literal["question_proposed", "user_specified", "server_received"]
    user_specified_at: Timestamp | None = None
    calculation_timezone: Literal["Etc/GMT-8"] = "Etc/GMT-8"

    @model_validator(mode="after")
    def source_has_exact_fields(self) -> CastTiming:
        if self.time_source == "user_specified" and self.user_specified_at is None:
            raise ValueError("user_specified起卦必须保存用户指定时刻")
        if self.time_source != "user_specified" and self.user_specified_at is not None:
            raise ValueError("只有user_specified来源可以携带user_specified_at")
        return self


class CreateCast(FrozenInput):
    request_id: RequestKey
    question_id: RequestKey
    trace: CastingTrace
    timing: CastTiming

    @model_validator(mode="after")
    def trace_matches_time_source(self) -> CreateCast:
        validate_trace_time_source(self.trace, self.timing)
        return self


class FollowUp(FrozenInput):
    request_id: RequestKey
    cast_id: RequestKey
    question: Text
    additional_facts: tuple[Text, ...] = ()


class CreateReport(FrozenInput):
    """Freeze one deterministic interpretation of an existing frozen cast.

    ``yongshen`` is explicit because the current engine must not infer a
    traditional focus from free text or from a scene label.
    """

    request_id: RequestKey
    cast_id: RequestKey
    yongshen: Text


class Recast(FrozenInput):
    request_id: RequestKey
    parent_cast_id: RequestKey
    explicit_recast: Literal[True]
    reason: Text
    trace: CastingTrace
    timing: CastTiming

    @model_validator(mode="after")
    def trace_matches_time_source(self) -> Recast:
        validate_trace_time_source(self.trace, self.timing)
        return self


def validate_trace_time_source(trace: CastingTrace, timing: CastTiming) -> None:
    if trace.source == "server_sample" and timing.time_source != "server_received":
        raise ValueError("服务端抽样的有效时刻必须来自首次服务端接收时刻")
    if trace.source != "server_sample" and timing.time_source == "server_received":
        raise ValueError("手工硬币或爻值必须使用问题提出或用户指定时刻")
