"""Shared strict Pydantic v2 base models, error envelope, and pagination constants."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200
MAX_PAGE_OFFSET = 100_000

ObjectiveChoice = Literal["benchmark", "business"]


class StrictRequestModel(BaseModel):
    """Base schema for all API request bodies: forbids any unknown fields."""

    model_config = ConfigDict(extra="forbid")


class StrictResponseModel(BaseModel):
    """Base schema for all API response payloads: explicit allow-list only."""

    model_config = ConfigDict(extra="forbid")


class ErrorDetail(StrictResponseModel):
    """Single validation or field error item inside the unified error envelope."""

    loc: list[str]
    msg: str
    type: str


class ErrorResponse(StrictResponseModel):
    """Unified error response model emitted by all API error handlers."""

    detail: str
    errors: list[ErrorDetail] | None = Field(default=None)
