"""完整工具輸出或可採取行動的拒絕，不截斷保存效果。"""

import json

from langchain_core.tools import ToolException
from pydantic import ValidationError
from pydantic.v1 import ValidationError as ValidationErrorV1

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

# 編修器提供不含正文的技術診斷；工具保留具體原因，供模型修正同一份工作稿。
_PATCH_REASONS = {
    "Diff contains an unsupported control character": "修改內容含不支援的控制字元",
    "Body update is empty": "沒有提供正文修改內容",
    "Numeric unified diff headers are not supported": "段首 @@ 後不能放數字行號",
    "A source-text anchor cannot be blank": "@@ 後用來定位的原文不能只有空白",
    "Each subsequent hunk must start with @@": "後續每段須另起一行，以 @@ 開始",
    "Each hunk needs an edit and source context or an explicit EOF": (
        "每段都要有新增或刪除，並提供非空白的原文定位；"
        "若要在正文結尾定位，使用 *** End of File"
    ),
    "End of File must terminate the body diff": "*** End of File 須放在整份修改的末行",
    "File operations and patch envelopes are not allowed": (
        "只需提供正文修改段落，請移除檔案操作和外層標記"
    ),
    "Hunk lines must start with space, - or +": "段內每行須以空格、- 或 + 開頭",
    "Hunk has no lines": "修改段內沒有正文行",
    "Source anchor was not found": "在目前正文找不到 @@ 指定的原文",
    "No source context qualifies": "找不到相符的正文上下文",
    "Multiple source contexts qualify": "正文有多處符合上下文",
}

_PATCH_LIMIT_REPAIRS = {
    "Initial body exceeds limit": (
        "新項目的正文超過字數上限",
        "精簡要建立的正文時，只合併重複措辭，保留各項事實與限定。仍無法容納時，由應用處理容量限制。",
    ),
    "Body exceeds the edit limit": (
        "目前正文超過編修字數上限",
        "停止修改該項正文，保留原稿。既有正文的容量限制須由應用處理。",
    ),
    "Patch exceeds the edit limit": (
        "修改內容超過字數上限",
        "分次提交較短的修改，每次成功後依最新正文接續。"
        "若修改單一完整行仍超限，保留原稿，由應用處理。",
    ),
    "Patch exceeds the hunk limit": (
        "修改段數超過上限",
        "減少每次提交的修改段數，每次成功後依最新正文接續。",
    ),
    "Complete ambiguity scan exceeds the limit": (
        "核對唯一位置所需的比對量超過上限",
        "每次只改一處，選用較少且能唯一定位的原文行。單段仍超限時保留原稿，由應用處理。",
    ),
    "Revised body exceeds the configured edit limit": (
        "修改後的正文超過字數上限",
        "精簡新增或替換的文字時，只合併重複措辭，保留各項事實與限定。仍無法容納時保留原稿，由應用處理。",
    ),
}


def encode(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def bounded_output(value: object, *, limit: int, writing: bool = False) -> str:
    output = encode(value)
    if len(output) > limit:
        if writing:
            raise ToolRejection(
                "write_result_limit_exceeded",
                "完整效果回傳超出容量，本次未改。",
                "縮小同次修改範圍。單一修改的完整結果仍超量時，由應用處理。",
            )
        raise ToolRejection(
            "read_limit_exceeded",
            "完整結果超過容量，未回傳截斷內容。",
            "訪談可縮小選取範圍；導覽或單項仍超量時由 App 處理。",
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
        f"{location} 格式不合法。",
        "依工具欄位格式修正；只傳宣告欄位，每個變更欄位只列一次。",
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
                f"interview_references 的 {error.reference} 無法作為訪談引用。",
                "使用目前材料提供的 message_* ref；核對既有引用後再移除，"
                "勿猜號或傳 UUID。",
            )
        )
    if isinstance(error, TextEditError):
        if error.code == "patch_limit_exceeded":
            reason, next_action = _PATCH_LIMIT_REPAIRS.get(
                str(error), ("編修超出容量限制", "保留原稿，由應用核對容量限制。")
            )
        else:
            reason = _PATCH_REASONS.get(str(error), "請核對修改格式與目前正文")
            next_action = "核對目前正文及完整行，補足唯一定位的上下文或縮小修改範圍。"
            if error.code == "invalid_patch" and str(error) == "Hunk has no lines":
                next_action = (
                    "若末行只有多餘的 @@，"
                    "移除該行，再送出原本要保存的變更。若還要改另一處，在該段填入完整原行和要增刪的內容。"
                )
        locations = "、".join(
            f"{match.start_line}–{match.end_line}" for match in error.candidates[:3]
        )
        details = f"候選行：{locations}。" if locations else ""
        if error.hunk_number is not None:
            details = f"第 {error.hunk_number} 段。" + details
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
                "本層已有相同標題。",
                "讀目前導覽，使用可區別工作的標題。",
            )
        )
    if isinstance(error, (InvalidMemoryContentError, InvalidTextError)):
        return ToolException(
            _rejected(
                "invalid_arguments",
                "文字含無法保存的字元或為空白。",
                "保留有效非空白正文並移除不合法字元。",
            )
        )
    if isinstance(error, InvalidMemorySourceError):
        return ToolException(
            _rejected(
                "source_not_available",
                "至少一個來源無效或超出目前範圍。",
                "核對導覽與固定訪談範圍。",
            )
        )
    if isinstance(error, MemoryItemNotFoundError):
        return ToolException(
            _rejected(
                "target_not_found",
                "目前可見範圍找不到目標。",
                "重讀對應導覽並選精確標題。",
            )
        )
    return ToolException(
        _rejected(
            "target_stale",
            "目前整理階段、寫入資格或版本已失效。",
            "請由 App 接續有效階段，勿重送過時修改。",
        )
    )
