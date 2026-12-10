"""Lexical, document and task routes fused by RRF at the public search boundary."""

from contextlib import closing

import pytest
from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceProviderError,
    ReferenceQueryError,
)
from caliburn.modules.occupation_reference.application.search import (
    RRF_K,
    ReferenceSearch,
)
from caliburn.modules.occupation_reference.domain.source import ReferenceDocument
from caliburn.modules.occupation_reference.infrastructure.lexical import (
    StoredLexicalIndex,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
    index_references,
)
from tests.unit.modules.occupation_reference.source_support import (
    FixedEmbedder,
    source_document,
)

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


def service(
    database: QdrantClient, embedder: FixedEmbedder, **kwargs: int
) -> ReferenceSearch:
    store = QdrantReferenceStore(database, "references", embedder.signature)
    return ReferenceSearch(store, embedder, StoredLexicalIndex(store), **kwargs)


def test_three_routes_are_fused_by_reciprocal_rank_without_reranking() -> None:
    dense_first = source_document("A")
    task_only = source_document("B", overview="特有工作")
    lexical_only = source_document("C", overview="鍋爐點檢")
    vectors = {
        chunk.text: [0.0, 1.0]
        for doc in (dense_first, task_only, lexical_only)
        for chunk in doc.chunks
    }
    vectors[dense_first.document_text] = [1.0, 0.0]
    vectors[task_only.document_text] = [0.0, 1.0]
    vectors[lexical_only.document_text] = [0.0, 1.0]
    vectors[task_only.chunks[0].text] = [1.0, 0.0]
    embedder = FixedEmbedder(vectors)
    with closing(QdrantClient(":memory:")) as database:
        index_references(
            database, "references", [dense_first, task_only, lexical_only], embedder
        )
        result = service(database, embedder, candidate_limit=1).search(
            "鍋爐點檢", limit=5
        )
    assert result.candidate_count == 3
    by_code = {hit.document.ocs_code: hit for hit in result.hits}
    assert set(by_code) == {"A", "B", "C"}
    lexical = by_code["C"]
    assert lexical.lexical_score is not None and lexical.lexical_score > 0
    assert lexical.document_cosine is None and lexical.task_cosine is None
    assert lexical.fused_score == pytest.approx(1 / (RRF_K + 1))
    task = by_code["B"]
    assert task.lexical_score is None and task.document_cosine is None
    assert task.task_cosine == pytest.approx(1.0)
    assert task.overview_matched
    assert len(task.document.tasks) == 3
    assert by_code["A"].document_cosine == pytest.approx(1.0)


def test_documents_in_more_routes_rank_first_and_ties_use_reference_id() -> None:
    first = source_document("A", overview="鍋爐點檢")
    second = source_document("B")
    third = source_document("C")
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        index_references(database, "references", [first, second, third], embedder)
        result = service(database, embedder, candidate_limit=3).search(
            "鍋爐點檢", limit=5
        )
    hits = list(result.hits)
    assert hits[0].document.ocs_code == "A"
    assert hits[0].fused_score > hits[1].fused_score
    scores = [hit.fused_score for hit in hits]
    assert scores == sorted(scores, reverse=True)
    for left, right in zip(hits, hits[1:], strict=False):
        if left.fused_score == right.fused_score:
            assert left.document.reference_id < right.document.reference_id


def test_final_quota_truncates_after_fusion() -> None:
    embedder = FixedEmbedder()
    documents = [source_document(code) for code in ("A", "B", "C")]
    with closing(QdrantClient(":memory:")) as database:
        index_references(database, "references", documents, embedder)
        result = service(database, embedder).search("網頁服務", limit=2)
    assert result.candidate_count == 3
    assert len(result.hits) == 2


def test_lexical_index_is_built_once_from_the_stored_sources() -> None:
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        index_references(database, "references", [source_document("A")], embedder)
        store = QdrantReferenceStore(database, "references", embedder.signature)
        calls = []
        original = store.documents

        def counted() -> list[ReferenceDocument]:
            calls.append(1)
            return original()

        store.documents = counted  # type: ignore[method-assign]
        search = ReferenceSearch(store, embedder, StoredLexicalIndex(store))
        search.search("網頁服務")
        search.search("介面製作")
    assert calls == [1]


@pytest.mark.parametrize("dense", [[0.0, 0.0], [1.0], [float("nan"), 1.0]])
def test_invalid_query_embedding_is_failure(dense: list[float]) -> None:
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        index_references(database, "references", [source_document()], embedder)
        store = QdrantReferenceStore(database, "references", embedder.signature)
        search = ReferenceSearch(
            store, FixedEmbedder({"工作": dense}), StoredLexicalIndex(store)
        )
        with pytest.raises(ReferenceProviderError, match="query embedding"):
            search.search("工作")


@pytest.mark.parametrize("query,limit", [(" ", 5), ("x" * 12_001, 5), ("工作", 6)])
def test_invalid_query_is_rejected_before_accessing_index(
    query: str, limit: int
) -> None:
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        store = QdrantReferenceStore(database, "missing", embedder.signature)
        search = ReferenceSearch(store, embedder, StoredLexicalIndex(store))
        with pytest.raises(ReferenceQueryError):
            search.search(query, limit=limit)
