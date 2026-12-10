"""Character-bigram BM25 over complete public sources, as evaluated."""

import pytest

from caliburn.modules.occupation_reference.infrastructure.lexical import (
    BM25Index,
    character_bigrams,
    source_strings,
)


def test_bigrams_split_on_whitespace_and_drop_punctuation() -> None:
    assert character_bigrams("網頁介面, 製作!") == ["網頁", "頁介", "介面", "製作"]
    assert character_bigrams("單 ") == []


def test_source_strings_walk_every_json_string_in_document_order() -> None:
    text = '{"a": "甲", "b": [{"c": "乙"}, null, 3], "d": "丙"}'
    assert list(source_strings(text)) == ["甲", "乙", "丙"]


def test_scores_match_the_evaluated_lucene_bm25_parameters() -> None:
    index = BM25Index(
        [
            ("a", ["網頁介面製作 網頁維護"]),
            ("b", ["資料庫維護 備份"]),
            ("c", ["網頁 測試 流程整合 流程"]),
        ]
    )
    hits = index.search("網頁 維護", limit=3)
    assert [reference_id for reference_id, _ in hits] == ["a", "b", "c"]
    assert [score for _, score in hits] == pytest.approx(
        [1.044066, 0.489531, 0.474738], abs=1e-6
    )


def test_unmatched_sources_are_not_candidates_and_ties_use_reference_id() -> None:
    index = BM25Index([("b", ["網頁"]), ("a", ["網頁"]), ("c", ["備份"])])
    assert [reference_id for reference_id, _ in index.search("網頁", limit=5)] == [
        "a",
        "b",
    ]
    assert index.search("無關", limit=5) == []
    assert len(index.search("網頁", limit=1)) == 1


def test_empty_corpus_has_no_candidates() -> None:
    assert BM25Index([]).search("網頁", limit=5) == []
