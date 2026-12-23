"""JD 內部記載的身分、受控編修、分類及拒絕不變。"""

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from caliburn.modules.job_description.domain.errors import (
    AttitudeNotFoundError,
    DuplicateIdentityError,
    InvalidDefinitionOrderError,
    InvalidJobDescriptionRecordOrderError,
    InvalidNameError,
    InvalidTextError,
    SupplementaryNoteNotFoundError,
)
from caliburn.modules.job_description.domain.models import job_description as root_model
from caliburn.modules.job_description.domain.models.attitude import (
    Attitude,
)
from caliburn.modules.job_description.domain.models.job_description import (
    JobDescription,
)
from caliburn.modules.job_description.domain.models.supplementary_note import (
    SupplementaryNote,
)


def test_root_accepts_complete_owned_records_and_preserves_original_text() -> None:
    root = JobDescription.model_validate(
        {
            "id": UUID(int=1),
            "workspace_id": UUID(int=2),
            "attitudes": (
                {
                    "id": UUID(int=3),
                    "job_description_id": UUID(int=1),
                    "name": {"value": "主動積極"},
                    "description": None,
                },
                {
                    "id": UUID(int=4),
                    "job_description_id": UUID(int=1),
                    "name": {"value": "謹慎細心"},
                    "description": " 原文 ",
                },
            ),
            "supplementary_notes": (
                {
                    "id": UUID(int=5),
                    "text": " 相同 ",
                },
                {
                    "id": UUID(int=6),
                    "text": " 相同 ",
                },
            ),
        }
    )
    assert root.attitudes[1].description == " 原文 "
    assert tuple(item.text for item in root.supplementary_notes) == (" 相同 ", " 相同 ")
    with pytest.raises(ValidationError):
        root.attitudes[0].__setattr__("description", "禁止直接修改")


def _root() -> JobDescription:
    return JobDescription(
        id=UUID(int=1),
        workspace_id=UUID(int=2),
        attitudes=tuple(
            Attitude.create(
                id=UUID(int=number),
                job_description_id=UUID(int=1),
                name=f"態度 {number}",
                description="原說明",
            )
            for number in (3, 4, 5)
        ),
        supplementary_notes=tuple(
            SupplementaryNote(id=UUID(int=number), text="原文")
            for number in (6, 7, 8, 9)
        ),
    )


@pytest.mark.parametrize("invalid", [42, True, [], object()])
def test_late_invalid_attitude_field_leaves_existing_entity_unchanged(
    invalid: Any,
) -> None:
    root = _root()
    before = root.model_dump()
    existing = root.attitudes[0]
    with pytest.raises(ValidationError):
        root.update_attitude(
            attitude_id=existing.id, name="新名稱", description=invalid
        )
    assert root.model_dump() == before
    assert root.attitudes[0] is existing


def test_controlled_update_preserves_entity_identity_and_recognizes_noop() -> None:
    root = _root()
    existing = root.attitudes[0]
    assert root.update_attitude(
        attitude_id=existing.id, name="新對象", description=None
    )
    assert root.attitudes[0] is existing
    assert existing.name.value == "新對象" and existing.description is None
    assert not root.update_attitude(
        attitude_id=existing.id, name="新對象", description=None
    )
    with pytest.raises(InvalidNameError):
        root.update_attitude(attitude_id=existing.id, name=" \n", description=None)


def test_append_rejects_duplicate_record_identity_without_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = _root()
    before = root.model_dump()
    monkeypatch.setattr(root_model, "uuid7", lambda: UUID(int=3))
    with pytest.raises(DuplicateIdentityError):
        root.add_attitude(name="另一份", description=None)
    assert root.model_dump() == before
    monkeypatch.setattr(root_model, "uuid7", lambda: UUID(int=6))
    with pytest.raises(DuplicateIdentityError):
        root.add_supplementary_note(text="另一條件")
    assert root.model_dump() == before
    for collection in ("attitudes", "supplementary_notes"):
        payload = root.model_dump()
        payload[collection] = (*payload[collection], payload[collection][0])
        with pytest.raises(DuplicateIdentityError):
            JobDescription.model_validate(payload)


def test_blank_supplementary_note_text_is_rejected_without_changes() -> None:
    root = _root()
    before = root.model_dump()
    with pytest.raises(InvalidTextError):
        root.update_supplementary_note(supplementary_note_id=UUID(int=6), text=" \n")
    assert root.model_dump() == before


def test_ordering_retains_entities_and_rejects_invalid_anchors() -> None:
    root = _root()
    identities = {x.id: x for x in root.attitudes}
    assert root.move_attitude(attitude_id=UUID(int=5), before_id=UUID(int=3))
    assert tuple(x.id.int for x in root.attitudes) == (5, 3, 4)
    assert all(identities[x.id] is x for x in root.attitudes)
    assert not root.move_attitude(attitude_id=UUID(int=4), before_id=None)
    assert root.move_supplementary_note(
        supplementary_note_id=UUID(int=7), before_id=UUID(int=6)
    )
    assert tuple(x.id.int for x in root.supplementary_notes) == (7, 6, 8, 9)
    before = root.model_dump()
    for anchor in (UUID(int=7), UUID(int=99)):
        with pytest.raises(InvalidJobDescriptionRecordOrderError):
            root.move_supplementary_note(
                supplementary_note_id=UUID(int=7), before_id=anchor
            )
        assert root.model_dump() == before
    with pytest.raises(InvalidDefinitionOrderError):
        root.move_attitude(attitude_id=UUID(int=3), before_id=UUID(int=3))
    assert root.model_dump() == before


def test_deletion_only_removes_target_and_missing_target_rejects() -> None:
    root = _root()
    root.remove_attitude(attitude_id=UUID(int=4))
    root.remove_supplementary_note(supplementary_note_id=UUID(int=8))
    assert tuple(x.id.int for x in root.attitudes) == (3, 5)
    assert tuple(x.id.int for x in root.supplementary_notes) == (6, 7, 9)
    before = root.model_dump()
    with pytest.raises(AttitudeNotFoundError):
        root.remove_attitude(attitude_id=UUID(int=4))
    with pytest.raises(SupplementaryNoteNotFoundError):
        root.remove_supplementary_note(supplementary_note_id=UUID(int=8))
    assert root.model_dump() == before
