"""組裝公版模組：供 Agent 使用的查詢，以及供 CLI 使用的維護作業。"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.search import ReferenceSearch
from caliburn.modules.occupation_reference.configuration import ReferenceConfiguration
from caliburn.modules.occupation_reference.infrastructure.lexical import (
    StoredLexicalIndex,
)
from caliburn.modules.occupation_reference.infrastructure.models.local import (
    LocalModels,
)
from caliburn.modules.occupation_reference.infrastructure.pdf.batch import convert_pdfs
from caliburn.modules.occupation_reference.infrastructure.qdrant.store import (
    QdrantReferenceStore,
    index_references,
)
from caliburn.modules.occupation_reference.infrastructure.source_files import (
    json_problems,
    read_references,
)

__all__ = [
    "build_reference_index",
    "convert_pdfs",
    "json_problems",
    "open_reference",
    "require_ready_index",
]


@contextmanager
def open_reference(configuration: ReferenceConfiguration) -> Iterator[ReferenceSearch]:
    """開啟搜尋資源；模型權重與詞彙索引到第一次搜尋才載入。"""
    with _open_index(configuration) as (client, models):
        store = QdrantReferenceStore(client, configuration.collection, models.signature)
        yield ReferenceSearch(
            store,
            models,
            StoredLexicalIndex(store),
            candidate_limit=configuration.candidate_limit,
        )


def require_ready_index(configuration: ReferenceConfiguration) -> None:
    """核對設定的索引可以使用，不載入模型。"""
    with _open_index(configuration) as (client, models):
        QdrantReferenceStore(
            client, configuration.collection, models.signature
        ).require_ready()


def build_reference_index(
    source: Path, configuration: ReferenceConfiguration, *, batch_size: int
) -> int:
    """以選定的 JSON 建立全新索引，回傳向量點數。"""
    documents = read_references(source)
    with _open_index(configuration) as (client, models):
        return index_references(
            client,
            configuration.collection,
            documents,
            models,
            batch_size=batch_size,
        )


@contextmanager
def _open_index(
    configuration: ReferenceConfiguration,
) -> Iterator[tuple[QdrantClient, LocalModels]]:
    with ExitStack() as stack:
        client = QdrantClient(
            url=configuration.qdrant_url,
            timeout=configuration.qdrant_timeout_seconds,
            check_compatibility=False,
        )
        stack.callback(client.close)
        models = LocalModels(
            embedding_path=configuration.embedding_path,
            cache_dir=configuration.cache_dir,
            device=configuration.device,
            use_fp16=configuration.use_fp16,
            batch_size=configuration.batch_size,
        )
        stack.callback(models.close)
        yield client, models
