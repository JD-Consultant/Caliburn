"""檢索排名的合併規則。

同一個模型算出的相似度可以直接比較，所以查詢各段相加；不同路的分數無法換算，
所以只合併名次。
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping

RRF_K = 60


def rank_by_similarity(
    windows: Iterable[tuple[float, Mapping[str, float]]], *, limit: int
) -> list[str]:
    """把查詢各段的相似度依權重相加後排序；同分依固定身分排序。"""
    scores: defaultdict[str, float] = defaultdict(float)
    for weight, similarities in windows:
        for reference_id, similarity in similarities.items():
            scores[reference_id] += weight * similarity
    return sorted(scores, key=lambda identity: (-scores[identity], identity))[:limit]


def fuse_rankings(rankings: Iterable[Iterable[str]]) -> list[str]:
    """以 reciprocal rank fusion 合併成一份排名；同分依固定身分排序。"""
    scores: defaultdict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, reference_id in enumerate(ranking, 1):
            scores[reference_id] += 1 / (RRF_K + rank)
    return sorted(scores, key=lambda identity: (-scores[identity], identity))
