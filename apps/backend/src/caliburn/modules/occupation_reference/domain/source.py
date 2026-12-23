"""Preserve validated sources and project cleaned JSON into D/T search bodies."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from ocs_contract.models import Notes, OCSDocument, OcuUnit

from caliburn.modules.occupation_reference.domain.cleaning import clean_document
from caliburn.modules.occupation_reference.domain.errors import (
    DuplicateReferenceVersionError,
    InvalidReferenceSourceError,
    ReferenceDutyNotFoundError,
)

PREPROCESSING = "ocs_clean_document_v1"

type TextKind = Literal["document", "overview", "task"]


@dataclass(frozen=True)
class DutyEntry:
    """固定來源中的一項職責，含底下全部任務，連同它們引用的註解。"""

    duty_id: str
    unit: OcuUnit
    notes: Notes | None


@dataclass(frozen=True)
class SearchChunk:
    chunk_id: str
    kind: TextKind
    text: str


@dataclass(frozen=True)
class ReferenceDocument:
    reference_id: str
    source_sha256: str
    source_file: str
    source_utf8: str
    source: OCSDocument
    document_text: str
    chunks: tuple[SearchChunk, ...]
    duties: tuple[DutyEntry, ...]

    @property
    def ocs_code(self) -> str:
        return self.source.ocs_profile.ocs_code

    @property
    def title(self) -> str:
        """職業名稱；來源沒有時用職類名稱，再沒有就用代碼。"""
        names = self.source.ocs_profile.ocs_name
        name = (names.occupation_name or names.job_category_name) if names else None
        return name or self.ocs_code

    def duty(self, duty_id: str) -> DutyEntry:
        for duty in self.duties:
            if duty.duty_id == duty_id:
                return duty
        raise ReferenceDutyNotFoundError("reference duty not found")

    def search_entries(self) -> Iterator[SearchEntry]:
        """全文、概述與各任務各成一項；身分固定，重建索引時不變。"""
        yield SearchEntry(self.reference_id, "document", self.document_text, self)
        for chunk in self.chunks:
            entry_id = uuid5(NAMESPACE_URL, f"{self.reference_id}:{chunk.chunk_id}")
            yield SearchEntry(str(entry_id), chunk.kind, chunk.text, self)


@dataclass(frozen=True)
class SearchEntry:
    """索引中的一項：用來比對的文字，以及它所屬的公版。"""

    entry_id: str
    kind: TextKind
    text: str
    document: ReferenceDocument


@dataclass(frozen=True)
class ReferenceSelection:
    """一次索引收錄的公版；同一職類只收一版，避免重複來源占滿搜尋結果。"""

    documents: tuple[ReferenceDocument, ...]

    def __post_init__(self) -> None:
        if len({document.ocs_code for document in self.documents}) != len(
            self.documents
        ):
            raise DuplicateReferenceVersionError("select one source per OCS code")

    def search_entries(self) -> Iterator[SearchEntry]:
        for document in self.documents:
            yield from document.search_entries()


def build_reference(source_utf8: str, *, source_file: str) -> ReferenceDocument:
    source = OCSDocument.model_validate_json(source_utf8)
    code = source.ocs_profile.ocs_code
    if not code.strip() or code == "Unknown":
        raise InvalidReferenceSourceError("a public source must have an OCS code")
    digest = hashlib.sha256(source_utf8.encode("utf-8")).hexdigest()
    reference_id = str(uuid5(NAMESPACE_URL, f"caliburn:ocs:{code}:{digest}"))
    cleaned = clean_document(source)
    profile = cleaned["ocs_profile"]
    overview = {key: value for key, value in cleaned.items() if key != "ocs_content"}
    chunks = [
        SearchChunk(
            "overview",
            "overview",
            json.dumps(overview, ensure_ascii=False),
        )
    ]
    duties = []
    units = source.ocs_content.ocu_units if source.ocs_content else []
    # Cleaning preserves source collection shapes and order.
    cleaned_content = cleaned.get("ocs_content", {})
    assert isinstance(cleaned_content, dict)
    cleaned_units = cleaned_content.get("ocu_units", [])
    assert isinstance(cleaned_units, list)
    for unit_index, (unit, cleaned_unit) in enumerate(
        zip(units or [], cleaned_units, strict=True), 1
    ):
        duty_id = f"u{unit_index}"
        duties.append(DutyEntry(duty_id, unit, source.notes))
        assert isinstance(cleaned_unit, dict)
        cleaned_groups = cleaned_unit.get("tasks", [])
        assert isinstance(cleaned_groups, list)
        for task_index, cleaned_group in enumerate(cleaned_groups, 1):
            text = json.dumps(
                {
                    "ocs_profile": profile,
                    "ocu_name": cleaned_unit.get("ocu_name"),
                    "task_group": cleaned_group,
                    "notes": cleaned.get("notes"),
                },
                ensure_ascii=False,
            )
            chunks.append(SearchChunk(f"{duty_id}-t{task_index}", "task", text))
    return ReferenceDocument(
        reference_id,
        digest,
        source_file,
        source_utf8,
        source,
        json.dumps(cleaned, ensure_ascii=False),
        tuple(chunks),
        tuple(duties),
    )
