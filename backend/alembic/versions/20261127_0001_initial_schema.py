"""Initial AgentShield PostgreSQL schema (all 28 entities and 12 indexes).

Revision ID: 20261127_0001
Revises: None
Create Date: 2026-11-27 18:45:00+05:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from app.db.models import Base

revision: str = "20261127_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS research")
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # Full-text GIN index on JSONB event payload cast to text
    op.execute(
        "CREATE INDEX IF NOT EXISTS gin_event_payload "
        "ON event USING gin (to_tsvector('simple', payload::text))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS gin_event_payload")
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
