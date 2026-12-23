"""公版搜尋與回讀用例；排名規則由領域層決定。"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from caliburn.modules.occupation_reference.domain.ranking import (
    DENSE_ROUTES,
    WindowSimilarities,
    rank_references,
)
from caliburn.modules.occupation_reference.domain.source import (
    DutyEntry,
    ReferenceDocument,
    TextKind,
)


@dataclass(frozen=True)
class QueryWindow:
    """查詢的一段與它的 token 數。"""

    vector: list[float]
    token_count: int


class QueryEmbedder(Protocol):
    def embed_query(self, query: str) -> list[QueryWindow]:
        """不限長度；超過模型輸入上限時分成重疊的多段，不截斷。"""
        ...


class ReferenceStore(Protocol):
    def require_ready(self) -> None: ...

    def similarities(
        self, vector: list[float], *, kinds: tuple[TextKind, ...]
    ) -> dict[str, float]:
        """每份公版的相似度，取指定種類中最相近的一項。"""
        ...

    def read(self, reference_id: str) -> ReferenceDocument: ...


class LexicalIndex(Protocol):
    def search(self, query: str, *, limit: int) -> list[str]: ...


class ReferenceSearch:
    """同步用例；非同步的呼叫者以背景執行緒使用。"""

    def __init__(
        self,
        store: ReferenceStore,
        embedder: QueryEmbedder,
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
        ranked = rank_references(
            self._lexical.search(query, limit=self._candidate_limit),
            (self._similarities(windows, kinds) for kinds in DENSE_ROUTES),
            candidate_limit=self._candidate_limit,
        )
        return [self._store.read(reference_id) for reference_id in ranked]

    def read(self, reference_id: str) -> ReferenceDocument:
        self._store.require_ready()
        return self._store.read(reference_id)

    def read_duty(self, reference_id: str, duty_id: str) -> DutyEntry:
        return self.read(reference_id).duty(duty_id)

    def _similarities(
        self, windows: list[QueryWindow], kinds: tuple[TextKind, ...]
    ) -> Iterator[WindowSimilarities]:
        for window in windows:
            yield WindowSimilarities(
                window.token_count,
                self._store.similarities(window.vector, kinds=kinds),
            )
