"""純文字編修拒絕；訊息與定位資料不攜帶正文。"""

from dataclasses import dataclass
from typing import Literal

from caliburn.shared.domain.text_editing.patches import V4ASyntaxReason

type TextEditErrorCode = Literal[
    "invalid_patch",
    "patch_context_not_found",
    "ambiguous_patch_context",
    "patch_limit_exceeded",
]

type TextMismatchReason = Literal[
    "anchor_not_found",
    "wrong_list_marker",
    "line_not_found",
    "lines_not_adjacent",
    "context_out_of_order",
    "context_not_at_end",
]
type TextLimitReason = Literal[
    "body_too_long",
    "patch_too_long",
    "too_many_hunks",
    "scan_too_large",
    "revised_body_too_long",
]
type TextEditReason = (
    V4ASyntaxReason | TextMismatchReason | TextLimitReason | Literal["multiple_matches"]
)


@dataclass(frozen=True, slots=True)
class TextMatch:
    start_line: int
    end_line: int


class TextEditError(ValueError):
    """Patch 拒絕與有界候選位置；不洩漏來源或輸入文字。"""

    def __init__(
        self,
        code: TextEditErrorCode,
        reason: TextEditReason,
        *,
        hunk_number: int | None = None,
        source_line_number: int | None = None,
        candidates: tuple[TextMatch, ...] = (),
    ) -> None:
        super().__init__(reason)
        self.code = code
        self.reason: TextEditReason = reason
        self.hunk_number = hunk_number
        # 段內第幾行原文；新增行不算。
        self.source_line_number = source_line_number
        self.candidates = candidates


class InvalidTextError(ValueError):
    """文字含 PostgreSQL UTF-8 無法保存的字元。"""
