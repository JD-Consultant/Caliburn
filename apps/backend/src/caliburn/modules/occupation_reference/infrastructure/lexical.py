"""In-process BM25 over character bigrams of every public source string.

This reproduces the lexical route of the retrieval evaluation: Lucene BM25
(k1=0.9, b=0.4, non-negative idf) over adjacent letter/digit pairs inside each
whitespace-separated segment of every JSON string in the source.
"""

from __future__ import annotations

import json
import math
import threading
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from itertools import pairwise
from typing import Any, Protocol

from caliburn.modules.occupation_reference.domain.source import ReferenceDocument

BM25_K1 = 0.9
BM25_B = 0.4


def source_strings(document_text: str) -> Iterator[str]:
    """Yield every JSON string value in document order."""

    def walk(value: Any) -> Iterator[str]:
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)

    return walk(json.loads(document_text))


def character_bigrams(text: str) -> list[str]:
    terms: list[str] = []
    for segment in text.split():
        chars = [char for char in segment if char.isalnum()]
        terms.extend(left + right for left, right in pairwise(chars))
    return terms


class BM25Index:
    def __init__(self, sources: Iterable[tuple[str, Sequence[str]]]) -> None:
        self._ids: list[str] = []
        self._frequencies: list[Counter[str]] = []
        for reference_id, strings in sources:
            self._ids.append(reference_id)
            self._frequencies.append(
                Counter(term for text in strings for term in character_bigrams(text))
            )
        self._lengths = [sum(counts.values()) for counts in self._frequencies]
        average = sum(self._lengths) / len(self._lengths) if self._lengths else 0.0
        self._norms = [
            BM25_K1 * (1 - BM25_B + BM25_B * length / average) if average else BM25_K1
            for length in self._lengths
        ]
        document_frequency = Counter(
            term for counts in self._frequencies for term in counts
        )
        total = len(self._ids)
        self._idf = {
            term: math.log(1 + (total - count + 0.5) / (count + 0.5))
            for term, count in document_frequency.items()
        }

    def search(self, query: str, *, limit: int) -> list[tuple[str, float]]:
        scores = [0.0] * len(self._ids)
        for term, query_count in Counter(character_bigrams(query)).items():
            idf = self._idf.get(term)
            if idf is None:
                continue
            for position, counts in enumerate(self._frequencies):
                frequency = counts.get(term, 0)
                if frequency:
                    scores[position] += (
                        query_count
                        * idf
                        * frequency
                        * (BM25_K1 + 1)
                        / (frequency + self._norms[position])
                    )
        ranked = sorted(
            (
                (reference_id, score)
                for reference_id, score in zip(self._ids, scores, strict=True)
                if score > 0
            ),
            key=lambda hit: (-hit[1], hit[0]),
        )
        return ranked[:limit]


class SourceCorpus(Protocol):
    def documents(self) -> list[ReferenceDocument]: ...


class StoredLexicalIndex:
    """Build the immutable index from the ready store on first use."""

    def __init__(self, corpus: SourceCorpus) -> None:
        self._corpus = corpus
        self._lock = threading.Lock()
        self._index: BM25Index | None = None

    def search(self, query: str, *, limit: int) -> list[tuple[str, float]]:
        with self._lock:
            if self._index is None:
                self._index = BM25Index(
                    (
                        document.reference_id,
                        list(source_strings(document.document_text)),
                    )
                    for document in self._corpus.documents()
                )
            index = self._index
        return index.search(query, limit=limit)
