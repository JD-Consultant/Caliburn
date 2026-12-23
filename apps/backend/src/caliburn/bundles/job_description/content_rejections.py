"""把 JD 內容遭拒的具名錯誤寫成模型能照做的一句話；規則由擁有者判定。"""

from typing import Literal, assert_never

from caliburn.bundles.job_description.writing import ItemChangeError, ItemChangeReason
from caliburn.modules.job_description.application import errors as application
from caliburn.modules.job_description.domain import errors as domain

type RejectionCode = Literal["invalid_arguments", "target_not_found"]

# 參數格式沒錯，是指到不能這樣用的項目。
_WRONG_TARGET_REASONS: frozenset[ItemChangeReason] = frozenset(
    {"citation_not_in_jd", "detail_of_another_task", "only_tasks_change_duty"}
)
_WRONG_POSITION = (
    "before_read_ref 不是同一組的其他項目。",
    "填同一項職責或任務底下、同一種項目的短碼，不能填它自己；排到最後填 null。",
)
_TARGET_GONE = (
    "短碼對不到可以修改的項目。",
    "用 read_jd（view 填 map）找出那一項現在的短碼，照原樣填。",
)

# 依序比對，較窄的型別放前面。
_REPAIRS: tuple[tuple[type[Exception], RejectionCode, tuple[str, str]], ...] = (
    (
        application.CapabilityNotLinkedError,
        "target_not_found",
        (
            "這項任務還沒有連到這項知識或技能。",
            "先用 set_capability 連結（relationship 填 link），再調整順序。",
        ),
    ),
    (application.InvalidTaskReferenceError, "target_not_found", _TARGET_GONE),
    (application.JobDescriptionNotFoundError, "target_not_found", _TARGET_GONE),
    (application.TaskNotFoundError, "target_not_found", _TARGET_GONE),
    (application.DutyNotFoundError, "target_not_found", _TARGET_GONE),
    (application.KnowledgeNotFoundError, "target_not_found", _TARGET_GONE),
    (application.SkillNotFoundError, "target_not_found", _TARGET_GONE),
    (domain.InvalidTaskReferenceError, "target_not_found", _TARGET_GONE),
    (domain.TaskOutcomeNotFoundError, "target_not_found", _TARGET_GONE),
    (domain.TaskRequirementNotFoundError, "target_not_found", _TARGET_GONE),
    (domain.AttitudeNotFoundError, "target_not_found", _TARGET_GONE),
    (domain.SupplementaryNoteNotFoundError, "target_not_found", _TARGET_GONE),
    (domain.CitationTargetNotFoundError, "target_not_found", _TARGET_GONE),
    (
        domain.CitationNotFoundError,
        "target_not_found",
        (
            "這筆引用不是這個項目的。",
            "用 read_jd 讀這個項目，從它的 supporting_sources 選引用編號。",
        ),
    ),
    (
        application.ConflictingTaskChangesError,
        "invalid_arguments",
        (
            "同一個項目在這次改了兩遍。",
            "每筆產出、行為指標、知識或技能只留一個修改，再送出。",
        ),
    ),
    (
        application.InvalidJobDescriptionInputError,
        "invalid_arguments",
        (
            "文字有無法保存的特殊字元。",
            "拿掉特殊控制字元，其他文字不變，再送出。",
        ),
    ),
    (
        domain.DuplicateCitationError,
        "invalid_arguments",
        ("這個項目已經有這個來源。", "不用再加；只送出其他修改。"),
    ),
    (
        domain.InvalidCitationError,
        "invalid_arguments",
        (
            "這個來源不能用在這裡。",
            "換一個直接支持這筆內容、而且讀過的來源。",
        ),
    ),
    (
        domain.InvalidNameError,
        "invalid_arguments",
        (
            "名稱是空的，或太長。",
            "名稱不能是空白，最多 255 字元；改好再送出。",
        ),
    ),
    (
        domain.InvalidTextError,
        "invalid_arguments",
        ("文字是空白。", "補上文字，再送出。"),
    ),
    (
        domain.InvalidCompetencyLevelError,
        "invalid_arguments",
        ("職能級別不在 1 到 6。", "填 1 到 6 的整數；還看不出來，就填 null。"),
    ),
    (
        domain.InvalidDutyWeightError,
        "invalid_arguments",
        ("權重不在 0 到 100。", "填 0 到 100 的整數；員工還沒說，就填 null。"),
    ),
    (domain.InvalidTaskOrderError, "invalid_arguments", _WRONG_POSITION),
    (domain.InvalidDefinitionOrderError, "invalid_arguments", _WRONG_POSITION),
    (
        domain.InvalidJobDescriptionRecordOrderError,
        "invalid_arguments",
        _WRONG_POSITION,
    ),
)
CONTENT_REJECTIONS: tuple[type[Exception], ...] = (
    ItemChangeError,
    *(error_type for error_type, _, _ in _REPAIRS),
)


def describe_content_rejection(error: Exception) -> tuple[RejectionCode, str, str]:
    """回傳代碼、「錯在哪裡」與「怎麼改」；未列出的錯誤屬程式缺陷，不包裝。"""
    if isinstance(error, ItemChangeError):
        message, next_action = _describe_item_change(error.reason)
        code: RejectionCode = (
            "target_not_found"
            if error.reason in _WRONG_TARGET_REASONS
            else "invalid_arguments"
        )
        return (code, f"{error.location}：{message}", next_action)
    for error_type, rejection_code, repair in _REPAIRS:
        if isinstance(error, error_type):
            return (rejection_code, *repair)
    raise error


def _describe_item_change(reason: ItemChangeReason) -> tuple[str, str]:
    match reason:
        case "detail_has_no_source":
            return (
                "產出和行為指標沒有自己的來源。",
                "read_ref 改填它所屬任務的短碼，把來源加在任務上。",
            )
        case "action_not_for_this_kind":
            return (
                "read_ref 這種項目不能做這個修改。",
                "權重只有職責能改；職能級別、產出、行為指標，以及知識和技能的連結，"
                "只有任務能改。read_ref 改填那項職責或任務的短碼。",
            )
        case "weight_belongs_to_duty":
            return ("任務沒有權重。", "read_ref 改填職責的短碼，再設定權重。")
        case "content_change_without_new_duty":
            return (
                "沒有換到另一項職責時，不能一起改內容。",
                "content_changes 填 [] 再移動；內容另外用 revise_jd_item 改。",
            )
        case "detail_deleted_directly":
            return (
                "產出和行為指標不能用這個工具刪除。",
                "用 revise_jd_item：read_ref 填它所屬的任務，action 填 remove_detail。",
            )
        case "duplicate_source":
            return ("同一個來源在這次加了兩遍。", "只留一個，再送出。")
        case "duplicate_citation":
            return ("同一筆引用在這次改了兩遍。", "移除或確認只留一個，再送出。")
        case "citation_not_in_jd":
            return (
                "JD 裡沒有這筆引用。",
                "用 read_jd 讀這個項目，從它的 supporting_sources 選引用編號。",
            )
        case "detail_of_another_task":
            return (
                "這筆產出或行為指標不屬於 read_ref 的任務。",
                "用 read_jd 讀那項任務，填它底下的短碼；"
                "或把 read_ref 改成它所屬的任務。",
            )
        case "only_tasks_change_duty":
            return (
                "只有任務能換職責。",
                "destination 的 kind 改填 current_container，只調整順序。",
            )
        case _:
            assert_never(reason)
