"""Response schema for GET /api/v1/health."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"] = Field(description="Overall service status")
    database: Literal["ok", "unavailable"]
    ocr_engine: Literal["ok", "unavailable", "not_implemented"]
    version: str = Field(examples=["0.1.0"])
