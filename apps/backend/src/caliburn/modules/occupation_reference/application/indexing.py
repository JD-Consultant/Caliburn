"""建立公版索引用例：全部寫入後才發布，中途失敗的索引不會被使用。"""

from collections.abc import Iterable, Sequence
from itertools import batched
from typing import Protocol

from caliburn.modules.occupation_reference.domain.source import (
    ReferenceDocument,
    ReferenceSelection,
    SearchEntry,
)


class TextEmbedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class ReferenceIndex(Protocol):
    def create(self) -> None:
        """只建立全新的索引；同名索引已存在時拒絕，不覆寫。"""
        ...

    def add(
        self, entries: Sequence[SearchEntry], vectors: Sequence[list[float]]
    ) -> None: ...

    def publish(self) -> None:
        """標記索引完整，之後才能用來搜尋。"""
        ...


class ReferenceIndexing:
    def __init__(
        self, index: ReferenceIndex, embedder: TextEmbedder, *, batch_size: int = 32
    ) -> None:
        self._index = index
        self._embedder = embedder
        self._batch_size = batch_size

    def build(self, documents: Iterable[ReferenceDocument]) -> int:
        """以選定的公版建立索引，回傳寫入的項目數。"""
        selection = ReferenceSelection(tuple(documents))
        self._index.create()
        count = 0
        for entries in batched(
            selection.search_entries(), self._batch_size, strict=False
        ):
            self._index.add(
                entries, self._embedder.embed([entry.text for entry in entries])
            )
            count += len(entries)
        self._index.publish()
        return count
