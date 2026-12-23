"""三路候選依名次合併，再回讀完整的固定來源。"""

from contextlib import closing

import pytest
from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.search import ReferenceSearch
from caliburn.modules.occupation_reference.domain.ranking import (
    WindowSimilarities,
    fuse_rankings,
    rank_by_similarity,
)
from caliburn.modules.occupation_reference.infrastructure.lexical import (
    StoredLexicalIndex,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
)
from tests.unit.modules.occupation_reference.source_support import (
    FixedEmbedder,
    build_index,
    source_document,
)

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


def service(
    database: QdrantClient, embedder: FixedEmbedder, **kwargs: int
) -> ReferenceSearch:
    store = QdrantReferenceStore(database, "references", embedder.signature)
    return ReferenceSearch(store, embedder, StoredLexicalIndex(store), **kwargs)


def test_fusion_rewards_agreement_and_breaks_ties_by_identity() -> None:
    assert fuse_rankings([["b", "c"], ["c"], ["a"]]) == ["c", "a", "b"]


def test_long_query_adds_the_similarity_of_every_window_by_its_length() -> None:
    windows = [
        WindowSimilarities(3, {"a": 0.8, "b": 0.1}),
        WindowSimilarities(1, {"a": 0.2, "b": 0.9, "c": 0.9}),
    ]
    assert rank_by_similarity(windows) == ["a", "b", "c"]


def test_each_route_contributes_its_own_best_source() -> None:
    dense_first = source_document("A")
    task_only = source_document("B", overview="特有工作")
    lexical_only = source_document("C", overview="鍋爐點檢")
    documents = [dense_first, task_only, lexical_only]
    vectors = {
        text: [0.0, 1.0]
        for doc in documents
        for text in (doc.document_text, *(chunk.text for chunk in doc.chunks))
    }
    vectors[dense_first.document_text] = [1.0, 0.0]
    vectors[task_only.chunks[0].text] = [1.0, 0.0]
    embedder = FixedEmbedder(vectors)
    with closing(QdrantClient(":memory:")) as database:
        build_index(database, "references", documents, embedder)
        found = service(database, embedder, candidate_limit=1).search("鍋爐點檢")
    assert {document.ocs_code for document in found} == {"A", "B", "C"}


def test_search_returns_at_most_five_complete_sources() -> None:
    embedder = FixedEmbedder()
    documents = [source_document(f"OC{index}") for index in range(6)]
    with closing(QdrantClient(":memory:")) as database:
        build_index(database, "references", documents, embedder)
        found = service(database, embedder).search("網頁服務")
    assert len(found) == 5
    assert all(document in documents for document in found)
