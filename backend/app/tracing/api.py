"""Public facade for the Tracing module.

Other backend modules must import strictly from `app.tracing.api`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.tracing.service import (
    CostCalculator,
    IngestionService,
    Redactor,
    RunAssembler,
    TraceQueryService,
)


def get_router() -> APIRouter:
    from app.tracing.router import router

    return router


__all__ = [
    "CostCalculator",
    "IngestionService",
    "Redactor",
    "RunAssembler",
    "TraceQueryService",
    "get_router",
]
