"""Text cleaning utilities for copied CLI output."""

from __future__ import annotations

import re
import textwrap

_CLI_BAR_PREFIX_RE = re.compile(r"^\s*[┃│▏▎▍▌┆┇┊┋]")


def strip_cli_bars(text: str) -> str:
    """Remove leading box-drawing vertical bars and leading spaces outside code blocks.

    Lines starting with optional whitespace followed by a vertical bar character
    (e.g. ``┃``, ``│``) have the bar stripped. Bar-only lines become empty lines.
    Outside fenced code blocks (delimited by lines starting with ```` ``` ````),
    all leading horizontal whitespace is removed so markdown text starts flush left.
    Inside fenced code blocks, the block's common leading indentation is dedented
    while preserving internal relative indentation. Fence lines themselves are
    aligned flush left. Line endings are normalized to LF.
    """
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    cleaned_lines: list[str] = []
    for line in lines:
        if _CLI_BAR_PREFIX_RE.match(line):
            stripped = _CLI_BAR_PREFIX_RE.sub("", line, count=1)
            cleaned_lines.append("" if not stripped.strip() else stripped)
        else:
            cleaned_lines.append(line)

    result: list[str] = []
    code_block_lines: list[str] = []
    in_code_block = False

    def _flush_code_block() -> None:
        if not code_block_lines:
            return
        dedented = textwrap.dedent("\n".join(code_block_lines)).split("\n")
        result.extend(dedented)
        code_block_lines.clear()

    for line in cleaned_lines:
        ltrimmed = line.lstrip(" \t")
        if ltrimmed.startswith("```"):
            if in_code_block:
                _flush_code_block()
                in_code_block = False
            else:
                in_code_block = True
            result.append(ltrimmed)
        elif in_code_block:
            code_block_lines.append("" if not line.strip() else line)
        else:
            result.append(ltrimmed)

    _flush_code_block()
    return "\n".join(result)
