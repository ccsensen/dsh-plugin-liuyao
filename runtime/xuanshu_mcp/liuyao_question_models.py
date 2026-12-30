"""Versioned Liuyao inquiry inputs without casting or interpretation."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("文本不能为空白")
    return value


def _timestamp_input(value: object) -> object:
    if not isinstance(value, (str, datetime)):
        raise ValueError("时间必须为含UTC偏移的ISO时间，不接受数字时间戳")
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(
                value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
            )
        except ValueError as exc:
            raise ValueError("时间必须为含UTC偏移的ISO时间") from exc
        if parsed.utcoffset() is None:
            raise ValueError("时间必须包含明确的UTC偏移")
    return value


Text = Annotated[str, Field(min_length=1, max_length=10000), AfterValidator(_not_blank)]
ShortText = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_not_blank)]
RequestKey = Annotated[str, Field(min_length=1, max_length=128), AfterValidator(_not_blank)]
Timestamp = Annotated[AwareDatetime, BeforeValidator(_timestamp_input)]


class FrozenInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SubjectContext(FrozenInput):
    consultation: Literal["self", "proxy"]
    querent: ShortText
    event_subject: ShortText
    relationship: ShortText


class JobApplicationDetails(FrozenInput):
    scene: Literal["job_application"]
    application: Text


class TaskCompletionDetails(FrozenInput):
    scene: Literal["task_completion"]
    task: Text


class PaymentTradeDetails(FrozenInput):
    scene: Literal["payment_trade"]
    transaction_or_obligation: Text
    querent_role: Literal["payee", "payer", "buyer", "seller", "other"]
    counterparty: ShortText


class RelationshipCommunicationDetails(FrozenInput):
    scene: Literal["relationship_communication"]
    other_party: ShortText
    communication_event: Text


class LostItemDetails(FrozenInput):
    scene: Literal["lost_item"]
    item: ShortText
    last_confirmed: Text
    searched_areas: tuple[Text, ...]

    @model_validator(mode="after")
    def searched_areas_are_present(self) -> LostItemDetails:
        if not self.searched_areas:
            raise ValueError("失物问事必须记录至少一项已查范围")
        return self


class TravelDetails(FrozenInput):
    scene: Literal["travel"]
    itinerary: Text
    planned_window: Text
    known_constraints: tuple[Text, ...] = ()


SceneDetails = Annotated[
    JobApplicationDetails
    | TaskCompletionDetails
    | PaymentTradeDetails
    | RelationshipCommunicationDetails
    | LostItemDetails
    | TravelDetails,
    Field(discriminator="scene"),
]


class QuestionTiming(FrozenInput):
    question_proposed_at: Timestamp
    question_proposed_source: Literal["user_supplied", "frontend_captured"]
    frontend_captured_at: Timestamp | None = None

    @model_validator(mode="after")
    def frontend_source_has_matching_timestamp(self) -> QuestionTiming:
        if self.question_proposed_source == "frontend_captured":
            if self.frontend_captured_at is None:
                raise ValueError("前端采集来源必须保存frontend_captured_at")
            if self.frontend_captured_at != self.question_proposed_at:
                raise ValueError("前端采集来源的两个时刻必须表示同一瞬间")
        return self


class Inquiry(FrozenInput):
    question_text: Text
    subject: SubjectContext
    scene_details: SceneDetails
    known_facts: tuple[Text, ...] = ()
    outcome_criterion: Text
    observation_deadline: Timestamp
    timing: QuestionTiming
    recording_mode: Literal["prospective", "retrospective", "simulated"]

    @model_validator(mode="after")
    def deadline_follows_question(self) -> Inquiry:
        if self.observation_deadline <= self.timing.question_proposed_at:
            raise ValueError("观察截止时间必须晚于问题提出时刻")
        return self


class LiuyaoProspectiveEnrollment(FrozenInput):
    """Explicit consent and provenance for a prospective real-user pilot."""

    sample_origin: Literal[
        "user_supplied_real",
        "development_fixture",
        "historical_record",
        "model_generated",
    ]
    consented_at: Timestamp
    consent_text: Text
    scope: Literal["inquiry_analysis_followup_feedback"] = (
        "inquiry_analysis_followup_feedback"
    )
    local_storage: Literal[True]
    model_processing: Literal[True]
    data_minimized: Literal[True]
    question_subject_and_criterion_confirmed: Literal[True]
    short_term_follow_up_authorized: Literal[True]
    user_confirmed: Literal[True]


class CreateQuestion(FrozenInput):
    request_id: RequestKey
    inquiry: Inquiry
    prospective_enrollment: LiuyaoProspectiveEnrollment | None = None
    parent_question_id: RequestKey | None = None
    revision_reason: Text | None = None

    @model_validator(mode="after")
    def revision_fields_are_paired(self) -> CreateQuestion:
        if bool(self.parent_question_id) != bool(self.revision_reason):
            raise ValueError("问事更正必须同时引用上一版本并说明原因")
        if self.prospective_enrollment is not None and self.inquiry.recording_mode != "prospective":
            raise ValueError("真实用户试点登记只适用于prospective问事")
        return self
