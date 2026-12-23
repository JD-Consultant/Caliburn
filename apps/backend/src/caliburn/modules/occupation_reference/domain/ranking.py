"""檢索策略與排名規則，由 2026-12 的檢索評估選定。

字元雙詞 BM25、全文向量、概述／任務向量三路各取前幾名，以名次合併，不重排。
同一個模型算出的相似度可以直接比較，所以查詢各段相加；不同路的分數無法換算，
所以只合併名次。
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from caliburn.modules.occupation_reference.domain.source import TextKind

RRF_K = 60
MAX_RESULTS = 5

DENSE_ROUTES: tuple[tuple[TextKind, ...], ...] = (("document",), ("overview", "task"))
"""向量兩路各自比對的文字種類。"""


@dataclass(frozen=True)
class WindowSimilarities:
    """查詢的一段和每份公版的相似度；段越長，占的比重越大。"""

    token_count: int
    by_reference: Mapping[str, float]


def rank_references(
    lexical: Iterable[str],
    dense: Iterable[Iterable[WindowSimilarities]],
    *,
    candidate_limit: int,
) -> list[str]:
    """合併字詞一路與向量各路，最相近的在前。"""
    rankings = [
        lexical,
        *(rank_by_similarity(windows)[:candidate_limit] for windows in dense),
    ]
    return fuse_rankings(rankings)[:MAX_RESULTS]


def rank_by_similarity(windows: Iterable[WindowSimilarities]) -> list[str]:
    """把查詢各段的相似度依段長加權相加後排序；同分依固定身分排序。"""
    scores: defaultdict[str, float] = defaultdict(float)
    for window in windows:
        for reference_id, similarity in window.by_reference.items():
            scores[reference_id] += window.token_count * similarity
    return _best_first(scores)


def fuse_rankings(rankings: Iterable[Iterable[str]]) -> list[str]:
    """以 reciprocal rank fusion 合併成一份排名；同分依固定身分排序。"""
    scores: defaultdict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, reference_id in enumerate(ranking, 1):
            scores[reference_id] += 1 / (RRF_K + rank)
    return _best_first(scores)


def _best_first(scores: Mapping[str, float]) -> list[str]:
    return sorted(scores, key=lambda identity: (-scores[identity], identity))
