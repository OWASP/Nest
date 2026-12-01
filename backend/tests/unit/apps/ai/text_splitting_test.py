import logging

import pytest

from apps.ai.text_splitting import (
    _join_docs,
    _merge_splits,
    _split_text_with_regex,
    _SplitterParams,
    split_recursive_character_text,
)


class TestSplitTextWithRegex:
    def test_without_separator_splits_characters(self):
        assert _split_text_with_regex("abc", "", keep_separator=True) == ["a", "b", "c"]
        assert _split_text_with_regex("", "", keep_separator=False) == []

    def test_keep_separator_false_discards_delimiter(self):
        assert _split_text_with_regex("a,b,c", ",", keep_separator=False) == ["a", "b", "c"]

    def test_keep_separator_start_and_true(self):
        assert _split_text_with_regex("a,b,c", ",", keep_separator=True) == ["a", ",b", ",c"]
        assert _split_text_with_regex("a,b,c", ",", keep_separator="start") == ["a", ",b", ",c"]

    def test_keep_separator_end(self):
        assert _split_text_with_regex("a,b,c", ",", keep_separator="end") == ["a,", "b,", "c"]


class TestJoinDocsAndMergeSplits:
    def test_join_docs_strips_and_returns_none_when_empty(self):
        assert _join_docs(["  ", "\t"], " ", strip_whitespace=True) is None
        assert _join_docs(["  hello  ", "world  "], " ", strip_whitespace=True) == "hello   world"
        assert _join_docs(["  ", ""], " ", strip_whitespace=False) == "   "

    def test_merge_splits_logs_warning_for_oversized_chunk_and_trims_overlap(self, caplog):
        params = _SplitterParams(
            chunk_size=5,
            chunk_overlap=2,
            length_function=len,
            keep_separator=False,
            is_separator_regex=False,
            strip_whitespace=True,
        )
        with caplog.at_level(logging.WARNING):
            chunks = _merge_splits(["123456", "ab", "cd", "ef"], "-", params)

        assert any("longer than the specified 5" in rec.message for rec in caplog.records)
        assert chunks == ["123456", "ab-cd", "cd-ef"]


class TestSplitRecursiveCharacterText:
    @pytest.mark.parametrize(
        ("kwargs", "expected_msg"),
        [
            ({"chunk_size": 0}, "chunk_size must be > 0"),
            ({"chunk_size": -5}, "chunk_size must be > 0"),
            ({"chunk_overlap": -1}, "chunk_overlap must be >= 0"),
            ({"chunk_size": 10, "chunk_overlap": 11}, "larger chunk overlap"),
        ],
    )
    def test_invalid_parameters_raise_value_error(self, kwargs, expected_msg):
        with pytest.raises(ValueError, match=expected_msg):
            split_recursive_character_text("hello", **kwargs)

    def test_recursive_splitting_with_default_separators(self):
        text = "Paragraph one.\n\nParagraph two has several words here."
        chunks = split_recursive_character_text(text, chunk_size=25, chunk_overlap=5)
        assert chunks == [
            "Paragraph one.",
            "Paragraph two has",
            "has several words here.",
        ]

    def test_is_separator_regex_and_literal_escaping(self):
        text = "first.second.third"
        literal_chunks = split_recursive_character_text(
            text,
            chunk_size=7,
            chunk_overlap=0,
            separators=["."],
            keep_separator=False,
            is_separator_regex=False,
        )
        assert literal_chunks == ["first", "second", "third"]

        regex_chunks = split_recursive_character_text(
            "part1---part2---part3",
            chunk_size=6,
            chunk_overlap=0,
            separators=[r"-+"],
            keep_separator=False,
            is_separator_regex=True,
        )
        assert regex_chunks == ["part1", "part2", "part3"]

    def test_strip_whitespace_false_preserves_spaces(self):
        chunks = split_recursive_character_text(
            "  alpha  |  beta  ",
            chunk_size=10,
            chunk_overlap=0,
            separators=["|"],
            keep_separator=False,
            strip_whitespace=False,
        )
        assert chunks == ["  alpha  ", "  beta  "]

    def test_custom_length_function(self):
        def word_count(s: str) -> int:
            return len(s.split())

        chunks = split_recursive_character_text(
            "one two three four five",
            chunk_size=2,
            chunk_overlap=0,
            separators=[" "],
            length_function=word_count,
            keep_separator=False,
        )
        assert chunks == ["one two", "three four", "five"]

    def test_oversized_token_kept_when_no_more_separators(self):
        chunks = split_recursive_character_text(
            "supercalifragilistic",
            chunk_size=5,
            chunk_overlap=0,
            separators=[" "],
            keep_separator=False,
        )
        assert chunks == ["supercalifragilistic"]

    def test_empty_and_whitespace_only_text_returns_empty_list(self):
        assert split_recursive_character_text("", chunk_size=10, chunk_overlap=0) == []
        assert split_recursive_character_text("   \n\n  ", chunk_size=10, chunk_overlap=0) == []
