"""公版來源違反領域規則時的具名失敗。"""

from caliburn.shared.domain.domain_error import DomainError


class InvalidReferenceSourceError(DomainError):
    """來源缺少職能基準代碼，不能成為可引用的公版。"""


class ReferenceDutyNotFoundError(DomainError):
    """公版沒有這項職責。"""


class DuplicateReferenceVersionError(DomainError):
    """同一職能基準代碼選了多個版本，搜尋結果會互相重複。"""
