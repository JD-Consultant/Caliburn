"""職責權重的值域；各職責合計由 JD 根計算，不在此判斷。"""

from pydantic import field_validator

from caliburn.modules.job_description.domain.errors import InvalidDutyWeightError
from caliburn.shared.domain.base_domain_primitive import BaseDomainPrimitive


class DutyWeight(BaseDomainPrimitive[int]):
    """占整個職位的百分比。"""

    @field_validator("value")
    @classmethod
    def _require_percentage(cls, value: int) -> int:
        if not 0 <= value <= 100:
            raise InvalidDutyWeightError("職責權重須為 0–100 的整數百分比")
        return value
