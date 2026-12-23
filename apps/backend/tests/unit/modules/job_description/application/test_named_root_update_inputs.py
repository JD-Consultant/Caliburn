"""Duty／K／S 局部修改的明確欄位及輸入邊界。"""

from uuid import UUID

import pytest
from pydantic import ValidationError

from caliburn.modules.job_description.application.duties import UpdateDutyInput
from caliburn.modules.job_description.application.errors import (
    InvalidJobDescriptionInputError,
)
from caliburn.modules.job_description.application.knowledge import UpdateKnowledgeInput
from caliburn.modules.job_description.application.skills import UpdateSkillInput


def test_knowledge_requires_a_patch_and_rejects_null_name() -> None:
    with pytest.raises(ValidationError):
        UpdateKnowledgeInput(
            job_description_id=UUID(int=1), knowledge_id=UUID(int=2), expected_version=1
        )
    with pytest.raises(ValidationError):
        UpdateKnowledgeInput(
            job_description_id=UUID(int=1),
            knowledge_id=UUID(int=2),
            expected_version=1,
            name=None,
        )
    patch = UpdateKnowledgeInput(
        job_description_id=UUID(int=1),
        knowledge_id=UUID(int=2),
        expected_version=1,
        name="法規",
    )
    assert "name" in patch.model_fields_set
    assert "placement" not in patch.model_fields_set


@pytest.mark.parametrize(
    ("input_type", "identity", "detail", "value", "wrong_detail"),
    [
        (UpdateKnowledgeInput, "knowledge_id", "name", "法規", "description"),
        (UpdateSkillInput, "skill_id", "name", "分析", "description"),
        (UpdateDutyInput, "duty_id", "weight", None, "description"),
    ],
)
def test_named_root_inputs_preserve_presence_and_reject_noneditable_shapes(
    input_type: type[UpdateKnowledgeInput]
    | type[UpdateSkillInput]
    | type[UpdateDutyInput],
    identity: str,
    detail: str,
    value: str | None,
    wrong_detail: str,
) -> None:
    base: dict[str, object] = {
        "job_description_id": UUID(int=1),
        identity: UUID(int=2),
        "expected_version": 1,
    }
    patch = input_type.model_validate(base | {detail: value})
    assert patch.model_fields_set == set(base) | {detail}
    for addition in (
        {},
        {"name": None},
        {"name": 17},
        {detail: 17.5},
        {detail: value, "position": 0},
        {detail: value, "version": 2},
        {detail: value, "name_key": "x"},
        {detail: value, wrong_detail: "x"},
        {detail: value, "unknown": True},
        {detail: value, "expected_version": True},
        {detail: value, "expected_version": 0},
        {detail: value, identity: str(UUID(int=2))},
    ):
        with pytest.raises(ValidationError):
            input_type.model_validate(base | addition)
    with pytest.raises(InvalidJobDescriptionInputError):
        input_type.model_validate(base | {"name": "含\x00NUL"})
