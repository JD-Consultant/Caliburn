"""Local BGE embedding model with explicit ownership and no network access."""

from __future__ import annotations

import threading
from pathlib import Path

from caliburn.modules.occupation_reference.application.errors import (
    ReferenceProviderError,
    ReferenceUnavailableError,
)
from caliburn.modules.occupation_reference.application.models import (
    Embedding,
    EmbeddingSignature,
)
from caliburn.modules.occupation_reference.infrastructure.models.runtime import (
    ModelRuntime,
    load_runtime,
)

EMBEDDING_MODEL = "BAAI/bge-m3"
EMBEDDING_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"


def embedding_signature(
    *, device: str = "cpu", use_fp16: bool = True
) -> EmbeddingSignature:
    """Describe fixed weights and dense inference without importing model SDKs."""
    return EmbeddingSignature(
        provider="huggingface-local",
        model=EMBEDDING_MODEL,
        dim=1024,
        revision=(
            f"hf:{EMBEDDING_REVISION};transformers-cls-l2-8192-sdpa-v1;"
            f"{_precision(device=device, use_fp16=use_fp16)}"
        ),
    )


def _precision(*, device: str, use_fp16: bool) -> str:
    return "fp16" if use_fp16 and device.split(":", 1)[0] != "cpu" else "fp32"


class LocalModels:
    """Own the local embedding model; construction and metadata load no weights.

    Invoke synchronous inference through RetrievalWorker in an async app. The
    same lock protects inference and close. A closed owner cannot be reused.
    """

    def __init__(
        self,
        *,
        embedding_path: Path | None = None,
        cache_dir: Path | None = None,
        device: str = "cpu",
        use_fp16: bool = True,
        batch_size: int = 8,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        self._lock = threading.RLock()
        self._closed = False
        self._signature = embedding_signature(device=device, use_fp16=use_fp16)
        self._embedding_path = embedding_path
        self._cache_dir = cache_dir
        self._device = device
        self._use_fp16 = use_fp16
        self._batch_size = batch_size
        self._embedding: ModelRuntime | None = None

    @property
    def signature(self) -> EmbeddingSignature:
        return self._signature

    def embed_texts(self, texts: list[str]) -> list[Embedding]:
        with self._lock:
            if self._closed:
                raise ReferenceUnavailableError("local models are closed")
            if not texts:
                return []
            runtime = self._load_embedding()
            embeddings: list[Embedding] = []
            try:
                for start in range(0, len(texts), self._batch_size):
                    embeddings.extend(
                        Embedding(dense)
                        for dense in runtime.embed(
                            texts[start : start + self._batch_size]
                        )
                    )
            except (RuntimeError, ValueError) as exc:
                raise ReferenceProviderError(
                    "local embedding inference failed"
                ) from exc
            return embeddings

    def embed_query(self, text: str) -> Embedding:
        return self.embed_texts([text])[0]

    def close(self) -> None:
        with self._lock:
            self._closed = True
            embedding = self._embedding
            self._embedding = None
            if embedding is not None:
                embedding.close()

    def _load_embedding(self) -> ModelRuntime:
        if self._embedding is None:
            self._embedding = load_runtime(
                model=EMBEDDING_MODEL,
                revision=EMBEDDING_REVISION,
                path=self._embedding_path,
                cache_dir=self._cache_dir,
                device=self._device,
                use_fp16=self._use_fp16,
            )
        return self._embedding
