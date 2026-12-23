"""記載用例在開交易前拒絕錯型別、不可儲存文字及不完整 patch。"""

from collections.abc import Callable
from typing import NoReturn
from uuid import UUID

import pytest
from pydantic import ValidationError

from caliburn.modules.job_description.application.attitudes import (
    UpdateAttitudeInput,
    add_attitude,
    delete_attitude,
)
from caliburn.modules.job_description.application.errors import (
    InvalidJobDescriptionInputError,
)
from caliburn.modules.job_description.application.supplementary_notes import (
    UpdateSupplementaryNoteInput,
    add_supplementary_note,
    delete_supplementary_note,
)


def _unopened() -> NoReturn:
    raise AssertionError("無效輸入不得開啟交易")


@pytest.mark.parametrize(
    "operation, arguments",
    [
        (add_attitude, {"name": None}),
        (add_attitude, {"name": b"bytes"}),
        (add_attitude, {"name": "顧問", "description": 1}),
        (add_supplementary_note, {"text": 1}),
        (add_supplementary_note, {"text": None}),
        (
            delete_supplementary_note,
            {"supplementary_note_id": UUID(int=2), "expected_version": 0},
        ),
        (
            delete_attitude,
            {"attitude_id": UUID(int=2), "expected_version": 1.0},
        ),
    ],
)
def test_invalid_record_arguments_reject_before_transaction(
    operation: Callable[..., object], arguments: dict[str, object]
) -> None:
    arguments = {"expected_version": 1, **arguments}
    with pytest.raises(ValidationError):
        operation(
            workspace_id=UUID(int=2),
            job_description_id=UUID(int=1),
            uow_factory=_unopened,
            **arguments,
        )


@pytest.mark.parametrize("text", ["bad\x00", "bad\ud800"])
def test_unstorable_record_text_rejects_before_transaction(text: str) -> None:
    with pytest.raises(InvalidJobDescriptionInputError):
        add_supplementary_note(
            workspace_id=UUID(int=2),
            expected_version=1,
            job_description_id=UUID(int=1),
            text=text,
            uow_factory=_unopened,
        )
    with pytest.raises(InvalidJobDescriptionInputError):
        add_attitude(
            workspace_id=UUID(int=2),
            expected_version=1,
            job_description_id=UUID(int=1),
            name=text,
            uow_factory=_unopened,
        )


@pytest.mark.parametrize(
    "patch", [{}, {"name": None}, {"description": 12}, {"extra": "bad"}]
)
def test_attitude_patch_requires_at_least_one_legal_explicit_field(
    patch: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        UpdateAttitudeInput.model_validate(
            {
                "job_description_id": UUID(int=1),
                "attitude_id": UUID(int=2),
                "expected_version": 1,
                **patch,
            }
        )


@pytest.mark.parametrize(
    "patch",
    [
        {},
        {"text": None},
        {"kind": "unknown"},
        {"placement": None},
        {"placement": {"before_id": "bad"}},
        {"text": "條件", "expected_version": True},
    ],
)
def test_supplementary_note_patch_rejects_invalid_changes(
    patch: dict[str, object],
) -> None:
    """條件複合輸入保留分類、位置與版本的型別邊界。"""
    with pytest.raises(ValidationError):
        UpdateSupplementaryNoteInput.model_validate(
            {
                "job_description_id": UUID(int=1),
                "supplementary_note_id": UUID(int=2),
                "expected_version": 1,
                **patch,
            }
        )
