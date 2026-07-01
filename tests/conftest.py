"""Shared fixtures.

`db` yields a Session joined to an outer transaction via SAVEPOINTs, so even code that calls
`session.commit()` (ingest, queue) is rolled back at teardown — tests never leave residue in the
database. Requires the Dockerized Postgres to be up (docker compose up -d db).
"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from jobhunt.db.session import engine


@pytest.fixture
def db():
    connection = engine.connect()
    trans = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        connection.close()
