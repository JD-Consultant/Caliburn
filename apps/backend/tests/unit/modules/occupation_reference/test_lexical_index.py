"""Character-bigram BM25 over complete public sources, as evaluated."""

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


def test_ranking_follows_term_matches_and_document_length() -> None:
    index = BM25Index(
        [
            ("a", ["網頁介面製作 網頁維護"]),
            ("b", ["資料庫維護 備份"]),
            ("c", ["網頁 測試 流程整合 流程"]),
        ]
    )
    assert index.search("網頁 維護", limit=3) == ["a", "b", "c"]


def test_unmatched_sources_are_not_candidates_and_ties_use_reference_id() -> None:
    index = BM25Index([("b", ["網頁"]), ("a", ["網頁"]), ("c", ["備份"])])
    assert index.search("網頁", limit=5) == ["a", "b"]
    assert index.search("無關", limit=5) == []
    assert len(index.search("網頁", limit=1)) == 1
