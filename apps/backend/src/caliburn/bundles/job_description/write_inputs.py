"""JD 模型編修意圖；正式 UUID、版本與交易資料不出現在工具參數。"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field


def _require_text(value: str) -> str:
    if (
        not value.strip()
        or "\x00" in value
        or any(0xD800 <= ord(char) <= 0xDFFF for char in value)
    ):
        raise ValueError("文字須含非空白內容且可保存為 UTF-8")
    return value


def _mathematical_integer(value: object) -> int:
    if type(value) is int:
        return value
    if type(value) is float and value.is_integer():
        return int(value)
    raise ValueError("級別須為 JSON 數學整數，不接受布林或字串")


type ReadRef = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^(duty|task|outcome|requirement|knowledge|skill|collaboration|condition)_[1-9][0-9]*$",
        description="JD 項目的短碼，例如 task_3；照 JD 導覽、read_jd 或前次工具結果"
        "提供的原樣填，不自行編號，也不用 UUID。",
    ),
]
type Text = Annotated[
    str, Field(strict=True, min_length=1), AfterValidator(_require_text)
]
type Level = Annotated[
    int, Field(strict=True, ge=1, le=6), BeforeValidator(_mathematical_integer)
]
type ConditionKind = Annotated[
    Literal[
        "work_environment",
        "schedule_travel",
        "shared_authority",
        "shared_collaboration",
        "qualification",
    ],
    Field(
        description="work_environment 工作環境；schedule_travel 工時／出差；"
        "shared_authority 共通權限；shared_collaboration 共通協作；"
        "qualification 必要資格（各種類的意思見 JD 指引的「工作條件」）。"
    ),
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
            description="原樣使用已讀訪談或本輪原話提供的 ref（message_N）；"
            "正文須直接支持本項。",
        ),
    ]


class MemorySource(WriteInput):
    kind: Annotated[
        Literal["work_situation", "work_understanding"],
        Field(
            description="標題屬於哪一類：work_situation 工作情境；"
            "work_understanding 工作理解。"
        ),
    ]
    target_title: Annotated[
        Text,
        Field(
            description="本輪固定發布版已讀正文的完整標題；按所選類別精確定位，不改寫或摘要。"
        ),
    ]


type Source = InterviewSource | MemorySource
type CitationRef = Annotated[
    str,
    Field(
        strict=True,
        pattern=r"^citation_[1-9][0-9]*$",
        description="目前目標讀回 supporting_sources 中的既有 citation_ref；"
        "用於移除或核對該引用。",
    ),
]


class SourceInput(WriteInput):
    supporting_sources: Annotated[
        tuple[Source, ...],
        Field(
            max_length=64,
            description=("只支持本項自身，不自動繼承給其他項目；無來源填 []，不猜造。"),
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


_OUTCOME_TEXT = (
    "一份產出，寫文件、表單、報表或紀錄的名稱，例如「退料差異清單」；"
    "不寫動作，也不把多份產出併成一筆。"
)
_REQUIREMENT_TEXT = (
    "一條旁人能判斷做到或沒做到的做法或標準。用 5W2H 檢查，"
    "把員工說過的誰、何時或多久一次、依據什麼、在哪個系統、怎麼做、"
    "做到多少、交給誰寫進來，例如「每週五下班前比對退料單與倉庫系統的料號、數量，"
    "差異超過 2 件當天通知領班」。沒說過的不補；有幾個要求就分幾條，"
    "不濃縮成籠統的一句。"
)


class OutcomeDetail(WriteInput):
    text: Annotated[Text, Field(description=_OUTCOME_TEXT)]


class RequirementDetail(WriteInput):
    text: Annotated[Text, Field(description=_REQUIREMENT_TEXT)]


class ExistingCapability(WriteInput):
    kind: Literal["existing"]
    capability_read_ref: ReadRef


_CAPABILITY_NAME = "知識以須瞭解的原則或事實命名；技能以可觀察的方法及其作用對象命名。"
_CAPABILITY_DESCRIPTION = (
    "只補名稱未交代的判斷內容、方法或適用範圍；名稱已清楚填 null，不重述整項任務。"
)


class NewCapability(WriteInput):
    kind: Literal["new"]
    name: Annotated[Text, Field(description=_CAPABILITY_NAME)]
    description: Annotated[
        Text | None,
        Field(description=_CAPABILITY_DESCRIPTION),
    ] = None


type Capability = ExistingCapability | NewCapability


class DutyItem(SourceInput):
    kind: Literal["duty"]
    name: Annotated[Text, Field(description="職責名稱（寫法見 JD 指引的「職責」）。")]
    scope: Annotated[
        Text | None,
        Field(description="職責範圍；名稱已說清時填 null。"),
    ] = None


class CapabilityItem(SourceInput):
    kind: Annotated[
        Literal["knowledge", "skill"],
        Field(description="knowledge 建立知識；skill 建立技能（定義見 JD 指引）。"),
    ]
    name: Annotated[Text, Field(description=_CAPABILITY_NAME)]
    description: Annotated[
        Text | None,
        Field(description=_CAPABILITY_DESCRIPTION),
    ] = None


class CollaborationItem(SourceInput):
    kind: Literal["collaboration"]
    collaborator_name: Annotated[
        Text,
        Field(description="協作對象：角色、單位或對象的名稱。"),
    ]
    scope: Annotated[
        Text | None,
        Field(description="協作內容（寫法見 JD 指引的「協作」）；不需補述時填 null。"),
    ] = None


class ConditionItem(SourceInput):
    kind: Literal["condition"]
    condition_kind: ConditionKind
    text: Annotated[
        Text,
        Field(description="條件內容與適用範圍（寫法見 JD 指引的「工作條件」）。"),
    ]


type NewItem = DutyItem | CapabilityItem | CollaborationItem | ConditionItem


class SetField(WriteInput):
    action: Literal["set_field"]
    field: Annotated[
        Literal["name", "description", "scope", "collaborator_name", "text"],
        Field(
            description="依項目種類選：職責用 name、scope；任務、知識、技能用 name、"
            "description；協作用 collaborator_name、scope；工作條件用 text。"
        ),
    ]
    value: Annotated[
        Text, Field(description="改好後的完整文字，會取代這個欄位的原文。")
    ]


class ClearField(WriteInput):
    action: Literal["clear_field"]
    field: Annotated[
        Literal["description", "scope"],
        Field(
            description="清空說明或範圍：任務、知識、技能用 description；"
            "職責、協作用 scope。"
        ),
    ]


class SetCompetencyLevel(WriteInput):
    action: Literal["set_competency_level"]
    value: Annotated[
        Level | None,
        Field(
            description="有已確認定級依據才設定職能級別；"
            "null 清空，未取得新依據時不送此動作。"
        ),
    ]


class SetConditionKind(WriteInput):
    action: Literal["set_condition_kind"]
    value: ConditionKind


class AddDetail(WriteInput):
    action: Literal["add_detail"]
    kind: Annotated[
        Literal["outcome", "requirement"],
        Field(
            description="outcome 新增一筆工作產出；requirement 新增一筆行為指標"
            "（定義見 JD 指引）。不可把單次做法升為固定標準。"
        ),
    ]
    text: Annotated[
        Text,
        Field(description=f"outcome：{_OUTCOME_TEXT}requirement：{_REQUIREMENT_TEXT}"),
    ]


class ReviseDetail(WriteInput):
    action: Literal["revise_detail"]
    detail_read_ref: ReadRef
    text: Annotated[
        Text,
        Field(description="改好後的完整文字，會取代原文；寫法同 add_detail 的 text。"),
    ]


class RemoveDetail(WriteInput):
    action: Literal["remove_detail"]
    detail_read_ref: ReadRef


class SetCapability(WriteInput):
    action: Literal["set_capability"]
    capability_read_ref: ReadRef
    relationship: Annotated[
        Literal["link", "unlink"],
        Field(
            description="link 讓這項任務使用該知識或技能；"
            "unlink 只解除這項任務的連結，不刪除共用定義。"
        ),
    ]


class CreateCapability(WriteInput):
    action: Literal["create_capability"]
    kind: Annotated[
        Literal["knowledge", "skill"],
        Field(description="knowledge 建立知識；skill 建立技能（定義見 JD 指引）。"),
    ]
    name: Annotated[Text, Field(description=_CAPABILITY_NAME)]
    description: Annotated[
        Text | None,
        Field(description=_CAPABILITY_DESCRIPTION),
    ] = None


class ReorderCapability(WriteInput):
    action: Literal["reorder_capability"]
    capability_read_ref: ReadRef
    before_read_ref: ReadRef | None = Field(
        description="放在同任務已連結的同類知識或技能前；null 表示組末。"
    )


type ItemChange = (
    SetField
    | ClearField
    | SetCompetencyLevel
    | SetConditionKind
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
type ItemChanges = Annotated[list[ItemChange], Field(min_length=1, max_length=64)]


class SetProfileField(WriteInput):
    action: Literal["set_field"]
    field: Annotated[
        Literal["job_title", "organization_unit", "reports_to", "purpose"],
        Field(
            description="job_title 職稱；organization_unit 單位；reports_to 直屬主管；"
            "purpose 職務目的（各欄寫法見 JD 指引的「基本資料」與「職務目的」）。"
        ),
    ]
    value: Annotated[Text, Field(description="這個欄位的完整新內容，會取代原文。")]


class ClearProfileField(WriteInput):
    action: Literal["clear_field"]
    field: Annotated[
        Literal["job_title", "organization_unit", "reports_to", "purpose"],
        Field(description="要清空的基本資料欄位；名稱同 set_field。"),
    ]


class SetBaselineLevel(WriteInput):
    action: Literal["set_baseline_competency_level"]
    value: Annotated[
        Level | None,
        Field(
            description="有已確認定級依據才設定基準級別；"
            "null 清空，未取得新依據時不送此動作。"
        ),
    ]


type ProfileChange = (
    SetProfileField
    | ClearProfileField
    | SetBaselineLevel
    | AddSource
    | RemoveSource
    | ConfirmSource
)
type ProfileChanges = Annotated[list[ProfileChange], Field(min_length=1, max_length=64)]


class CurrentContainer(WriteInput):
    kind: Literal["current_container"]


class TaskParent(WriteInput):
    kind: Literal["task_parent"]
    parent_read_ref: ReadRef | None


type Destination = CurrentContainer | TaskParent


class SetDutyScope(WriteInput):
    action: Literal["set_duty_scope"]
    duty_read_ref: ReadRef
    scope: Annotated[
        Text | None, Field(description="職責涵蓋的工作範圍與責任界線；null 清空。")
    ]


type MovementChange = (
    SetField | ClearField | SetCompetencyLevel | AddDetail | ReviseDetail | SetDutyScope
)
