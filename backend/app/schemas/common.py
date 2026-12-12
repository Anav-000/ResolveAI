"""Standard API response and error envelope schemas."""

from datetime import datetime, timezone
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from app.core.logging import request_id_ctx

T = TypeVar("T")


class ResponseMeta(BaseModel):
    """Metadata attached to every API response."""

    request_id: str | None = Field(default=None)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ErrorDetail(BaseModel):
    """Structured error information for failed requests."""

    code: str
    message: str
    details: Any = None


class ApiResponse(BaseModel, Generic[T]):
    """Consistent top-level response envelope for all API endpoints."""

    status: Literal["success", "error"]
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


def success_response(data: T) -> ApiResponse[T]:
    """Build a standardized success response envelope."""
    return ApiResponse(
        status="success",
        data=data,
        error=None,
        meta=ResponseMeta(request_id=request_id_ctx.get()),
    )


def error_response(code: str, message: str, details: Any = None) -> ApiResponse[None]:
    """Build a standardized error response envelope."""
    return ApiResponse(
        status="error",
        data=None,
        error=ErrorDetail(code=code, message=message, details=details),
        meta=ResponseMeta(request_id=request_id_ctx.get()),
    )
