"""JD 內容的獨立 HTTP 契約；完整回覆由已提交 DTO 投影。"""

from uuid import UUID

from pydantic import ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

from caliburn.modules.job_description.presentation.api.schemas.citations import (
    CitationRequests,
    CitationResponse,
)
from caliburn.modules.job_description.presentation.api.schemas.common import (
    CompetencyLevelInput,
    CorrelationIdInput,
    DutyWeightInput,
    ExpectedVersion,
    NameInput,
    NonBlankText,
    PatchRequest,
    PlacementRequest,
    RequestModel,
    ResponseModel,
    StorableText,
    WriteRequest,
)


class CreateJobDescriptionRequest(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{}]})

    correlation_id: CorrelationIdInput | None = None


class UpdateJobDescriptionRequest(PatchRequest):
    """只送要修改的欄位；省略表示保留，null 表示清空選填欄位。"""

    patch_fields = (
        "job_title",
        "purpose",
        "baseline_competency_level",
        "citations",
    )

    job_title: StorableText | None = None
    purpose: StorableText | None = None
    baseline_competency_level: CompetencyLevelInput | None = None
    citations: CitationRequests = ()


class AddDutyRequest(WriteRequest):
    citations: CitationRequests = ()
    name: NameInput
    weight: DutyWeightInput | None = None


class UpdateDutyRequest(PatchRequest):
    """內容與排序共同提交；省略 placement 保留原順序。"""

    patch_fields = ("name", "weight", "placement", "citations")
    citations: CitationRequests = ()
    nonnullable_patch_fields = ("name", "placement")

    name: NameInput | SkipJsonSchema[None] = None
    weight: DutyWeightInput | None = None
    placement: PlacementRequest | SkipJsonSchema[None] = None


class AddKnowledgeRequest(WriteRequest):
    citations: CitationRequests = ()
    name: NameInput
    description: StorableText | None = None


class UpdateKnowledgeRequest(PatchRequest):
    """定義與目錄排序共同提交；不改變 Task 的引用順序。"""

    patch_fields = ("name", "description", "placement", "citations")
    citations: CitationRequests = ()
    nonnullable_patch_fields = ("name", "placement")

    name: NameInput | SkipJsonSchema[None] = None
    description: StorableText | None = None
    placement: PlacementRequest | SkipJsonSchema[None] = None


class AddSkillRequest(WriteRequest):
    citations: CitationRequests = ()
    name: NameInput
    description: StorableText | None = None


class UpdateSkillRequest(PatchRequest):
    """定義與目錄排序共同提交；不改變 Task 的引用順序。"""

    patch_fields = ("name", "description", "placement", "citations")
    citations: CitationRequests = ()
    nonnullable_patch_fields = ("name", "placement")

    name: NameInput | SkipJsonSchema[None] = None
    description: StorableText | None = None
    placement: PlacementRequest | SkipJsonSchema[None] = None


class AddAttitudeRequest(WriteRequest):
    citations: CitationRequests = ()
    name: NameInput
    description: StorableText | None = None


class UpdateAttitudeRequest(PatchRequest):
    """內容與排序共同提交；省略 placement 保留原順序。"""

    patch_fields = ("name", "description", "placement", "citations")
    citations: CitationRequests = ()
    nonnullable_patch_fields = ("name", "placement")

    name: NameInput | SkipJsonSchema[None] = None
    description: StorableText | None = None
    placement: PlacementRequest | SkipJsonSchema[None] = None


class AddSupplementaryNoteRequest(WriteRequest):
    citations: CitationRequests = ()
    text: NonBlankText


class UpdateSupplementaryNoteRequest(PatchRequest):
    """內容與排序共同提交；省略 placement 保留原順序。"""

    patch_fields = ("text", "placement", "citations")
    citations: CitationRequests = ()
    nonnullable_patch_fields = ("text", "placement")

    text: NonBlankText | SkipJsonSchema[None] = None
    placement: PlacementRequest | SkipJsonSchema[None] = None


class DutyResponse(ResponseModel):
    id: UUID
    name: str
    weight: DutyWeightInput | None


class KnowledgeResponse(ResponseModel):
    id: UUID
    name: str
    description: str | None


class SkillResponse(ResponseModel):
    id: UUID
    name: str
    description: str | None


class TaskTextResponse(ResponseModel):
    id: UUID
    text: str


class TaskResponse(ResponseModel):
    id: UUID
    duty_id: UUID | None
    name: str
    competency_level: CompetencyLevelInput | None
    outcomes: tuple[TaskTextResponse, ...]
    requirements: tuple[TaskTextResponse, ...]
    knowledge_ids: tuple[UUID, ...]
    skill_ids: tuple[UUID, ...]


class AttitudeResponse(ResponseModel):
    id: UUID
    name: str
    description: str | None


class SupplementaryNoteResponse(ResponseModel):
    id: UUID
    text: str


class JobDescriptionContentResponse(ResponseModel):
    job_description_id: UUID
    workspace_id: UUID
    job_title: str | None
    purpose: str | None
    baseline_competency_level: CompetencyLevelInput | None
    duties: tuple[DutyResponse, ...]
    duty_weight_total: int | None = Field(
        description="已填職責權重的合計；都未填時為 null。不是 100 仍可保存。"
    )
    tasks: tuple[TaskResponse, ...]
    knowledge: tuple[KnowledgeResponse, ...]
    skills: tuple[SkillResponse, ...]
    attitudes: tuple[AttitudeResponse, ...]
    supplementary_notes: tuple[SupplementaryNoteResponse, ...]
    citations: tuple[CitationResponse, ...] = ()


class JobDescriptionResponse(JobDescriptionContentResponse):
    version: ExpectedVersion
