"""JD 擁有的說明與補充事項；正文只由根控制修改。"""

from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, validate_call

from caliburn.modules.job_description.domain.errors import InvalidTextError
from caliburn.shared.domain.base_entity import BaseEntity


class SupplementaryNote(BaseEntity[UUID]):
    text: str = Field(frozen=True)

    @field_validator("text")
    @classmethod
    def _require_text(cls, value: str) -> str:
        if not value.strip():
            raise InvalidTextError("正文不可為空白")
        return value

    @validate_call(config=ConfigDict(strict=True))
    def _update_text(self, *, text: str) -> bool:
        candidate = self._require_text(text)
        if candidate == self.text:
            return False
        object.__setattr__(self, "text", candidate)
        return True
