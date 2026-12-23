"""判斷索引能否沿用的模型身分。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EmbeddingSignature:
    """權重與推論方法都固定在 revision；任一欄不同就不能沿用索引。"""

    provider: str
    model: str
    dim: int
    revision: str
