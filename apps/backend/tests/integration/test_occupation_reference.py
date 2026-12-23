"""Isolated real-Qdrant publication, search and failure behavior."""

import os
from collections.abc import Iterator
from dataclasses import replace
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceProviderError,
)
from caliburn.modules.occupation_reference.application.search import ReferenceSearch
from caliburn.modules.occupation_reference.domain.errors import (
    ReferenceDutyNotFoundError,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
)
from tests.unit.modules.occupation_reference.source_support import (
    FixedEmbedder,
    FixedLexical,
    build_index,
    source_document,
)


@pytest.fixture
def database() -> Iterator[tuple[QdrantClient, str]]:
    url = os.environ.get("CALIBURN_REBUILD_TEST_QDRANT_URL")
    if not url:
        pytest.skip("set CALIBURN_REBUILD_TEST_QDRANT_URL for real Qdrant tests")
    parsed = urlparse(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.username
        or parsed.password
        or parsed.query
    ):
        pytest.fail("Qdrant tests require a loopback URL without credentials or query")
    # Qdrant's Windows gridstore still meets legacy path limits on long roots.
    collection = f"cr_{uuid4().hex}"
    client = QdrantClient(url=url, timeout=10, check_compatibility=False)
    try:
        yield client, collection
    finally:
        try:
            if client.collection_exists(collection):
                client.delete_collection(collection)
        finally:
            client.close()


def test_real_server_search_reads_and_immutable_publication(
    database: tuple[QdrantClient, str],
) -> None:
    client, collection = database
    document = source_document()
    embedder = FixedEmbedder()
    build_index(client, collection, [document], embedder, batch_size=2)
    service = ReferenceSearch(
        QdrantReferenceStore(client, collection, embedder.signature),
        embedder,
        FixedLexical(),
    )
    assert service.search("網頁") == [document]
    assert service.read_duty(document.reference_id, "u1") == document.duties[0]
    with pytest.raises(ReferenceDutyNotFoundError):
        service.read_duty(document.reference_id, "u4")
    with pytest.raises(ReferenceIndexError, match="new collection"):
        build_index(client, collection, [document], embedder)
    assert service.read(document.reference_id) == document
    wrong_model = replace(embedder.signature, revision="other-weights")
    with pytest.raises(ReferenceIndexError):
        QdrantReferenceStore(client, collection, wrong_model).require_ready()


def test_failed_real_server_build_remains_unpublished(
    database: tuple[QdrantClient, str],
) -> None:
    client, collection = database

    class FailingEmbedder(FixedEmbedder):
        def embed(self, texts: list[str]) -> list[list[float]]:
            if self.batch_sizes:
                raise ReferenceProviderError("injected model failure")
            return super().embed(texts)

    embedder = FailingEmbedder()
    with pytest.raises(ReferenceProviderError):
        build_index(client, collection, [source_document()], embedder, batch_size=1)
    assert client.count(collection, exact=True).count == 1
    service = ReferenceSearch(
        QdrantReferenceStore(client, collection, embedder.signature),
        embedder,
        FixedLexical(),
    )
    with pytest.raises(ReferenceIndexError):
        service.search("網頁")


def test_missing_real_collection_is_an_index_error(
    database: tuple[QdrantClient, str],
) -> None:
    client, collection = database
    embedder = FixedEmbedder()
    service = ReferenceSearch(
        QdrantReferenceStore(client, collection, embedder.signature),
        embedder,
        FixedLexical(),
    )
    with pytest.raises(ReferenceIndexError):
        service.read(str(uuid4()))
