"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "resumes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("is_master", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("file_path", sa.Text()),
        sa.Column("raw_text", sa.Text()),
        sa.Column("parsed", JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
    )

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.String(32), nullable=False, server_default="linkedin"),
        sa.Column("external_id", sa.String(128)),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=False),
        sa.Column("company_url", sa.Text()),
        sa.Column("location", sa.Text()),
        sa.Column("remote_type", sa.String(16)),
        sa.Column("employment_type", sa.String(64)),
        sa.Column("seniority", sa.String(64)),
        sa.Column("salary_min", sa.Numeric(12, 2)),
        sa.Column("salary_max", sa.Numeric(12, 2)),
        sa.Column("salary_currency", sa.String(8)),
        sa.Column("description_raw", sa.Text()),
        sa.Column("description_text", sa.Text()),
        sa.Column("easy_apply", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("apply_url", sa.Text()),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("raw_payload", JSONB()),
        sa.Column("pipeline_status", sa.String(16), nullable=False, server_default="discovered"),
        sa.Column("interest", sa.String(16), nullable=False, server_default="undecided"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.UniqueConstraint("source", "fingerprint", name="uq_jobs_source_fingerprint"),
        sa.UniqueConstraint("source", "external_id", name="uq_jobs_source_external_id"),
    )
    op.create_index("ix_jobs_company", "jobs", ["company"])
    op.create_index("ix_jobs_pipeline_status", "jobs", ["pipeline_status"])
    op.create_index("ix_jobs_interest", "jobs", ["interest"])
    op.create_index("ix_jobs_posted_at", "jobs", ["posted_at"])

    op.create_table(
        "job_scores",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resume_id", sa.Uuid(), sa.ForeignKey("resumes.id"), nullable=False),
        sa.Column("overall_score", sa.Integer()),
        sa.Column("bucket", sa.String(16), nullable=False),
        sa.Column("sub_scores", JSONB()),
        sa.Column("dealbreakers", JSONB()),
        sa.Column("rationale", sa.Text()),
        sa.Column("model_used", sa.String(64)),
        sa.Column("prompt_version", sa.String(64)),
        sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("scored_at", sa.DateTime(timezone=True), server_default=_NOW),
    )
    op.create_index(
        "uq_job_scores_latest",
        "job_scores",
        ["job_id", "resume_id"],
        unique=True,
        postgresql_where=sa.text("is_latest"),
    )

    op.create_table(
        "applications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resume_id", sa.Uuid(), sa.ForeignKey("resumes.id")),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("apply_method", sa.String(16), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.UniqueConstraint("job_id", name="uq_applications_job_id"),
    )

    op.create_table(
        "application_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "application_id",
            sa.Uuid(),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_status", sa.String(16)),
        sa.Column("to_status", sa.String(16), nullable=False),
        sa.Column("detail", JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
    )

    op.create_table(
        "screening_answers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(32)),
        sa.Column("answer_text", sa.Text()),
        sa.Column("source", sa.String(16)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
    )

    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("search_params", JSONB()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("jobs_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_new", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
    )

    op.create_table(
        "task_queue",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task_type", sa.String(32), nullable=False),
        sa.Column("payload", JSONB()),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("locked_at", sa.DateTime(timezone=True)),
        sa.Column("locked_by", sa.String(64)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW),
    )
    op.create_index("ix_task_queue_claim", "task_queue", ["status", "scheduled_at"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor", sa.String(16), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32)),
        sa.Column("target_id", sa.String(64)),
        sa.Column("detail", JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW),
    )


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_index("ix_task_queue_claim", table_name="task_queue")
    op.drop_table("task_queue")
    op.drop_table("scrape_runs")
    op.drop_table("screening_answers")
    op.drop_table("application_events")
    op.drop_table("applications")
    op.drop_index("uq_job_scores_latest", table_name="job_scores")
    op.drop_table("job_scores")
    op.drop_index("ix_jobs_posted_at", table_name="jobs")
    op.drop_index("ix_jobs_interest", table_name="jobs")
    op.drop_index("ix_jobs_pipeline_status", table_name="jobs")
    op.drop_index("ix_jobs_company", table_name="jobs")
    op.drop_table("jobs")
    op.drop_table("resumes")
