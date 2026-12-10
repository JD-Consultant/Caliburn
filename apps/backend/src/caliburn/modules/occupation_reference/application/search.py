"""Reference search use case: lexical, document and task routes fused by RRF.

The policy is the one selected by the pooled retrieval evaluation: BM25 over
character bigrams, full-document dense and overview/task dense candidates, each
limited per route, fused by reciprocal rank (k=60) without reranking.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from ocs_contract.models import Notes

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceNotFoundError,
    ReferenceProviderError,
    ReferenceQueryError,
)
from caliburn.modules.occupation_reference.application.models import Embedder
from caliburn.modules.occupation_reference.domain.source import (
    ReferenceDocument,
    TaskEntry,
)

RRF_K = 60


@dataclass(frozen=True)
class Candidate:
    reference_id: str
    cosine: float
    task_ids: tuple[str, ...] = ()
    overview_matched: bool = False


class ReferenceStore(Protocol):
    def validate_index(self) -> None: ...
    def search(
        self, dense: list[float], *, route: str, limit: int
    ) -> list[Candidate]: ...
    def read(self, reference_id: str) -> ReferenceDocument: ...


class LexicalIndex(Protocol):
    def search(self, query: str, *, limit: int) -> list[tuple[str, float]]: ...


@dataclass(frozen=True)
class ReferenceHit:
    document: ReferenceDocument
    document_cosine: float | None
    task_cosine: float | None
    matched_task_ids: tuple[str, ...]
    overview_matched: bool
    lexical_score: float | None
    fused_score: float


@dataclass(frozen=True)
class SearchResult:
    hits: tuple[ReferenceHit, ...]
    candidate_count: int


@dataclass(frozen=True)
class ReferenceTask:
    reference_id: str
    source_sha256: str
    entry: TaskEntry
    notes: Notes | None


class ReferenceSearch:
    """Searches with borrowed model and store resources managed by the caller."""

    def __init__(
        self,
        store: ReferenceStore,
        embedder: Embedder,
        lexical: LexicalIndex,
        *,
        candidate_limit: int = 20,
    ) -> None:
        if not 1 <= candidate_limit <= 80:
            raise ValueError("candidate_limit must be between 1 and 80")
        self.store = store
        self.embedder = embedder
        self.lexical = lexical
        self.candidate_limit = candidate_limit

    def search_work_descriptions(self, descriptions: Sequence[str]) -> SearchResult:
        return self.search("\n\n".join(descriptions))

    def search(self, query: str, *, limit: int = 5) -> SearchResult:
        if not query.strip() or len(query) > 12_000 or not 1 <= limit <= 5:
            raise ReferenceQueryError("invalid query or final reference quota")
        self.store.validate_index()
        dense = self.embedder.embed_query(query).dense
        if (
            len(dense) != self.embedder.signature.dim
            or not all(math.isfinite(value) for value in dense)
            or not any(dense)
        ):
            raise ReferenceProviderError("invalid query embedding")
        ranked = self.lexical.search(query, limit=self.candidate_limit)
        lexical = dict(ranked)
        if (
            len(lexical) != len(ranked)
            or len(lexical) > self.candidate_limit
            or not all(math.isfinite(score) and score > 0 for score in lexical.values())
        ):
            raise ReferenceProviderError("invalid lexical candidates")
        routes = {}
        for route in ("document", "task"):
            candidates = self.store.search(
                dense, route=route, limit=self.candidate_limit
            )
            if (
                len({hit.reference_id for hit in candidates}) != len(candidates)
                or len(candidates) > self.candidate_limit
                or any(not math.isfinite(hit.cosine) for hit in candidates)
            ):
                raise ReferenceProviderError("invalid candidate groups")
            routes[route] = {hit.reference_id: hit for hit in candidates}
        fused: dict[str, float] = {}
        for ranking in (lexical, routes["document"], routes["task"]):
            for rank, reference_id in enumerate(ranking, 1):
                fused[reference_id] = fused.get(reference_id, 0.0) + 1 / (RRF_K + rank)
        selected = sorted(fused, key=lambda key: (-fused[key], key))[:limit]
        hits = []
        for reference_id in selected:
            doc = self.store.read(reference_id)
            document_hit = routes["document"].get(reference_id)
            task_hit = routes["task"].get(reference_id)
            task_ids = task_hit.task_ids if task_hit else ()
            if not set(task_ids) <= {task.task_id for task in doc.tasks}:
                raise ReferenceProviderError(
                    "candidate task identity does not match its source"
                )
            hits.append(
                ReferenceHit(
                    doc,
                    document_hit.cosine if document_hit else None,
                    task_hit.cosine if task_hit else None,
                    task_ids,
                    task_hit.overview_matched if task_hit else False,
                    lexical.get(reference_id),
                    fused[reference_id],
                )
            )
        return SearchResult(tuple(hits), len(fused))

    def read(self, reference_id: str) -> ReferenceDocument:
        self.store.validate_index()
        return self.store.read(reference_id)

    def read_task(self, reference_id: str, task_id: str) -> ReferenceTask:
        """Read a complete task group within its pinned source version."""
        document = self.read(reference_id)
        entry = next(
            (entry for entry in document.tasks if entry.task_id == task_id), None
        )
        if entry is None:
            raise ReferenceNotFoundError("reference task not found")
        return ReferenceTask(
            document.reference_id, document.source_sha256, entry, document.source.notes
        )
