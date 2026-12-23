"""以一個 Qdrant collection 保存固定來源、向量與就緒標記。"""

from collections.abc import Iterator, Sequence
from dataclasses import asdict
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel
from qdrant_client import QdrantClient, models

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceIndexError,
    ReferenceNotFoundError,
)
from caliburn.modules.occupation_reference.domain.source import (
    PREPROCESSING,
    ReferenceDocument,
    SearchEntry,
    TextKind,
    build_reference,
)
from caliburn.modules.occupation_reference.infrastructure.embedding_signature import (
    EmbeddingSignature,
)
from caliburn.modules.occupation_reference.infrastructure.qdrant.errors import (
    qdrant_errors,
)

MANIFEST_ID = str(uuid5(NAMESPACE_URL, "caliburn:occupation-references:manifest"))


class _StoredSource(BaseModel):
    source_file: str
    source_utf8: str


class QdrantReferenceStore:
    """讀取已發布的索引。"""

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
        self, vector: list[float], *, kinds: tuple[TextKind, ...]
    ) -> dict[str, float]:
        with qdrant_errors():
            sources = self._client.count(
                self._collection, count_filter=_kinds("document")
            ).count
            groups = self._client.query_points_groups(
                collection_name=self._collection,
                query=vector,
                using="dense",
                query_filter=_kinds(*kinds),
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
                    scroll_filter=_kinds("document"),
                    limit=256,
                    offset=offset,
                )
            yield from map(_stored_document, records)
            if offset is None:
                return


class QdrantReferenceIndex:
    """寫入一個全新的 collection。"""

    def __init__(
        self, client: QdrantClient, collection: str, signature: EmbeddingSignature
    ) -> None:
        self._client = client
        self._collection = collection
        self._signature = signature

    def create(self) -> None:
        with qdrant_errors():
            if self._client.collection_exists(self._collection):
                raise ReferenceIndexError(
                    "reference indexing requires a new collection"
                )
            self._client.create_collection(
                self._collection,
                vectors_config={
                    "dense": models.VectorParams(
                        size=self._signature.dim, distance=models.Distance.COSINE
                    )
                },
            )
            for field_name in ("kind", "reference_id"):
                self._client.create_payload_index(
                    self._collection,
                    field_name,
                    models.PayloadSchemaType.KEYWORD,
                    wait=True,
                )

    def add(
        self, entries: Sequence[SearchEntry], vectors: Sequence[list[float]]
    ) -> None:
        self._upsert(
            [
                models.PointStruct(
                    id=entry.entry_id, vector={"dense": vector}, payload=_payload(entry)
                )
                for entry, vector in zip(entries, vectors, strict=True)
            ]
        )

    def publish(self) -> None:
        payload = {"kind": "manifest", **_index_identity(self._signature)}
        self._upsert([models.PointStruct(id=MANIFEST_ID, vector={}, payload=payload)])

    def _upsert(self, points: list[models.PointStruct]) -> None:
        with qdrant_errors():
            self._client.upsert(self._collection, points=points, wait=True)


def _payload(entry: SearchEntry) -> dict[str, str]:
    """只有全文項目保存來源，其餘以 reference_id 找回。"""
    payload = {"kind": entry.kind, "reference_id": entry.document.reference_id}
    if entry.kind != "document":
        return payload
    source = _StoredSource(
        source_file=entry.document.source_file, source_utf8=entry.document.source_utf8
    )
    return payload | source.model_dump()


def _index_identity(signature: EmbeddingSignature) -> dict[str, object]:
    return {"preprocessing": PREPROCESSING, **asdict(signature)}


def _kinds(*kinds: TextKind) -> models.Filter:
    matching = models.MatchAny(any=list(kinds))
    return models.Filter(must=[models.FieldCondition(key="kind", match=matching)])


def _stored_document(record: models.Record) -> ReferenceDocument:
    source = _StoredSource.model_validate(record.payload)
    return build_reference(source.source_utf8, source_file=source.source_file)
