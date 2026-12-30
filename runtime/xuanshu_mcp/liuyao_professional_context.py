"""Minimal professional inputs for stateless use and timing analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from .liuyao_question_models import FrozenInput, ShortText, Text, Timestamp


class ProfessionalSubject(FrozenInput):
    consultation: Literal["self", "proxy"]
    querent: ShortText | None = None
    event_subject: ShortText | None = None
    relationship: ShortText | None = None


class ProfessionalScene(FrozenInput):
    scene: Literal[
        "self_inquiry",
        "job_application",
        "task_completion",
        "payment_trade",
        "relationship_communication",
        "lost_item",
        "travel",
    ]


class ProfessionalUseInquiry(FrozenInput):
    subject: ProfessionalSubject
    scene_details: ProfessionalScene


class ProfessionalTimingInquiry(ProfessionalUseInquiry):
    question_time: Timestamp
    window_end: Timestamp
    event_condition: Text | None = None

    @model_validator(mode="after")
    def window_follows_chart(self) -> ProfessionalTimingInquiry:
        if self.window_end <= self.question_time:
            raise ValueError("应期窗口终点必须晚于原盘时间")
        return self
