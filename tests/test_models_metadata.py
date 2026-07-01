"""Sanity: ORM metadata is importable and the migration covers every mapped table."""

import ast
from pathlib import Path

from jobhunt.db import models  # noqa: F401 - register tables
from jobhunt.db.base import Base


def test_expected_tables_registered():
    expected = {
        "resumes",
        "jobs",
        "job_scores",
        "applications",
        "application_events",
        "screening_answers",
        "scrape_runs",
        "task_queue",
        "audit_log",
    }
    assert expected <= set(Base.metadata.tables)


def test_initial_migration_creates_all_tables():
    migration = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0001_initial.py"
    src = migration.read_text(encoding="utf-8")
    created = {
        node.args[0].value
        for node in ast.walk(ast.parse(src))
        if isinstance(node, ast.Call)
        and getattr(node.func, "attr", None) == "create_table"
        and node.args
        and isinstance(node.args[0], ast.Constant)
    }
    assert set(Base.metadata.tables) <= created
