"""固定來源與就緒標記使用真 Qdrant SDK 的記憶體模式。"""

from contextlib import closing
from dataclasses import replace

import httpx
import pytest
from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceNotFoundError,
    ReferenceProviderError,
    ReferenceUnavailableError,
)
from caliburn.modules.occupation_reference.application.search import ReferenceSearch
from caliburn.modules.occupation_reference.domain.errors import (
    DuplicateReferenceVersionError,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
    index_references,
)
from tests.unit.modules.occupation_reference.source_support import (
    FixedEmbedder,
    FixedLexical,
    source_document,
)

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


def test_indexed_sources_are_searchable_and_readable_in_full() -> None:
    doc = source_document()
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        assert (
            index_references(database, "references", [doc], embedder, batch_size=2) == 5
        )
        assert max(embedder.batch_sizes) <= 2
        search = ReferenceSearch(
            QdrantReferenceStore(database, "references", embedder.signature),
            embedder,
            FixedLexical(),
        )
        assert search.search("網頁") == [doc]
        assert search.read(doc.reference_id) == doc
        assert search.read_task(doc.reference_id, "u1-t3").entry == doc.tasks[2]
        with pytest.raises(ReferenceNotFoundError):
            search.read(source_document("OC2").reference_id)
        with pytest.raises(ReferenceNotFoundError):
            search.read_task(doc.reference_id, "u9-t1")


def test_index_built_by_another_model_is_not_used() -> None:
    embedder = FixedEmbedder()
    other = replace(embedder.signature, revision="weights:other;policy:1")
    with closing(QdrantClient(":memory:")) as database:
        index_references(database, "references", [source_document()], embedder)
        with pytest.raises(ReferenceIndexError, match="differs"):
            QdrantReferenceStore(database, "references", other).require_ready()


def test_index_accepts_one_version_per_code_and_never_overwrites() -> None:
    doc = source_document()
    embedder = FixedEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        with pytest.raises(DuplicateReferenceVersionError):
            index_references(database, "references", [doc, doc], embedder)
        assert not database.collection_exists("references")
        index_references(database, "references", [doc], embedder)
        with pytest.raises(ReferenceIndexError, match="new collection"):
            index_references(database, "references", [doc], embedder)


class FailingEmbedder(FixedEmbedder):
    def embed(self, texts: list[str]) -> list[list[float]]:
        if self.batch_sizes:
            raise ReferenceProviderError("embedding failed")
        return super().embed(texts)


def test_interrupted_build_is_never_ready() -> None:
    embedder = FailingEmbedder()
    with closing(QdrantClient(":memory:")) as database:
        with pytest.raises(ReferenceProviderError):
            index_references(
                database, "references", [source_document()], embedder, batch_size=2
            )
        with pytest.raises(ReferenceIndexError, match="not ready"):
            QdrantReferenceStore(
                database, "references", embedder.signature
            ).require_ready()


@pytest.mark.parametrize(
    "status,expected_error",
    [
        (None, ReferenceUnavailableError),
        (404, ReferenceIndexError),
        (503, ReferenceUnavailableError),
        (400, ReferenceProviderError),
    ],
)
def test_store_failures_keep_their_application_meaning(
    status: int | None, expected_error: type[Exception]
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if status is None:
            raise httpx.ConnectError("offline", request=request)
        return httpx.Response(status, json={"status": {"error": "synthetic"}})

    with closing(
        QdrantClient(
            url="http://qdrant.test:6333",
            check_compatibility=False,
            transport=httpx.MockTransport(respond),
        )
    ) as database:
        store = QdrantReferenceStore(database, "references", FixedEmbedder.signature)
        with pytest.raises(expected_error):
            store.require_ready()
