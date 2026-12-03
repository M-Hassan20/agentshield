"""Public facade for the Jobs module.

Other backend modules must import strictly from `app.jobs.api`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.jobs.service import JobQueue


def get_router() -> APIRouter:
    from app.jobs.router import router

    return router


__all__ = ["JobQueue", "get_router"]
