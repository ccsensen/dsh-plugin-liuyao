"""Stable domain errors exposed by adapters and MCP tools."""


class DivinationError(Exception):
    """Base error carrying a stable public code."""

    code = "CALCULATION_FAILED"

    def __init__(self, message: str, *, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class InvalidInputError(DivinationError):
    """The caller supplied invalid parameters."""

    code = "INVALID_INPUT"


class EngineUnavailableError(DivinationError):
    """A requested optional engine is not installed or configured."""

    code = "ENGINE_UNAVAILABLE"


class CalculationError(DivinationError):
    """An engine loaded but could not calculate the requested chart."""

    code = "CALCULATION_FAILED"
