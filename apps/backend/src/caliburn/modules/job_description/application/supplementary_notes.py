"""JD 條件追加、編修、分類更正、排序及刪除的單次保存。"""

from collections.abc import Callable
from typing import Self
from uuid import UUID

from pydantic import ConfigDict, PositiveInt, model_validator, validate_call

from caliburn.modules.job_description.application.citation_inputs import (
    CitationChange,
    ConfirmCitationInput,
    EditingActor,
)
from caliburn.modules.job_description.application.citations import (
    apply_citation_changes,
)
from caliburn.modules.job_description.application.history_types import CorrelationId
from caliburn.modules.job_description.application.input_text import StorableText
from caliburn.modules.job_description.application.job_description_results import (
    JobDescriptionResult,
)
from caliburn.modules.job_description.application.persistence import (
    JobDescriptionUnitOfWork,
)
from caliburn.modules.job_description.application.placement import PlacementInput
from caliburn.modules.job_description.application.transaction_retry import (
    retry_transaction,
)
from caliburn.modules.job_description.application.writing import (
    save_and_commit,
)
from caliburn.shared.application.base_dto import BaseDTO


class UpdateSupplementaryNoteInput(BaseDTO):
    job_description_id: UUID
    supplementary_note_id: UUID
    expected_version: PositiveInt
    citations: tuple[CitationChange, ...] = ()
    correlation_id: CorrelationId | None = None
    text: StorableText | None = None
    placement: PlacementInput | None = None

    @model_validator(mode="after")
    def _require_patch(self) -> Self:
        fields = self.model_fields_set.intersection({"text", "placement", "citations"})
        if not fields:
            raise ValueError("至少須提供一個可修改欄位")
        if any(getattr(self, field) is None for field in fields):
            raise ValueError("補充事項欄位不可清空")
        return self


@validate_call(config=ConfigDict(strict=True))
@retry_transaction
def add_supplementary_note(
    *,
    workspace_id: UUID,
    job_description_id: UUID,
    expected_version: PositiveInt,
    text: StorableText,
    correlation_id: CorrelationId | None = None,
    uow_factory: Callable[[], JobDescriptionUnitOfWork],
    actor: EditingActor = "human",
    citations: tuple[CitationChange, ...] = (),
) -> JobDescriptionResult:
    with uow_factory() as uow:
        loaded = uow.job_descriptions.get_for_update(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
        )
        job_description = loaded.job_description
        loaded.require_version(expected_version=expected_version)
        target_id = job_description.add_supplementary_note(text=text)
        apply_citation_changes(
            job_description,
            target_kind="supplementary_note",
            target_id=target_id,
            changes=citations,
            uow=uow,
        )
        result = save_and_commit(
            job_description,
            uow=uow,
            before=loaded.citation_support,
            actor=actor,
            correlation_id=correlation_id,
            confirmed_ids=frozenset(
                change.citation_id
                for change in citations
                if isinstance(change, ConfirmCitationInput)
            ),
        )
    return result


@validate_call(config=ConfigDict(strict=True))
@retry_transaction
def update_supplementary_note(
    *,
    workspace_id: UUID,
    input: UpdateSupplementaryNoteInput,
    uow_factory: Callable[[], JobDescriptionUnitOfWork],
    actor: EditingActor = "human",
) -> JobDescriptionResult:
    """內容與位置共同保存；錨點規則由根維護。"""
    with uow_factory() as uow:
        loaded = uow.job_descriptions.get_for_update(
            workspace_id=workspace_id,
            job_description_id=input.job_description_id,
        )
        job_description = loaded.job_description
        note = job_description.get_supplementary_note(
            supplementary_note_id=input.supplementary_note_id
        )
        loaded.require_version(expected_version=input.expected_version)
        if input.text is not None:
            job_description.update_supplementary_note(
                supplementary_note_id=note.id, text=input.text
            )
        if input.placement is not None:
            job_description.move_supplementary_note(
                supplementary_note_id=note.id,
                before_id=input.placement.before_id,
            )
        apply_citation_changes(
            job_description,
            target_kind="supplementary_note",
            target_id=input.supplementary_note_id,
            changes=input.citations,
            uow=uow,
        )
        result = save_and_commit(
            job_description,
            uow=uow,
            before=loaded.citation_support,
            actor=actor,
            correlation_id=input.correlation_id,
            confirmed_ids=frozenset(
                change.citation_id
                for change in input.citations
                if isinstance(change, ConfirmCitationInput)
            ),
        )
    return result


@validate_call(config=ConfigDict(strict=True))
@retry_transaction
def delete_supplementary_note(
    *,
    workspace_id: UUID,
    job_description_id: UUID,
    expected_version: PositiveInt,
    supplementary_note_id: UUID,
    correlation_id: CorrelationId | None = None,
    uow_factory: Callable[[], JobDescriptionUnitOfWork],
    actor: EditingActor = "human",
) -> JobDescriptionResult:
    with uow_factory() as uow:
        loaded = uow.job_descriptions.get_for_update(
            workspace_id=workspace_id,
            job_description_id=job_description_id,
        )
        job_description = loaded.job_description
        job_description.get_supplementary_note(
            supplementary_note_id=supplementary_note_id
        )
        loaded.require_version(expected_version=expected_version)
        job_description.remove_supplementary_note(
            supplementary_note_id=supplementary_note_id
        )
        result = save_and_commit(
            job_description,
            uow=uow,
            before=loaded.citation_support,
            actor=actor,
            correlation_id=correlation_id,
        )
    return result
