"""Text cleaning utilities for copied CLI output."""

from __future__ import annotations

import re
import textwrap

_CLI_BAR_PREFIX_RE = re.compile(r"^\s*[┃│▏▎▍▌┆┇┊┋]")


def strip_cli_bars(text: str) -> str:
    """Remove leading box-drawing vertical bars and base indentation from copied CLI text.

    Lines starting with optional whitespace followed by a vertical bar character
    (e.g. ``┃``, ``│``) have the bar stripped. Bar-only lines become empty lines.
    Common leading indentation across stripped bar-lines is removed while nested
    indentation relative to sibling lines is preserved. Lines without a leading
    bar are kept as-is.
    """
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    bar_indices: list[int] = []
    bar_contents: list[str] = []

    for idx, line in enumerate(lines):
        if _CLI_BAR_PREFIX_RE.match(line):
            stripped = _CLI_BAR_PREFIX_RE.sub("", line, count=1)
            if not stripped.strip():
                stripped = ""
            bar_indices.append(idx)
            bar_contents.append(stripped)

    if bar_indices:
        dedented = textwrap.dedent("\n".join(bar_contents)).split("\n")
        for idx, content in zip(bar_indices, dedented):
            lines[idx] = content

    return "\n".join(lines)
