"""職責權重的合計；單項值域由 DutyWeight 維護。"""

from collections.abc import Iterable


def total_duty_weight(weights: Iterable[int | None]) -> int | None:
    """合計已填的權重；都未填時為 None。不是 100 仍可保存，由畫面與匯出提示。"""
    filled = tuple(weight for weight in weights if weight is not None)
    return sum(filled) if filled else None
