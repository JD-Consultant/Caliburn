"""保留模型可採取行動的公版拒絕；未知程式錯誤仍向外傳遞。"""

import json
from collections.abc import Iterator
from contextlib import contextmanager

from langchain_core.tools import ToolException
from pydantic import ValidationError
from pydantic.v1 import ValidationError as ValidationErrorV1

from caliburn.modules.model_references.contracts import ModelReferenceError
from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceNotFoundError,
    ReferenceProviderError,
    ReferenceUnavailableError,
)
from caliburn.modules.occupation_reference.domain.errors import (
    ReferenceDutyNotFoundError,
)


def rejection(code: str, message: str, next_action: str) -> str:
    return json.dumps(
        {
            "status": "rejected",
            "code": code,
            "message": message,
            "next_action": next_action,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def invalid_search_arguments(error: ValidationError | ValidationErrorV1) -> str:
    return rejection(
        "invalid_arguments",
        "這個工具不需要參數；這次沒有搜尋。",
        "傳 {}，會自動用員工說過的內容搜尋。",
    )


def invalid_read_arguments(error: ValidationError | ValidationErrorV1) -> str:
    return rejection(
        "invalid_arguments",
        "reference_id 或 duty_id 的格式不對；這次沒有讀取。",
        (
            "reference_id 照工具給的短碼填，例如 occupation_101；"
            "duty_id 填公版裡那一項職責的編號，例如 u2，要讀整份概要時填 null。"
        ),
    )


@contextmanager
def reference_errors() -> Iterator[None]:
    try:
        yield
    except ModelReferenceError as error:
        raise ToolException(
            rejection(
                "invalid_reference",
                "找不到這個公版短碼。",
                "照工具給過的短碼填，例如 occupation_101；找不到短碼時，再搜尋一次。",
            )
        ) from error
    except (ReferenceNotFoundError, ReferenceDutyNotFoundError) as error:
        raise ToolException(
            rejection(
                "reference_not_found",
                "找不到這份公版，或公版裡沒有這項職責。",
                (
                    "核對 reference_id 和 duty_id，照原樣填；還是找不到，就照"
                    "員工說的繼續訪談，不改用名稱相近的公版。"
                ),
            )
        ) from error
    except ReferenceIndexError as error:
        raise ToolException(
            rejection(
                "reference_index_incompatible",
                "公版搜尋目前不能用。",
                ("不要重試，照員工說的繼續訪談。這是工具故障，不代表沒有相近的公版。"),
            )
        ) from error
    except ReferenceProviderError as error:
        raise ToolException(
            rejection(
                "reference_provider_invalid_response",
                "公版服務回傳的資料有問題，這次沒有可用的結果。",
                "照員工說的繼續訪談。這是工具故障，不代表沒有相近的公版。",
            )
        ) from error
    except ReferenceUnavailableError as error:
        raise ToolException(
            rejection(
                "reference_service_unavailable",
                "公版服務暫時連不上，這次沒有結果。",
                (
                    "先照員工說的繼續訪談，要用公版時再試一次。這是工具故障，"
                    "不代表沒有相近的公版。"
                ),
            )
        ) from error


def encode_result(value: object, *, max_characters: int) -> str:
    result = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(result) > max_characters:
        raise ToolException(
            rejection(
                "read_limit_exceeded",
                "這次的公版資料太長，沒有回傳內容。",
                (
                    "讀整份概要時，改填 duty_id，一次讀一項職責；還是太長，就"
                    "照員工說的繼續訪談。不要當成已經讀過。"
                ),
            )
        )
    return result
