"""Single mapping from exceptions to the contracts ApiError, CLI exit code and HTTP status."""
from __future__ import annotations

from pydantic import ValidationError

from energytwin.contracts import ApiError, EnergyTwinError


def to_error(exc: Exception) -> tuple[ApiError, int, int]:
    """Return (error object, CLI exit code, HTTP status)."""
    if isinstance(exc, EnergyTwinError):
        return ApiError(code=exc.code, message=exc.message, details=exc.details), \
            exc.exit_code, exc.http_status
    if isinstance(exc, FileNotFoundError):
        return ApiError(code="not_found", message=str(exc)), 3, 404
    if isinstance(exc, ValidationError):
        details = {"errors": exc.errors(include_url=False, include_context=False)}
        return ApiError(code="invalid_input", message="validation failed", details=details), 2, 400
    if isinstance(exc, ValueError):  # includes json.JSONDecodeError
        return ApiError(code="invalid_input", message=str(exc)), 2, 400
    return ApiError(code="unexpected", message=f"{type(exc).__name__}: {exc}"), 1, 500
