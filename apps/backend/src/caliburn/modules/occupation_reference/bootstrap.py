"""組裝公版模組：供 Agent 使用的搜尋，以及供 CLI 使用的維護作業。"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager

from qdrant_client import QdrantClient

from caliburn.modules.occupation_reference.application.indexing import ReferenceIndexing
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
    QdrantReferenceIndex,
    QdrantReferenceStore,
)
from caliburn.modules.occupation_reference.infrastructure.source_files import (
    json_problems,
    read_references,
)

__all__ = [
    "convert_pdfs",
    "json_problems",
    "open_indexing",
    "open_reference",
    "read_references",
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


@contextmanager
def open_indexing(
    configuration: ReferenceConfiguration, *, batch_size: int
) -> Iterator[ReferenceIndexing]:
    with _open_index(configuration) as (client, models):
        index = QdrantReferenceIndex(client, configuration.collection, models.signature)
        yield ReferenceIndexing(index, models, batch_size=batch_size)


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
