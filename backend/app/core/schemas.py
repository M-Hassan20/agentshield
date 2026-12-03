from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class StrictRequestModel(BaseModel):
    """Base model for all inbound request bodies; rejects unknown fields to prevent mass assignment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseModel(BaseModel):
    """Base model for outbound DTOs; never exposes internal ORM state unless explicitly declared."""

    model_config = ConfigDict(from_attributes=True)
