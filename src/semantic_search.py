"""Directory semantic search powered by Ollama embeddings and lexical boost."""

from __future__ import annotations

import inspect
import math
import os
import re
from pathlib import Path
from typing import Any

from src.ollama_client import OllamaClient

_EXACT_TOKEN_BOOST = 0.15
_SUBSTRING_BOOST = 0.08
_EMBED_KEEP_ALIVE = "30m"

# Cache entry embeddings per (model, normalized_name) across repeat directory searches.
_EMBEDDING_CACHE: dict[tuple[str, str], list[float]] = {}


def clear_embedding_cache() -> None:
    """Clears all cached entry embeddings from memory."""
    _EMBEDDING_CACHE.clear()


def _supports_keep_alive(embed_fn: Any) -> bool:
    """Returns True if embed_fn explicitly declares a keep_alive parameter."""
    try:
        sig = inspect.signature(embed_fn)
    except (TypeError, ValueError):
        return False
    return "keep_alive" in sig.parameters


def _embed_texts(client: Any, model: str, texts: list[str]) -> list[list[float]]:
    """Calls client.embed with keep_alive='30m' when supported by the client."""
    if _supports_keep_alive(client.embed):
        return client.embed(model=model, texts=texts, keep_alive=_EMBED_KEEP_ALIVE)
    return client.embed(model=model, texts=texts)


class SemanticSearchError(Exception):
    """Raised when directory semantic search inputs or operations fail."""


def list_directory_entries(directory: str | Path) -> list[dict[str, Any]]:
    """Lists all immediate entries in a directory (including dotfiles, excluding . and ..).

    Args:
        directory: Target directory path.

    Returns:
        Sorted list of entry dicts with keys 'name', 'type' ('dir'|'file'), and 'path'.

    Raises:
        SemanticSearchError: If the path does not exist, is not a directory, or cannot be read.
    """
    dir_path = Path(directory)
    if not dir_path.exists():
        raise SemanticSearchError(f"Directory does not exist: {dir_path}")
    if not dir_path.is_dir():
        raise SemanticSearchError(f"Path is not a directory: {dir_path}")

    entries: list[dict[str, Any]] = []
    try:
        with os.scandir(dir_path) as scanner:
            for entry in scanner:
                if entry.name in (".", ".."):
                    continue
                entries.append(
                    {
                        "name": entry.name,
                        "type": "dir" if entry.is_dir() else "file",
                        "path": str(Path(entry.path)),
                    }
                )
    except OSError as err:
        raise SemanticSearchError(f"Failed to scan directory '{dir_path}': {err}") from err

    entries.sort(key=lambda item: (item["name"].lower(), item["name"]))
    return entries


def normalize_entry_name(name: str) -> str:
    """Splits camelCase, snake_case, kebab-case, and dots into lowercase space-separated words.

    Args:
        name: Raw filename or directory name.

    Returns:
        Normalized lowercase string suitable for embedding and lexical matching.
    """
    spaced = re.sub(r"[^a-zA-Z0-9]+", " ", name)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", spaced)
    return " ".join(spaced.lower().split())


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Computes cosine similarity between two numeric vectors.

    Args:
        vec_a: First vector.
        vec_b: Second vector.

    Returns:
        Cosine similarity in [-1.0, 1.0], or 0.0 on empty, zero-norm, or mismatched lengths.
    """
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0

    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))

    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    return dot_product / (norm_a * norm_b)


def _compute_lexical_boost(norm_query: str, norm_entry: str) -> float:
    """Computes additive lexical boost for exact token overlap and substring match."""
    boost = 0.0
    query_tokens = set(norm_query.split())
    entry_tokens = set(norm_entry.split())

    if query_tokens and (query_tokens & entry_tokens):
        boost += _EXACT_TOKEN_BOOST
    if norm_query and norm_query in norm_entry:
        boost += _SUBSTRING_BOOST

    return boost


def search_directory(
    directory: str | Path,
    query: str,
    top_k: int = 3,
    model: str = "all-minilm",
    client: OllamaClient | None = None,
) -> list[dict[str, Any]]:
    """Ranks immediate directory entries semantically against a query using Ollama embeddings.

    Args:
        directory: Directory path to search.
        query: Search query string.
        top_k: Maximum number of top matches to return (must be >= 1).
        model: Ollama embedding model name.
        client: Optional pre-configured OllamaClient instance.

    Returns:
        List of ranked match dicts: {'rank', 'name', 'type', 'path', 'score'}.

    Raises:
        SemanticSearchError: If query is empty, top_k < 1, directory is invalid,
            or embedding count does not match entries.
    """
    if not query or not query.strip():
        raise SemanticSearchError("Query cannot be empty")
    if top_k < 1:
        raise SemanticSearchError("top_k must be at least 1")

    entries = list_directory_entries(directory)
    if not entries:
        return []

    normalized_names = [normalize_entry_name(entry["name"]) for entry in entries]
    norm_query = normalize_entry_name(query)

    uncached_names: list[str] = []
    seen_uncached: set[str] = set()
    for norm_name in normalized_names:
        if (model, norm_name) not in _EMBEDDING_CACHE and norm_name not in seen_uncached:
            uncached_names.append(norm_name)
            seen_uncached.add(norm_name)

    texts_to_embed = [query] + uncached_names
    ollama_client = client if client is not None else OllamaClient()
    embeddings = _embed_texts(ollama_client, model=model, texts=texts_to_embed)

    if len(embeddings) != len(texts_to_embed):
        raise SemanticSearchError(
            f"Expected {len(texts_to_embed)} embeddings from Ollama, got {len(embeddings)}"
        )

    query_vec = embeddings[0]
    for norm_name, vec in zip(uncached_names, embeddings[1:]):
        _EMBEDDING_CACHE[(model, norm_name)] = vec

    scored_entries: list[tuple[float, dict[str, Any]]] = []
    for entry, norm_name in zip(entries, normalized_names):
        entry_vec = _EMBEDDING_CACHE[(model, norm_name)]
        score = cosine_similarity(query_vec, entry_vec) + _compute_lexical_boost(
            norm_query, norm_name
        )
        scored_entries.append((score, entry))

    scored_entries.sort(key=lambda item: (-item[0], item[1]["name"].lower()))

    results: list[dict[str, Any]] = []
    for idx, (score, entry) in enumerate(scored_entries[:top_k]):
        results.append(
            {
                "rank": idx + 1,
                "name": entry["name"],
                "type": entry["type"],
                "path": entry["path"],
                "score": round(score, 4),
            }
        )
    return results


def format_results_markdown(
    directory: str | Path,
    query: str,
    results: list[dict[str, Any]],
) -> str:
    """Formats semantic directory search results as a Markdown summary and table.

    Args:
        directory: Searched directory path.
        query: Search query string.
        results: Ranked result dicts from search_directory().

    Returns:
        Markdown-formatted string.
    """
    header = (
        f"### Semantic Search Results\n\n"
        f"- **Directory**: `{directory}`\n"
        f"- **Query**: `{query}`\n"
    )
    if not results:
        return f"{header}- **Matches**: 0\n\nNo matching entries found."

    lines = [
        f"{header}- **Matches**: {len(results)}\n",
        "| Rank | Name | Type | Score | Path |",
        "| ---: | :--- | :--- | ---: | :--- |",
    ]
    for item in results:
        lines.append(
            f"| {item['rank']} | `{item['name']}` | {item['type']} | "
            f"{item['score']:.4f} | `{item['path']}` |"
        )
    return "\n".join(lines)
