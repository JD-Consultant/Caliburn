"""Plan 的資料庫約束與 Workspace 級聯。"""

from functools import partial
from uuid import UUID

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from caliburn.modules.plan.application.errors import WorkspaceNotFoundError
from caliburn.modules.plan.application.plans import initialize_plan, patch_plan
from caliburn.modules.plan.infrastructure.persistence.queries import (
    SqlAlchemyPlanQueries,
)
from caliburn.modules.plan.infrastructure.persistence.unit_of_work import (
    SqlAlchemyPlanUnitOfWork,
)
from caliburn.modules.workspace.application.workspace_service import WorkspaceService
from caliburn.modules.workspace.infrastructure.persistence.unit_of_work import (
    SqlAlchemyWorkspaceUnitOfWork,
)
from caliburn.shared.infrastructure.persistence.database import create_session_factory


@pytest.mark.parametrize("table", ["plans", "plan_versions"])
@pytest.mark.parametrize(
    ("column", "value"),
    [("version", 0), ("version", 9_007_199_254_740_992), ("body", "x" * 16_001)],
)
def test_database_rejects_invalid_stored_values(
    pg_engine: Engine, jd_workspace_id: UUID, table: str, column: str, value: int | str
) -> None:
    initialize_plan(
        workspace_id=jd_workspace_id,
        uow_factory=lambda: SqlAlchemyPlanUnitOfWork(create_session_factory(pg_engine)),
    )
    with pytest.raises(IntegrityError):
        with pg_engine.begin() as connection:
            connection.execute(
                text(f"UPDATE {table} SET {column}=:value WHERE workspace_id=:id"),
                {"value": value, "id": jd_workspace_id},
            )
    assert (
        SqlAlchemyPlanQueries(pg_engine)
        .get_current(workspace_id=jd_workspace_id)
        .version
        == 1
    )


def test_workspace_delete_cascades_only_its_plan_and_saved_versions(
    pg_engine: Engine, jd_workspace_id: UUID
) -> None:
    sessions = create_session_factory(pg_engine)
    workspaces = WorkspaceService(lambda: SqlAlchemyWorkspaceUnitOfWork(sessions))
    other = workspaces.create(interviewee_name="保留 Workspace")
    factory = partial(SqlAlchemyPlanUnitOfWork, sessions)
    initialize_plan(workspace_id=jd_workspace_id, uow_factory=factory)
    patch_plan(
        workspace_id=jd_workspace_id,
        expected_version=1,
        diff="@@\n+刪除的內容\n*** End of File",
        uow_factory=factory,
    )
    remaining = initialize_plan(workspace_id=other.workspace_id, uow_factory=factory)

    workspaces.delete(workspace_id=jd_workspace_id)

    queries = SqlAlchemyPlanQueries(pg_engine)
    with pytest.raises(WorkspaceNotFoundError):
        queries.get_current(workspace_id=jd_workspace_id)
    assert queries.get_current(workspace_id=other.workspace_id) == remaining
    with pg_engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT count(*) FROM plan_versions WHERE workspace_id=:id"),
                {"id": jd_workspace_id},
            )
            == 0
        )
