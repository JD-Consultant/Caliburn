"""向量模型的窄介面，以及判斷索引能否沿用的模型身分。"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EmbeddingSignature:
    """權重與推論方法都固定在 revision；任一欄不同就不能沿用索引。"""

    provider: str
    model: str
    dim: int
    revision: str


@dataclass(frozen=True)
class QueryWindow:
    """查詢的一段；weight 是這段 token 數占各段合計的比例。"""

    vector: list[float]
    weight: float


class Embedder(Protocol):
    @property
    def signature(self) -> EmbeddingSignature: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, query: str) -> list[QueryWindow]:
        """不限長度；超過模型輸入上限時分成重疊的多段，不截斷。"""
        ...
