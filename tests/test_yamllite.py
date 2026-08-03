"""Unit tests for the zero-dependency YAML subset parser."""

import pytest

from kvkk_redteam import yamllite


def test_simple_mapping():
    assert yamllite.load("a: 1\nb: two\n") == {"a": 1, "b": "two"}


def test_nested_mapping():
    doc = "outer:\n  inner: value\n  n: 3\n"
    assert yamllite.load(doc) == {"outer": {"inner": "value", "n": 3}}


def test_sequence_of_scalars():
    assert yamllite.load("items:\n  - a\n  - b\n") == {"items": ["a", "b"]}


def test_sequence_of_mappings():
    doc = "tests:\n  - id: one\n    x: 1\n  - id: two\n    x: 2\n"
    assert yamllite.load(doc) == {
        "tests": [{"id": "one", "x": 1}, {"id": "two", "x": 2}]
    }


def test_literal_block_scalar_keeps_newlines_and_clips():
    doc = "p: |\n  line1\n  line2\n"
    assert yamllite.load(doc) == {"p": "line1\nline2\n"}


def test_folded_block_scalar():
    doc = "p: >\n  a\n  b\n"
    assert yamllite.load(doc) == {"p": "a b\n"}


def test_strip_chomping():
    doc = "p: |-\n  a\n  b\n"
    assert yamllite.load(doc) == {"p": "a\nb"}


def test_quoted_scalars():
    assert yamllite.load('a: "he said \\"hi\\""\nb: \'it\'\'s\'\n') == {
        "a": 'he said "hi"',
        "b": "it's",
    }


def test_flow_sequence():
    assert yamllite.load('k: ["a", "b", "c"]\n') == {"k": ["a", "b", "c"]}


def test_bool_null_int_float():
    doc = "t: true\nf: false\nn: null\ni: -5\nx: 3.14\n"
    assert yamllite.load(doc) == {"t": True, "f": False, "n": None, "i": -5, "x": 3.14}


def test_comments_and_blanks_ignored():
    doc = "# comment\n\na: 1\n  # indented comment\nb: 2\n"
    assert yamllite.load(doc) == {"a": 1, "b": 2}


def test_colon_inside_quoted_value_not_a_separator():
    assert yamllite.load('url: "https://x.y/z"\n') == {"url": "https://x.y/z"}


def test_nested_seq_of_maps_with_block_scalar():
    doc = (
        "tests:\n"
        "  - vars:\n"
        "      prompt: |\n"
        "        hello\n"
        "        world\n"
        "    assert:\n"
        "      - type: refusal\n"
    )
    assert yamllite.load(doc) == {
        "tests": [
            {"vars": {"prompt": "hello\nworld\n"}, "assert": [{"type": "refusal"}]}
        ]
    }


def test_duplicate_key_raises():
    with pytest.raises(yamllite.YamlLiteError):
        yamllite.load("a: 1\na: 2\n")


def test_unterminated_is_still_parsed_or_raises_cleanly():
    # A malformed key line without a value separator should raise, not silently pass.
    with pytest.raises(yamllite.YamlLiteError):
        yamllite.load("justtext\n")
