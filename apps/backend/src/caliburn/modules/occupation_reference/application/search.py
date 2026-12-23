"""公版搜尋與回讀用例。

檢索策略由 2026-12 的檢索評估選定：字元雙詞 BM25、全文向量、概述／任務向量
三路各取固定數量，以名次合併，不重排。
"""

from dataclasses import dataclass
from typing import Literal, Protocol

from ocs_contract.models import Notes

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceNotFoundError,
)
from caliburn.modules.occupation_reference.application.models import (
    Embedder,
    QueryWindow,
)
from caliburn.modules.occupation_reference.domain.ranking import (
    fuse_rankings,
    rank_by_similarity,
)
from caliburn.modules.occupation_reference.domain.source import (
    ReferenceDocument,
    TaskEntry,
)

MAX_RESULTS = 5

type DenseRoute = Literal["document", "task"]


class ReferenceStore(Protocol):
    def require_ready(self) -> None: ...

    def similarities(
        self, vector: list[float], *, route: DenseRoute
    ) -> dict[str, float]: ...

    def read(self, reference_id: str) -> ReferenceDocument: ...


class LexicalIndex(Protocol):
    def search(self, query: str, *, limit: int) -> list[str]: ...


@dataclass(frozen=True)
class ReferenceTask:
    """固定來源中的完整任務群組，連同它引用的註解。"""

    entry: TaskEntry
    notes: Notes | None


class ReferenceSearch:
    """同步用例；非同步的呼叫者以背景執行緒使用。"""

    def __init__(
        self,
        store: ReferenceStore,
        embedder: Embedder,
        lexical: LexicalIndex,
        *,
        candidate_limit: int = 20,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._lexical = lexical
        self._candidate_limit = candidate_limit

    def search(self, query: str) -> list[ReferenceDocument]:
        """找最多五份相近的公版，最相近的在前。"""
        self._store.require_ready()
        windows = self._embedder.embed_query(query)
        ranked = fuse_rankings(
            (
                self._lexical.search(query, limit=self._candidate_limit),
                self._rank_dense(windows, route="document"),
                self._rank_dense(windows, route="task"),
            )
        )
        return [self._store.read(reference_id) for reference_id in ranked[:MAX_RESULTS]]

    def _rank_dense(
        self, windows: list[QueryWindow], *, route: DenseRoute
    ) -> list[str]:
        return rank_by_similarity(
            (
                (window.weight, self._store.similarities(window.vector, route=route))
                for window in windows
            ),
            limit=self._candidate_limit,
        )

    def read(self, reference_id: str) -> ReferenceDocument:
        self._store.require_ready()
        return self._store.read(reference_id)

    def read_task(self, reference_id: str, task_id: str) -> ReferenceTask:
        document = self.read(reference_id)
        entry = document.task(task_id)
        if entry is None:
            raise ReferenceNotFoundError("reference task not found")
        return ReferenceTask(entry, document.source.notes)
