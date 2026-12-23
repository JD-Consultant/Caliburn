"""角色工具的嚴格結構，只接受精確標題及共用訪談 ref。"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from caliburn.bundles.memory.descriptions import (
    ADD_REFERENCES_DESCRIPTION,
    BODY_DESCRIPTION,
    BODY_DIFF_DESCRIPTION,
    CHANGE_FIELD_DESCRIPTION,
    CHANGE_TEXT_DESCRIPTION,
    CHANGES_DESCRIPTION,
    INTERVIEW_REFERENCES_DESCRIPTION,
    MESSAGE_REFERENCE_DESCRIPTION,
    REMOVE_REFERENCES_DESCRIPTION,
    SITUATION_REFERENCES_DESCRIPTION,
    SITUATION_TITLE_DESCRIPTION,
    SUMMARY_DESCRIPTION,
    TARGET_TITLE_DESCRIPTION,
    UNDERSTANDING_TITLE_DESCRIPTION,
)

type Text = Annotated[str, StringConstraints(min_length=1)]
type MessageReference = Annotated[
    str,
    StringConstraints(min_length=1),
    Field(description=MESSAGE_REFERENCE_DESCRIPTION),
]
type InterviewReferences = Annotated[list[MessageReference], Field(min_length=1)]
type SituationReferences = Annotated[
    list[Text],
    Field(
        min_length=1,
        description=SITUATION_REFERENCES_DESCRIPTION,
    ),
]


class EmptyArguments(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class TargetArguments(EmptyArguments):
    target_title: Text = Field(description=TARGET_TITLE_DESCRIPTION)


class CreateContent(EmptyArguments):
    title: Text
    description: Text = Field(description=SUMMARY_DESCRIPTION)
    body: Text = Field(description=BODY_DESCRIPTION)


class CreateSituation(CreateContent):
    title: Text = Field(description=SITUATION_TITLE_DESCRIPTION)
    interview_references: list[MessageReference] = Field(
        description=INTERVIEW_REFERENCES_DESCRIPTION
    )


class CreateUnderstanding(CreateContent):
    title: Text = Field(description=UNDERSTANDING_TITLE_DESCRIPTION)
    work_situation_references: list[Text] = Field(
        description=SITUATION_REFERENCES_DESCRIPTION
    )


class ChangeText(EmptyArguments):
    field: Literal["title", "description"] = Field(description=CHANGE_FIELD_DESCRIPTION)
    value: Text = Field(description=CHANGE_TEXT_DESCRIPTION)


class ChangeBody(EmptyArguments):
    field: Literal["body"]
    diff: Text = Field(description=BODY_DIFF_DESCRIPTION)


class AddInterviewReferences(EmptyArguments):
    field: Literal["interview_references"]
    add: InterviewReferences = Field(description=ADD_REFERENCES_DESCRIPTION)


class RemoveInterviewReferences(EmptyArguments):
    field: Literal["interview_references"]
    remove: InterviewReferences = Field(description=REMOVE_REFERENCES_DESCRIPTION)


class ChangeInterviewReferences(AddInterviewReferences, RemoveInterviewReferences):
    pass


class AddSituationReferences(EmptyArguments):
    field: Literal["work_situation_references"]
    add: SituationReferences = Field(description=ADD_REFERENCES_DESCRIPTION)


class RemoveSituationReferences(EmptyArguments):
    field: Literal["work_situation_references"]
    remove: SituationReferences = Field(description=REMOVE_REFERENCES_DESCRIPTION)


class ChangeSituationReferences(AddSituationReferences, RemoveSituationReferences):
    pass


type SituationChange = (
    ChangeText
    | ChangeBody
    | AddInterviewReferences
    | RemoveInterviewReferences
    | ChangeInterviewReferences
)
type UnderstandingChange = (
    ChangeText
    | ChangeBody
    | AddSituationReferences
    | RemoveSituationReferences
    | ChangeSituationReferences
)


def _require_distinct_fields(
    changes: list[SituationChange] | list[UnderstandingChange],
) -> None:
    if len(changes) != len({change.field for change in changes}):
        raise ValueError("Each changed field may be listed once")


class UpdateSituation(TargetArguments):
    changes: Annotated[
        list[SituationChange],
        Field(min_length=1, max_length=4, description=CHANGES_DESCRIPTION),
    ]

    @model_validator(mode="after")
    def _validate_changes(self) -> Self:
        _require_distinct_fields(self.changes)
        return self


class UpdateUnderstanding(TargetArguments):
    changes: Annotated[
        list[UnderstandingChange],
        Field(min_length=1, max_length=4, description=CHANGES_DESCRIPTION),
    ]

    @model_validator(mode="after")
    def _validate_changes(self) -> Self:
        _require_distinct_fields(self.changes)
        return self
