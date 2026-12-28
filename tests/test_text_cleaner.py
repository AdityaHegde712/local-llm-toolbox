"""Unit tests for src.text_cleaner.strip_cli_bars."""

from __future__ import annotations

from src.text_cleaner import strip_cli_bars


def test_strip_cli_bars_agy_sample_with_nested_bullets_and_first_line_without_bar() -> None:
    """Strips ┃ bars and base indentation while preserving nested bullets and non-bar first line."""
    raw = (
        "Summary of changes:\n"
        "┃   - Updated CLI parser\n"
        "┃     - Added --text flag\n"
        "┃\n"
        "┃   - Git state:\n"
        "┃     - Active branch: main\n"
    )
    expected = (
        "Summary of changes:\n"
        "- Updated CLI parser\n"
        "  - Added --text flag\n"
        "\n"
        "- Git state:\n"
        "  - Active branch: main\n"
    )
    assert strip_cli_bars(raw) == expected


def test_strip_cli_bars_bar_only_and_whitespace_bar_lines_become_empty() -> None:
    """Lines containing only optional whitespace and a vertical bar become empty lines."""
    raw = "┃   First\n  ┃   \n┃\n┃   Second"
    expected = "First\n\n\nSecond"
    assert strip_cli_bars(raw) == expected


def test_strip_cli_bars_light_vertical_box_drawing_variant() -> None:
    """Strips light box-drawing vertical bar │ and other supported bar characters."""
    raw = (
        "  │   Line one\n"
        "  │     Indented line\n"
        "  │\n"
        "  ▏   Thin bar\n"
        "  ▎   Quarter block\n"
        "  ▍   Three-eighths block\n"
        "  ▌   Left half block\n"
        "  ┆   Triple dash light\n"
        "  ┇   Triple dash heavy\n"
        "  ┊   Quadruple dash light\n"
        "  ┋   Quadruple dash heavy"
    )
    expected = (
        "Line one\n"
        "  Indented line\n"
        "\n"
        "Thin bar\n"
        "Quarter block\n"
        "Three-eighths block\n"
        "Left half block\n"
        "Triple dash light\n"
        "Triple dash heavy\n"
        "Quadruple dash light\n"
        "Quadruple dash heavy"
    )
    assert strip_cli_bars(raw) == expected


def test_strip_cli_bars_empty_string() -> None:
    """Empty input returns empty string."""
    assert strip_cli_bars("") == ""


def test_strip_cli_bars_text_without_bars_preserved_as_is() -> None:
    """Text with no leading vertical bars is returned unchanged."""
    raw = "Plain line one\n  Indented plain line\n\nLast line"
    assert strip_cli_bars(raw) == raw


def test_strip_cli_bars_preserves_mid_sentence_newlines_and_normalizes_crlf() -> None:
    """Preserves intentional line breaks without joining lines and normalizes CRLF to LF."""
    raw = "┃  This is a sentence\r\n┃  split across lines.\r\n┃  End."
    expected = "This is a sentence\nsplit across lines.\nEnd."
    assert strip_cli_bars(raw) == expected
