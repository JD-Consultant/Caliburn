"""短碼映射表的資料庫約束。"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from caliburn.modules.model_references import ReferenceTarget
from caliburn.modules.model_references.persistence import SqlAlchemyModelReferences
from caliburn.shared.infrastructure.persistence.database import create_session_factory


@pytest.mark.parametrize(
    "violation", ["duplicate", "unknown_kind", "unknown_workspace"]
)
def test_database_constraints_reject_invalid_mapping(
    pg_engine: Engine, jd_workspace_id: UUID, violation: str
) -> None:
    references = SqlAlchemyModelReferences(create_session_factory(pg_engine))
    target = ReferenceTarget("task", uuid4())
    saved = references.get_or_create_refs(jd_workspace_id, [target])

    with pytest.raises(IntegrityError):
        with pg_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO model_references "
                    "(workspace_id, resource_kind, resource_id) "
                    "VALUES (:workspace, :kind, :resource)"
                ),
                {
                    "workspace": uuid4()
                    if violation == "unknown_workspace"
                    else jd_workspace_id,
                    "kind": "plan" if violation == "unknown_kind" else "task",
                    "resource": target.resource_id,
                },
            )
    assert references.get_or_create_refs(jd_workspace_id, [target]) == saved
