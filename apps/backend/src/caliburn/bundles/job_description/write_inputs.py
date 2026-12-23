"""JD 模型編修意圖；正式 UUID、版本與交易資料不出現在工具參數。"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from caliburn.bundles.job_description.descriptions import (
    ATTITUDE_NAME_FIELD,
    ATTITUDE_NOTE_FIELD,
    BASELINE_LEVEL_FIELD,
    CAPABILITY_KIND_FIELD,
    CAPABILITY_LINK_FIELD,
    CAPABILITY_NAME_FIELD,
    CAPABILITY_ORDER_FIELD,
    CAPABILITY_REF_FIELD,
    CITATION_REF_FIELD,
    COMPETENCY_LEVEL_FIELD,
    DETAIL_KIND_FIELD,
    DETAIL_REF_FIELD,
    DETAIL_TEXT_FIELD,
    DUTY_NAME_FIELD,
    DUTY_WEIGHT_FIELD,
    INTERVIEW_REF_FIELD,
    ITEM_CHANGES_FIELD,
    ITEM_FIELD_FIELD,
    MEMORY_KIND_FIELD,
    MEMORY_TITLE_FIELD,
    NEW_PARENT_FIELD,
    NEW_TEXT_FIELD,
    OUTCOME_FIELD,
    PROFILE_CHANGES_FIELD,
    PROFILE_FIELD_FIELD,
    PROFILE_TEXT_FIELD,
    READ_REF_FIELD,
    REQUIREMENT_FIELD,
    SOURCES_FIELD,
    SUPPLEMENTARY_NOTE_FIELD,
)


def _require_text(value: str) -> str:
    if (
        not value.strip()
        or "\x00" in value
        or any(0xD800 <= ord(char) <= 0xDFFF for char in value)
    ):
        raise ValueError("要填非空白的文字，而且不能有特殊控制字元")
    return value


def _mathematical_integer(value: object) -> int:
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    raise ValueError("級別和權重要填整數，不加引號")


type ReadRef = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^(duty|task|outcome|requirement|knowledge|skill|attitude|supplementary_note)_[1-9][0-9]*$",
        description=READ_REF_FIELD,
    ),
]
type Text = Annotated[
    str, Field(strict=True, min_length=1), AfterValidator(_require_text)
]
type Level = Annotated[
    int, Field(strict=True, ge=1, le=6), BeforeValidator(_mathematical_integer)
]
type Weight = Annotated[
    int, Field(strict=True, ge=0, le=100), BeforeValidator(_mathematical_integer)
]


class WriteInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class InterviewSource(WriteInput):
    kind: Literal["interview"]
    message_ref: Annotated[
        str,
        Field(
            strict=True,
            pattern=r"^message_[1-9][0-9]*$",
            description=INTERVIEW_REF_FIELD,
        ),
    ]


class MemorySource(WriteInput):
    kind: Annotated[
        Literal["work_situation", "work_understanding"],
        Field(description=MEMORY_KIND_FIELD),
    ]
    target_title: Annotated[
        Text,
        Field(description=MEMORY_TITLE_FIELD),
    ]


type Source = InterviewSource | MemorySource
type CitationRef = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^citation_[1-9][0-9]*$",
        description=CITATION_REF_FIELD,
    ),
]


class SourceInput(WriteInput):
    supporting_sources: Annotated[
        tuple[Source, ...],
        Field(
            max_length=64,
            description=SOURCES_FIELD,
        ),
    ] = ()


class AddSource(WriteInput):
    action: Literal["add_source"]
    source: Source


class RemoveSource(WriteInput):
    action: Literal["remove_source"]
    citation_ref: CitationRef


class ConfirmSource(WriteInput):
    action: Literal["confirm_reference_alignment"]
    citation_ref: CitationRef


type SourceChange = AddSource | RemoveSource | ConfirmSource


class OutcomeDetail(WriteInput):
    text: Annotated[Text, Field(description=OUTCOME_FIELD)]


class RequirementDetail(WriteInput):
    text: Annotated[Text, Field(description=REQUIREMENT_FIELD)]


class ExistingCapability(WriteInput):
    kind: Literal["existing"]
    capability_read_ref: Annotated[ReadRef, Field(description=CAPABILITY_REF_FIELD)]


class NewCapability(WriteInput):
    kind: Literal["new"]
    name: Annotated[Text, Field(description=CAPABILITY_NAME_FIELD)]


type Capability = ExistingCapability | NewCapability


class DutyItem(SourceInput):
    kind: Literal["duty"]
    name: Annotated[
        Text,
        Field(description=DUTY_NAME_FIELD),
    ]
    weight: Annotated[
        Weight | None,
        Field(description=DUTY_WEIGHT_FIELD),
    ] = None


class CapabilityItem(SourceInput):
    kind: Annotated[
        Literal["knowledge", "skill"],
        Field(description=CAPABILITY_KIND_FIELD),
    ]
    name: Annotated[Text, Field(description=CAPABILITY_NAME_FIELD)]


class AttitudeItem(SourceInput):
    kind: Literal["attitude"]
    name: Annotated[
        Text,
        Field(description=ATTITUDE_NAME_FIELD),
    ]
    description: Annotated[
        Text | None,
        Field(description=ATTITUDE_NOTE_FIELD),
    ] = None


class SupplementaryNoteItem(SourceInput):
    kind: Literal["supplementary_note"]
    text: Annotated[
        Text,
        Field(description=SUPPLEMENTARY_NOTE_FIELD),
    ]


type NewItem = DutyItem | CapabilityItem | AttitudeItem | SupplementaryNoteItem


class SetField(WriteInput):
    action: Literal["set_field"]
    field: Annotated[
        Literal["name", "description", "text"],
        Field(description=ITEM_FIELD_FIELD),
    ]
    value: Annotated[Text, Field(description=NEW_TEXT_FIELD)]


class ClearField(WriteInput):
    action: Literal["clear_field"]
    field: Annotated[
        Literal["description"],
        Field(description="清空態度的說明。"),
    ]


class SetCompetencyLevel(WriteInput):
    action: Literal["set_competency_level"]
    value: Annotated[
        Level | None,
        Field(description=COMPETENCY_LEVEL_FIELD),
    ]


class SetDutyWeight(WriteInput):
    action: Literal["set_duty_weight"]
    value: Annotated[
        Weight | None,
        Field(description=DUTY_WEIGHT_FIELD),
    ]


class AddDetail(WriteInput):
    action: Literal["add_detail"]
    kind: Annotated[
        Literal["outcome", "requirement"],
        Field(description=DETAIL_KIND_FIELD),
    ]
    text: Annotated[
        Text,
        Field(description=DETAIL_TEXT_FIELD),
    ]


class ReviseDetail(WriteInput):
    action: Literal["revise_detail"]
    detail_read_ref: Annotated[ReadRef, Field(description=DETAIL_REF_FIELD)]
    text: Annotated[
        Text,
        Field(description=NEW_TEXT_FIELD),
    ]


class RemoveDetail(WriteInput):
    action: Literal["remove_detail"]
    detail_read_ref: Annotated[ReadRef, Field(description=DETAIL_REF_FIELD)]


class SetCapability(WriteInput):
    action: Literal["set_capability"]
    capability_read_ref: Annotated[ReadRef, Field(description=CAPABILITY_REF_FIELD)]
    relationship: Annotated[
        Literal["link", "unlink"],
        Field(description=CAPABILITY_LINK_FIELD),
    ]


class CreateCapability(WriteInput):
    action: Literal["create_capability"]
    kind: Annotated[
        Literal["knowledge", "skill"],
        Field(description=CAPABILITY_KIND_FIELD),
    ]
    name: Annotated[Text, Field(description=CAPABILITY_NAME_FIELD)]


class ReorderCapability(WriteInput):
    action: Literal["reorder_capability"]
    capability_read_ref: Annotated[ReadRef, Field(description=CAPABILITY_REF_FIELD)]
    before_read_ref: ReadRef | None = Field(description=CAPABILITY_ORDER_FIELD)


type ItemChange = (
    SetField
    | ClearField
    | SetCompetencyLevel
    | SetDutyWeight
    | AddDetail
    | ReviseDetail
    | RemoveDetail
    | SetCapability
    | CreateCapability
    | ReorderCapability
    | AddSource
    | RemoveSource
    | ConfirmSource
)
type ItemChanges = Annotated[
    list[ItemChange],
    Field(min_length=1, max_length=64, description=ITEM_CHANGES_FIELD),
]


class SetProfileField(WriteInput):
    action: Literal["set_field"]
    field: Annotated[
        Literal["job_title", "purpose"],
        Field(description=PROFILE_FIELD_FIELD),
    ]
    value: Annotated[Text, Field(description=PROFILE_TEXT_FIELD)]


class ClearProfileField(WriteInput):
    action: Literal["clear_field"]
    field: Annotated[
        Literal["job_title", "purpose"],
        Field(description="job_title 是職稱；purpose 是工作描述。"),
    ]


class SetBaselineLevel(WriteInput):
    action: Literal["set_baseline_competency_level"]
    value: Annotated[
        Level | None,
        Field(description=BASELINE_LEVEL_FIELD),
    ]


type ProfileChange = (
    SetProfileField
    | ClearProfileField
    | SetBaselineLevel
    | AddSource
    | RemoveSource
    | ConfirmSource
)
type ProfileChanges = Annotated[
    list[ProfileChange],
    Field(min_length=1, max_length=64, description=PROFILE_CHANGES_FIELD),
]


class CurrentContainer(WriteInput):
    kind: Literal["current_container"]


class TaskParent(WriteInput):
    kind: Literal["task_parent"]
    parent_read_ref: Annotated[ReadRef | None, Field(description=NEW_PARENT_FIELD)]


type Destination = CurrentContainer | TaskParent


type MovementChange = (
    SetField | ClearField | SetCompetencyLevel | AddDetail | ReviseDetail
)
