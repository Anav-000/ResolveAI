"""Schemas for liveness and readiness health endpoints."""

from typing import Literal

from pydantic import BaseModel


class LivenessData(BaseModel):
    """Response payload for /api/v1/health/live."""

    status: Literal["alive"]
    service: str
    version: str
    environment: str


class DatabaseCheckStatus(BaseModel):
    """Database connectivity diagnostic details."""

    connected: bool
    dialect: str
    latency_ms: float
    error: str | None = None


class ReadinessData(BaseModel):
    """Response payload for /api/v1/health/ready."""

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    environment: str
    database: DatabaseCheckStatus
