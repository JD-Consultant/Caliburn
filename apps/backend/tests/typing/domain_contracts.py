"""以 mypy 檢查聚合根與 Workspace ports 的型別契約。"""

from uuid import UUID

from caliburn.modules.workspace.application.persistence import (
    WorkspaceRepository,
    WorkspaceUnitOfWork,
)
from caliburn.modules.workspace.domain.workspace import Workspace
from caliburn.shared.application.base_repository import BaseRepository
from caliburn.shared.application.base_unit_of_work import BaseUnitOfWork
from caliburn.shared.domain.base_aggregate_root import BaseAggregateRoot


def accept_root(workspace: Workspace) -> BaseAggregateRoot[UUID]:
    return workspace


def accept_repository(repository: WorkspaceRepository) -> BaseRepository[Workspace]:
    return repository


def accept_unit_of_work(unit_of_work: WorkspaceUnitOfWork) -> BaseUnitOfWork:
    return unit_of_work
