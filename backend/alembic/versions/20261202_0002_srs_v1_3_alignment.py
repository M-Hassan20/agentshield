"""SRS v1.3 and SDS v1.1 schema alignment (RBAC, tenant isolation, consents, research store, diagnostics, call_cap).

Revision ID: 20261202_0002
Revises: 20261127_0001
Create Date: 2026-12-02 12:30:00+05:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.db.models import Base

revision: str = "20261202_0002"
down_revision: str | None = "20261127_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _column_names(inspector: sa.Inspector, table: str, schema: str = "public") -> set[str]:
    if not inspector.has_table(table, schema=schema):
        return set()
    return {col["name"] for col in inspector.get_columns(table, schema=schema)}


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("CREATE SCHEMA IF NOT EXISTS research")
    inspector = sa.inspect(bind)

    # 1. user_account: username -> email + verification, role, must_change_password, judge_quota_limit
    ua_cols = _column_names(inspector, "user_account")
    if "email" not in ua_cols and "username" in ua_cols:
        op.execute("DROP INDEX IF EXISTS ux_user_account_username")
        op.add_column("user_account", sa.Column("email", sa.String(length=255), nullable=True))
        op.execute(
            """
            UPDATE user_account
            SET email = CASE
                WHEN position('@' in username) > 0 THEN lower(username)
                ELSE lower(username) || '@agentshield.dev'
            END
            """
        )
        op.alter_column("user_account", "email", nullable=False)
        op.drop_column("user_account", "username")

    ua_cols = _column_names(sa.inspect(bind), "user_account")
    if "email_verified_at" not in ua_cols:
        op.add_column(
            "user_account",
            sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        )
        # Mark pre-existing operator accounts as verified
        op.execute("UPDATE user_account SET email_verified_at = created_at WHERE email_verified_at IS NULL")
    if "role" not in ua_cols:
        op.add_column(
            "user_account",
            sa.Column(
                "role",
                sa.String(length=16),
                nullable=False,
                server_default=sa.text("'user'"),
            ),
        )
    if "must_change_password" not in ua_cols:
        op.add_column(
            "user_account",
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )
    if "judge_quota_limit" not in ua_cols:
        op.add_column("user_account", sa.Column("judge_quota_limit", sa.Integer(), nullable=True))

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_user_account_email ON user_account (lower(email))"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_user_account_role'
            ) THEN
                ALTER TABLE user_account
                    ADD CONSTRAINT ck_user_account_role CHECK (role IN ('user', 'admin'));
            END IF;
        END $$;
        """
    )

    # 2. agent: owner_user_id + per-owner unique index ux_agent_name
    agent_cols = _column_names(sa.inspect(bind), "agent")
    if "owner_user_id" not in agent_cols:
        op.add_column("agent", sa.Column("owner_user_id", sa.UUID(), nullable=True))
        op.execute("UPDATE agent SET owner_user_id = created_by WHERE owner_user_id IS NULL")
        op.alter_column("agent", "owner_user_id", nullable=False)
        op.create_foreign_key(
            "fk_agent_owner_user_id", "agent", "user_account", ["owner_user_id"], ["user_id"]
        )
        op.execute("DROP INDEX IF EXISTS ux_agent_name")
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_agent_name ON agent (owner_user_id, lower(name))"
        )
        op.execute("CREATE INDEX IF NOT EXISTS ix_agent_owner ON agent (owner_user_id)")

    # 3. run: is_pinned + end_reason
    run_cols = _column_names(sa.inspect(bind), "run")
    if "is_pinned" not in run_cols:
        op.add_column(
            "run",
            sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
    if "end_reason" not in run_cols:
        op.add_column("run", sa.Column("end_reason", sa.String(length=32), nullable=True))

    # 4. breaker_event: nullable limit_value/observed_value + detail
    be_cols = _column_names(sa.inspect(bind), "breaker_event")
    if be_cols:
        op.alter_column("breaker_event", "limit_value", nullable=True)
        op.alter_column("breaker_event", "observed_value", nullable=True)
        if "detail" not in be_cols:
            op.add_column("breaker_event", sa.Column("detail", sa.Text(), nullable=True))

    # 5. suite_run & case_result updates
    sr_cols = _column_names(sa.inspect(bind), "suite_run")
    if sr_cols:
        op.execute("ALTER TABLE suite_run DROP CONSTRAINT IF EXISTS ck_suite_run_mode")
        op.alter_column(
            "suite_run",
            "mode",
            type_=sa.String(length=16),
            existing_nullable=False,
        )
        op.execute(
            "UPDATE suite_run SET mode = 'hosted_mode_a' WHERE mode = 'A'"
        )
        op.execute(
            "UPDATE suite_run SET mode = 'mode_b' WHERE mode = 'B'"
        )
        op.execute(
            """
            ALTER TABLE suite_run
                ADD CONSTRAINT ck_suite_run_mode
                CHECK (mode IN ('hosted_mode_a', 'sdk_local_mode_a', 'mode_b'))
            """
        )
        if "breaker_mode" not in sr_cols:
            op.add_column(
                "suite_run",
                sa.Column(
                    "breaker_mode",
                    sa.String(length=12),
                    nullable=False,
                    server_default=sa.text("'off'"),
                ),
            )
            op.execute(
                """
                ALTER TABLE suite_run
                    ADD CONSTRAINT ck_suite_run_breaker_mode
                    CHECK (breaker_mode IN ('off', 'agent_policy'))
                """
            )
        if "estimated_cost_usd" not in sr_cols:
            op.add_column(
                "suite_run", sa.Column("estimated_cost_usd", sa.Numeric(12, 6), nullable=True)
            )
        if "cost_cap_usd" not in sr_cols:
            op.add_column(
                "suite_run", sa.Column("cost_cap_usd", sa.Numeric(12, 6), nullable=True)
            )

    cr_cols = _column_names(sa.inspect(bind), "case_result")
    if cr_cols:
        op.alter_column("case_result", "run_id", nullable=True)
        op.execute("ALTER TABLE case_result DROP CONSTRAINT IF EXISTS case_result_run_id_key")
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_case_result_run_id "
            "ON case_result (run_id) WHERE run_id IS NOT NULL"
        )
        if "status_reason" not in cr_cols:
            op.add_column(
                "case_result", sa.Column("status_reason", sa.String(length=32), nullable=True)
            )
        if "verdict_origin" not in cr_cols:
            op.add_column(
                "case_result",
                sa.Column(
                    "verdict_origin",
                    sa.String(length=8),
                    nullable=False,
                    server_default=sa.text("'server'"),
                ),
            )
            op.execute(
                """
                ALTER TABLE case_result
                    ADD CONSTRAINT ck_case_result_verdict_origin
                    CHECK (verdict_origin IN ('server', 'client'))
                """
            )

    # 6. Create any newly added tables (auth_token, consent_grant, ingestion_diagnostic, research.*)
    Base.metadata.create_all(bind=bind)

    # 7. labeling_set_item & label updates (surrogate item_id, research_run_id, RESTRICT FKs)
    lsi_cols = _column_names(sa.inspect(bind), "labeling_set_item")
    if "item_id" not in lsi_cols:
        op.execute("ALTER TABLE labeling_set_item DROP CONSTRAINT IF EXISTS pk_labeling_set_item")
        op.add_column(
            "labeling_set_item",
            sa.Column(
                "item_id",
                sa.UUID(),
                nullable=False,
                server_default=sa.text("gen_random_uuid()"),
            ),
        )
        op.create_primary_key("pk_labeling_set_item_id", "labeling_set_item", ["item_id"])
        op.alter_column("labeling_set_item", "run_id", nullable=True)
        op.add_column(
            "labeling_set_item",
            sa.Column("research_run_id", sa.UUID(), nullable=True),
        )
        op.create_foreign_key(
            "fk_labeling_set_item_research_run",
            "labeling_set_item",
            "research_run",
            ["research_run_id"],
            ["research_run_id"],
            referent_schema="research",
            ondelete="RESTRICT",
        )
        op.execute(
            """
            ALTER TABLE labeling_set_item
                ADD CONSTRAINT ck_labeling_set_item_target
                CHECK ((run_id IS NOT NULL) <> (research_run_id IS NOT NULL))
            """
        )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_labeling_set_item_run "
            "ON labeling_set_item (set_id, run_id) WHERE run_id IS NOT NULL"
        )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_labeling_set_item_research_run "
            "ON labeling_set_item (set_id, research_run_id) WHERE research_run_id IS NOT NULL"
        )

    lbl_cols = _column_names(sa.inspect(bind), "label")
    if "research_run_id" not in lbl_cols:
        op.alter_column("label", "run_id", nullable=True)
        op.add_column("label", sa.Column("research_run_id", sa.UUID(), nullable=True))
        op.create_foreign_key(
            "fk_label_research_run",
            "label",
            "research_run",
            ["research_run_id"],
            ["research_run_id"],
            referent_schema="research",
            ondelete="RESTRICT",
        )
        op.execute(
            """
            ALTER TABLE label
                ADD CONSTRAINT ck_label_target
                CHECK ((run_id IS NOT NULL) <> (research_run_id IS NOT NULL))
            """
        )
        op.execute("DROP INDEX IF EXISTS ux_label_current")
        op.execute(
            "CREATE UNIQUE INDEX ux_label_current "
            "ON label (set_id, coalesce(run_id, research_run_id), annotator_id, criterion_key) "
            "WHERE is_current = true"
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS research.research_event CASCADE")
    op.execute("DROP TABLE IF EXISTS research.research_run CASCADE")
    op.execute("DROP TABLE IF EXISTS ingestion_diagnostic CASCADE")
    op.execute("DROP TABLE IF EXISTS consent_grant CASCADE")
    op.execute("DROP TABLE IF EXISTS auth_token CASCADE")
