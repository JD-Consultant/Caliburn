"""讀取公版 JSON；不改動來源檔。"""

from pathlib import Path

from ocs_contract.models import OCSDocument

from caliburn.modules.occupation_reference.domain.content_rules import (
    content_problems,
)
from caliburn.modules.occupation_reference.domain.source import (
    ReferenceDocument,
    build_reference,
)


def read_references(source: Path) -> list[ReferenceDocument]:
    """讀取資料夾內選定的公版；保留原始文字與相對路徑。"""
    if not source.is_dir():
        raise ValueError("selected source directory does not exist")
    return [
        build_reference(
            path.read_bytes().decode("utf-8"),
            source_file=path.relative_to(source).as_posix(),
        )
        for path in sorted(source.rglob("*.json"))
    ]


def json_problems(source: Path) -> list[str]:
    """核對單一 JSON 的格式與內容規則。"""
    try:
        document = OCSDocument.model_validate_json(source.read_bytes())
    except (OSError, ValueError) as error:
        return [str(error)]
    return content_problems(document)
