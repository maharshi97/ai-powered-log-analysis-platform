"""Pydantic models for request/response payloads."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class LogEntry(BaseModel):
    timestamp: datetime
    level: str
    service: str
    message: str
    trace_id: str | None = None
    span_id: str | None = None
    attributes: dict = Field(default_factory=dict)


class AnomalyDetectionRequest(BaseModel):
    service: str | None = Field(None, description="Limit analysis to a single service")
    lookback_minutes: int = Field(15, ge=1, le=1440)
    severity_filter: Literal["all", "error", "warn"] = "all"


class RootCauseHypothesis(BaseModel):
    summary: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence: list[str]
    suggested_actions: list[str]
    related_services: list[str] = Field(default_factory=list)


class AnomalyDetectionResponse(BaseModel):
    detected_at: datetime
    service: str | None
    lookback_minutes: int
    log_count: int
    error_count: int
    error_rate: float
    is_anomalous: bool
    top_error_patterns: list[dict]
    hypothesis: RootCauseHypothesis | None = None


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"]
    elasticsearch: bool
    openai: bool
    version: str
