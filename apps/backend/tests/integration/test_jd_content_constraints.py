"""JD 內容關係的資料庫約束，獨立於保存用例。"""

from uuid import UUID

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from caliburn.modules.job_description.application.errors import (
    JobDescriptionConcurrencyError,
)
from caliburn.modules.job_description.infrastructure.persistence.errors import (
    translate_persistence_error,
)
from tests.integration.content_scenarios import (
    D1,
    T1,
)
from tests.integration.content_support import content_rows, seed_root


@pytest.mark.parametrize(
    "table, predicate",
    [
        ("duties", "TRUE"),
        ("knowledge", "TRUE"),
        ("skills", "TRUE"),
        ("job_tasks", "duty_id=:duty_id"),
        ("task_outcomes", "task_id=:task_id"),
        ("task_requirements", "task_id=:task_id"),
        ("attitudes", "TRUE"),
        ("supplementary_notes", "TRUE"),
    ],
)
def test_position_constraints_reject_duplicates_at_statement_end(
    pg_engine: Engine, jd_workspace_id: UUID, table: str, predicate: str
) -> None:
    seed_root(pg_engine, jd_workspace_id)
    with pg_engine.begin() as connection, pytest.raises(IntegrityError) as caught:
        connection.execute(
            text(f"UPDATE {table} SET position=0 WHERE {predicate}"),
            {"duty_id": D1, "task_id": T1},
        )
    translated = translate_persistence_error(
        caught.value, commit_status="not_committed"
    )
    assert isinstance(translated, JobDescriptionConcurrencyError)
    assert translated.reason == "order"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE job_tasks SET duty_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE task_knowledge SET knowledge_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE task_skills SET skill_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE task_outcomes SET task_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE task_requirements SET task_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE attitudes "
        "SET job_description_id='00000000-0000-0000-0000-000000000999'",
        "UPDATE supplementary_notes "
        "SET job_description_id='00000000-0000-0000-0000-000000000999'",
    ],
)
def test_content_identity_constraints_reject_invalid_rows(
    pg_engine: Engine, jd_workspace_id: UUID, statement: str
) -> None:
    seed_root(pg_engine, jd_workspace_id)
    before = content_rows(pg_engine)
    with pg_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text(statement))
        connection.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert content_rows(pg_engine) == before


@pytest.mark.parametrize("table", ["duties", "job_tasks", "knowledge", "skills"])
def test_database_names_preserve_raw_uniqueness_without_casefold_columns(
    pg_engine: Engine, jd_workspace_id: UUID, table: str
) -> None:
    seed_root(pg_engine, jd_workspace_id)
    with pg_engine.begin() as connection:
        identities = tuple(
            connection.scalars(text(f"SELECT id FROM {table} ORDER BY id"))
        )
        for identity, name in zip(identities, ("Straße", " STRASSE "), strict=True):
            connection.execute(
                text(f"UPDATE {table} SET name=:name WHERE id=:id"),
                {"id": identity, "name": name},
            )
        connection.execute(text(f"SET CONSTRAINTS uq_{table}_name IMMEDIATE"))
    with pg_engine.connect() as connection:
        assert set(connection.scalars(text(f"SELECT name FROM {table}"))) == {
            "Straße",
            " STRASSE ",
        }
    before = content_rows(pg_engine)
    with pg_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text(f"UPDATE {table} SET name='same raw value'"))
        connection.execute(text(f"SET CONSTRAINTS uq_{table}_name IMMEDIATE"))
    assert content_rows(pg_engine) == before
