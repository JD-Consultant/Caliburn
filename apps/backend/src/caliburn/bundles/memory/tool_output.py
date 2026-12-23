"""完整工具輸出或可採取行動的拒絕，不截斷保存效果。"""

import json

from langchain_core.tools import ToolException
from pydantic import ValidationError
from pydantic.v1 import ValidationError as ValidationErrorV1

from caliburn.bundles.memory.edit_rejections import describe_edit_rejection
from caliburn.bundles.memory.projections import ToolRejection
from caliburn.modules.memory.application.errors import MemoryConcurrencyError
from caliburn.modules.memory.domain.errors import (
    DuplicateMemoryTitleError,
    InvalidMemoryContentError,
    InvalidMemoryPhaseError,
    InvalidMemorySourceError,
    MemoryAnalysisConflictError,
    MemoryItemNotFoundError,
)
from caliburn.modules.model_references import (
    InvalidModelReferenceError,
    ModelReferenceError,
)
from caliburn.shared.domain.text_editing.errors import InvalidTextError, TextEditError

MODEL_REJECTIONS = (
    ToolRejection,
    MemoryConcurrencyError,
    DuplicateMemoryTitleError,
    InvalidMemoryContentError,
    InvalidMemoryPhaseError,
    InvalidMemorySourceError,
    MemoryAnalysisConflictError,
    MemoryItemNotFoundError,
    InvalidTextError,
    TextEditError,
    ModelReferenceError,
)


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def bounded_output(value: object, *, limit: int, writing: bool = False) -> str:
    output = encode(value)
    if len(output) > limit:
        if writing:
            raise ToolRejection(
                "write_result_limit_exceeded",
                "這次改動太大，沒有寫入。",
                ("分成幾次改，每次少改一點；只改一處還是不行，就保留原稿，不再重試。"),
            )
        raise ToolRejection(
            "read_limit_exceeded",
            "內容太長，沒有回傳任何內容。",
            (
                "讀訪談時，縮小範圍分次讀；讀導覽或單篇還是太長，就不要重"
                "試，用已經看得到的內容繼續。"
            ),
        )
    return output


def _rejected(code: str, message: str, next_action: str) -> str:
    return encode(
        {
            "status": "rejected",
            "code": code,
            "message": message,
            "next_action": next_action,
        }
    )


def invalid_arguments(error: ValidationError | ValidationErrorV1) -> str:
    issues = (
        error.errors(include_input=False, include_url=False)
        if isinstance(error, ValidationError)
        else error.errors()
    )
    issue = issues[0]
    location = "參數"
    if path := issue["loc"]:
        location = (
            "<extra>"
            if len(path) == 1
            and issue["type"] in {"extra_forbidden", "value_error.extra"}
            else str(path[0])
        )
        # 只定位頂層欄位與緊接的陣列索引，不推斷 union 分支。
        for part in path[1:]:
            if not isinstance(part, int):
                break
            location += f"[{part}]"
    return _rejected(
        "invalid_arguments",
        f"{location} 的格式不對。",
        ("照欄位說明填，不加其他欄位；changes 裡每個變更欄位只列一次。"),
    )


def model_rejection(error: Exception) -> ToolException:
    if isinstance(error, ToolRejection):
        return ToolException(_rejected(error.code, str(error), error.next_action))
    if isinstance(error, ModelReferenceError):
        return ToolException(
            _rejected(
                "invalid_arguments"
                if isinstance(error, InvalidModelReferenceError)
                else "source_not_available",
                f"interview_references 的 {error.reference} 不能當成訪談來源。",
                (
                    "填看得到的訊息編號，照原樣填，例如 message_12；要移除來"
                    "源時，先讀這一篇有哪些來源。"
                ),
            )
        )
    if isinstance(error, TextEditError):
        reason, next_action = describe_edit_rejection(error.reason)
        locations = "、".join(
            f"{match.start_line}–{match.end_line}" for match in error.candidates[:3]
        )
        details = f"位置在第 {locations} 行。" if locations else ""
        if error.hunk_number is not None:
            place = f"第 {error.hunk_number} 段"
            if error.source_line_number is not None:
                place += f"第 {error.source_line_number} 行（+ 開頭的不算）"
            details = f"{place}。" + details
        return ToolException(
            _rejected(
                error.code,
                f"正文修改未採用。{reason}。{details}",
                next_action,
            )
        )
    if isinstance(error, DuplicateMemoryTitleError):
        return ToolException(
            _rejected(
                "title_conflict",
                "同一層已經有這個標題。",
                (
                    "看導覽找出那一篇：寫的是同一件事，就改那一篇；是不同的事"
                    "，換一個分得出來的標題。"
                ),
            )
        )
    if isinstance(error, (InvalidMemoryContentError, InvalidTextError)):
        return ToolException(
            _rejected(
                "invalid_arguments",
                "文字是空白，或有無法保存的特殊字元。",
                "補上文字，或拿掉特殊控制字元，再送出。",
            )
        )
    if isinstance(error, InvalidMemorySourceError):
        return ToolException(
            _rejected(
                "source_not_available",
                "至少有一個來源不能用，或不在這次整理的範圍。",
                "只引用這次資料裡看得到的訊息或情境標題，照原樣填。",
            )
        )
    if isinstance(error, MemoryItemNotFoundError):
        return ToolException(
            _rejected(
                "target_not_found",
                "找不到這一篇。",
                "重讀同一層的導覽，照導覽的標題原樣填。",
            )
        )
    return ToolException(
        _rejected(
            "target_stale",
            "這次整理已經失效，沒有寫入。",
            "不要再送修改；系統會重新安排這次整理。",
        )
    )
