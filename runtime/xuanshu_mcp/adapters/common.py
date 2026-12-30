"""Shared adapter helpers."""

from __future__ import annotations

import io
from collections.abc import Callable
from contextlib import redirect_stdout
from typing import Any, TypeVar

from .. import __version__
from ..models import EngineInfo, RequestInfo, ResultEnvelope
from ..serialization import json_safe

T = TypeVar("T")


def captured_call(call: Callable[[], T]) -> tuple[T, list[str]]:
    """Capture legacy print output so it cannot corrupt MCP stdio."""

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        result = call()
    lines = [line for line in buffer.getvalue().splitlines() if line.strip()]
    return result, lines


def selected_summary(chart: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    """Select useful high-level values from a mapping-like chart."""

    safe = json_safe(chart)
    if not isinstance(safe, dict):
        return {"result_type": type(chart).__name__}
    return {key: safe[key] for key in keys if key in safe}


def envelope(
    *,
    system: str,
    engine_name: str,
    engine_version: str,
    effective_datetime: str,
    timezone: str,
    method: str,
    question: str | None,
    options: dict[str, Any],
    summary: dict[str, Any],
    chart: Any,
    trace: list[Any] | None = None,
    warnings: list[str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> ResultEnvelope:
    """Build the shared contract and validate it before returning."""

    return ResultEnvelope(
        system=system,  # type: ignore[arg-type]
        engine=EngineInfo(
            name=engine_name,
            version=engine_version,
            adapter_version=__version__,
        ),
        request=RequestInfo(
            effective_datetime=effective_datetime,
            timezone=timezone,
            method=method,
            question=question,
            options=json_safe(options),
        ),
        summary=json_safe(summary),
        chart=json_safe(chart),
        trace=json_safe(trace or []),
        warnings=warnings or [],
        provenance=provenance or {},
    )


def question_warning(question: str | None) -> list[str]:
    """Clarify that a question is interpretive context, not an algorithm input."""

    if not question:
        return []
    return ["question 仅供模型解读，不参与确定性排盘计算。"]
