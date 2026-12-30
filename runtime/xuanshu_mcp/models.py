"""Shared JSON contracts for all divination systems."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class EngineInfo(BaseModel):
    """Version and provenance for the deterministic engine."""

    model_config = ConfigDict(extra="forbid")

    name: str
    version: str = "unknown"
    adapter_version: str


class RequestInfo(BaseModel):
    """Normalized inputs that materially affect a chart."""

    model_config = ConfigDict(extra="forbid")

    effective_datetime: str
    timezone: str
    method: str
    question: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class ResultEnvelope(BaseModel):
    """Stable success response shared by all tools."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    schema_version: Literal["1.0"] = "1.0"
    system: Literal["liuyao"]
    engine: EngineInfo
    request: RequestInfo
    summary: dict[str, Any] = Field(default_factory=dict)
    chart: dict[str, Any] | list[Any]
    trace: list[Any] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    """Stable error response; safe to expose to a model or CLI user."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[False] = False
    schema_version: Literal["1.0"] = "1.0"
    system: Literal["liuyao"]
    error: dict[str, str]
