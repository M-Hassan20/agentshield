from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.core.schemas import ResponseModel


class JobStatusOut(ResponseModel):
    job_id: uuid.UUID
    kind: str
    status: str
    priority: int
    attempts: int
    created_at: datetime
    run_after: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    payload: dict[str, Any]
