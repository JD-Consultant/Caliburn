"""以一個 Qdrant collection 保存固定來源、向量與就緒標記。"""

from collections.abc import Iterator, Sequence
from dataclasses import asdict
from itertools import batched
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel
from qdrant_client import QdrantClient, models

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceNotFoundError,
)
from caliburn.modules.occupation_reference.application.models import (
    Embedder,
    EmbeddingSignature,
)
from caliburn.modules.occupation_reference.application.search import DenseRoute
from caliburn.modules.occupation_reference.domain.source import (
    PREPROCESSING,
    ReferenceDocument,
    build_reference,
    require_one_version_per_code,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.errors import (
    qdrant_errors,
)

MANIFEST_ID = str(uuid5(NAMESPACE_URL, "caliburn:occupation-references:manifest"))
_ROUTE_KINDS: dict[DenseRoute, list[str]] = {
    "document": ["document"],
    "task": ["task", "overview"],
}


class _StoredSource(BaseModel):
    source_file: str
    source_utf8: str


class QdrantReferenceStore:
    def __init__(
        self, client: QdrantClient, collection: str, signature: EmbeddingSignature
    ) -> None:
        self._client = client
        self._collection = collection
        self._signature = signature

    def require_ready(self) -> None:
        """只使用已建完，且由相同模型與前處理產生的索引。"""
        with qdrant_errors():
            points = self._client.retrieve(self._collection, ids=[MANIFEST_ID])
        if not points:
            raise ReferenceIndexError("reference index is not ready")
        manifest = points[0].payload or {}
        if not _index_identity(self._signature).items() <= manifest.items():
            raise ReferenceIndexError("reference index model or preprocessing differs")

    def similarities(
        self, vector: list[float], *, route: DenseRoute
    ) -> dict[str, float]:
        """每份公版的相似度，取它最相近的一段。"""
        with qdrant_errors():
            sources = self._client.count(
                self._collection, count_filter=_kinds(["document"])
            ).count
            groups = self._client.query_points_groups(
                collection_name=self._collection,
                query=vector,
                using="dense",
                query_filter=_kinds(_ROUTE_KINDS[route]),
                group_by="reference_id",
                group_size=1,
                limit=sources,
                with_payload=False,
                search_params=models.SearchParams(exact=True),
            ).groups
        return {str(group.id): group.hits[0].score for group in groups}

    def read(self, reference_id: str) -> ReferenceDocument:
        with qdrant_errors():
            records = self._client.retrieve(self._collection, ids=[reference_id])
        if not records:
            raise ReferenceNotFoundError("reference not found")
        return _stored_document(records[0])

    def documents(self) -> Iterator[ReferenceDocument]:
        """逐頁讀出全部固定來源，供建立程序內詞彙索引。"""
        offset = None
        while True:
            with qdrant_errors():
                records, offset = self._client.scroll(
                    self._collection,
                    scroll_filter=_kinds(["document"]),
                    limit=256,
                    offset=offset,
                )
            yield from map(_stored_document, records)
            if offset is None:
                return


def index_references(
    client: QdrantClient,
    collection: str,
    documents: Sequence[ReferenceDocument],
    embedder: Embedder,
    *,
    batch_size: int = 32,
) -> int:
    """只建立全新 collection；全部寫入後才標記就緒，回傳向量點數。"""
    require_one_version_per_code(documents)
    with qdrant_errors():
        if client.collection_exists(collection):
            raise ReferenceIndexError("reference indexing requires a new collection")
        client.create_collection(
            collection,
            vectors_config={
                "dense": models.VectorParams(
                    size=embedder.signature.dim, distance=models.Distance.COSINE
                )
            },
        )
        for field_name in ("kind", "reference_id"):
            client.create_payload_index(
                collection, field_name, models.PayloadSchemaType.KEYWORD, wait=True
            )
    count = 0
    for batch in batched(_entries(documents), batch_size, strict=False):
        vectors = embedder.embed([text for _, text, _ in batch])
        points = [
            models.PointStruct(id=point_id, vector={"dense": vector}, payload=payload)
            for (point_id, _, payload), vector in zip(batch, vectors, strict=True)
        ]
        with qdrant_errors():
            client.upsert(collection, points=points, wait=True)
        count += len(points)
    manifest = models.PointStruct(
        id=MANIFEST_ID,
        vector={},
        payload={"kind": "manifest", **_index_identity(embedder.signature)},
    )
    with qdrant_errors():
        client.upsert(collection, points=[manifest], wait=True)
    return count


def _entries(
    documents: Sequence[ReferenceDocument],
) -> Iterator[tuple[str, str, dict[str, object]]]:
    """每份公版的全文、概述與各任務；依序為點 ID、向量正文與保存內容。"""
    for document in documents:
        source = _StoredSource(
            source_file=document.source_file, source_utf8=document.source_utf8
        )
        identity = {"reference_id": document.reference_id}
        yield (
            document.reference_id,
            document.document_text,
            {"kind": "document", **identity, **source.model_dump()},
        )
        for chunk in document.chunks:
            point_id = uuid5(NAMESPACE_URL, f"{document.reference_id}:{chunk.chunk_id}")
            yield str(point_id), chunk.text, {"kind": chunk.kind, **identity}


def _index_identity(signature: EmbeddingSignature) -> dict[str, object]:
    return {"preprocessing": PREPROCESSING, **asdict(signature)}


def _kinds(kinds: list[str]) -> models.Filter:
    return models.Filter(
        must=[models.FieldCondition(key="kind", match=models.MatchAny(any=kinds))]
    )


def _stored_document(record: models.Record) -> ReferenceDocument:
    source = _StoredSource.model_validate(record.payload)
    return build_reference(source.source_utf8, source_file=source.source_file)
