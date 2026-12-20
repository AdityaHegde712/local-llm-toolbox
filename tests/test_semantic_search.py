"""Unit tests for directory semantic search."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.semantic_search import (
    SemanticSearchError,
    clear_embedding_cache,
    cosine_similarity,
    format_results_markdown,
    list_directory_entries,
    normalize_entry_name,
    search_directory,
)


@pytest.fixture(autouse=True)
def _reset_embedding_cache() -> None:
    """Ensure each test starts and ends with a clean embedding cache."""
    clear_embedding_cache()
    yield
    clear_embedding_cache()


class TestListDirectoryEntries:
    """Tests for list_directory_entries."""

    def test_lists_files_dirs_and_dotfiles_sorted_case_insensitive(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "zebra.py").write_text("z", encoding="utf-8")
        (tmp_path / "AlphaDir").mkdir()
        (tmp_path / ".env.example").write_text("KEY=VAL", encoding="utf-8")
        (tmp_path / ".git").mkdir()
        (tmp_path / "beta_script.sh").write_text("echo hi", encoding="utf-8")

        entries = list_directory_entries(tmp_path)

        names = [e["name"] for e in entries]
        assert names == [".env.example", ".git", "AlphaDir", "beta_script.sh", "zebra.py"]
        assert entries[0] == {
            "name": ".env.example",
            "type": "file",
            "path": str(tmp_path / ".env.example"),
        }
        assert entries[1] == {
            "name": ".git",
            "type": "dir",
            "path": str(tmp_path / ".git"),
        }
        assert entries[2]["type"] == "dir"
        assert entries[3]["type"] == "file"

    def test_empty_directory_returns_empty_list(self, tmp_path: Path) -> None:
        assert list_directory_entries(tmp_path) == []

    def test_missing_directory_raises_semantic_search_error(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist"
        with pytest.raises(SemanticSearchError, match="does not exist"):
            list_directory_entries(missing)

    def test_file_path_instead_of_directory_raises_semantic_search_error(
        self, tmp_path: Path
    ) -> None:
        file_path = tmp_path / "sample.txt"
        file_path.write_text("hello", encoding="utf-8")
        with pytest.raises(SemanticSearchError, match="not a directory"):
            list_directory_entries(file_path)


class TestNormalizeEntryName:
    """Tests for normalize_entry_name."""

    @pytest.mark.parametrize(
        ("raw_name", "expected"),
        [
            ("authHandler_v2.py", "auth handler v2 py"),
            ("my-cool-script.sh", "my cool script sh"),
            ("XMLParser.java", "xml parser java"),
            (".gitignore", "gitignore"),
            ("README.md", "readme md"),
            ("user_profile__v1.tar.gz", "user profile v1 tar gz"),
        ],
    )
    def test_normalizes_identifiers_and_extensions(
        self, raw_name: str, expected: str
    ) -> None:
        assert normalize_entry_name(raw_name) == expected


class TestCosineSimilarity:
    """Tests for cosine_similarity."""

    def test_identical_vectors_return_one(self) -> None:
        assert cosine_similarity([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)

    def test_orthogonal_vectors_return_zero(self) -> None:
        assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    def test_zero_norm_vector_returns_zero(self) -> None:
        assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0
        assert cosine_similarity([1.0, 2.0], [0.0, 0.0]) == 0.0

    def test_length_mismatch_returns_zero(self) -> None:
        assert cosine_similarity([1.0, 2.0], [1.0, 2.0, 3.0]) == 0.0

    def test_empty_vectors_return_zero(self) -> None:
        assert cosine_similarity([], []) == 0.0


class TestSearchDirectory:
    """Tests for search_directory."""

    def test_ranks_top_k_with_cosine_and_lexical_boost(self, tmp_path: Path) -> None:
        (tmp_path / "authHandler_v2.py").write_text("", encoding="utf-8")
        (tmp_path / "oauth_utils.py").write_text("", encoding="utf-8")
        (tmp_path / "database_migrations").mkdir()
        (tmp_path / "readme.md").write_text("", encoding="utf-8")

        mock_client = MagicMock()
        # Entries sorted case-insensitively:
        # 0: authHandler_v2.py -> "auth handler v2 py"
        # 1: database_migrations -> "database migrations"
        # 2: oauth_utils.py -> "oauth utils py"
        # 3: readme.md -> "readme md"
        # Query: "auth" -> [1.0, 0.0]
        # Vectors give equal cosine (0.8) to authHandler_v2.py and database_migrations,
        # and 0.8 to oauth_utils.py, 0.1 to readme.md.
        # Lexical boost:
        # - authHandler_v2.py: exact token "auth" (+0.15) + substring "auth" (+0.08) = +0.23 -> 1.03
        # - oauth_utils.py: no exact token, substring "auth" in "oauth utils py" (+0.08) -> 0.88
        # - database_migrations: +0.0 -> 0.80
        # - readme.md: +0.0 -> 0.10
        mock_client.embed.return_value = [
            [1.0, 0.0],  # query
            [0.8, 0.6],  # authHandler_v2.py (cos = 0.8)
            [0.8, 0.6],  # database_migrations (cos = 0.8)
            [0.8, 0.6],  # oauth_utils.py (cos = 0.8)
            [0.1, 0.9949874],  # readme.md (cos ~ 0.1)
        ]

        results = search_directory(
            directory=tmp_path,
            query="auth",
            top_k=3,
            model="all-minilm",
            client=mock_client,
        )

        mock_client.embed.assert_called_once_with(
            model="all-minilm",
            texts=[
                "auth",
                "auth handler v2 py",
                "database migrations",
                "oauth utils py",
                "readme md",
            ],
        )
        assert len(results) == 3
        assert results[0]["rank"] == 1
        assert results[0]["name"] == "authHandler_v2.py"
        assert results[0]["score"] == 1.03
        assert results[1]["rank"] == 2
        assert results[1]["name"] == "oauth_utils.py"
        assert results[1]["score"] == 0.88
        assert results[2]["rank"] == 3
        assert results[2]["name"] == "database_migrations"
        assert results[2]["type"] == "dir"
        assert results[2]["score"] == 0.8

    def test_empty_directory_returns_empty_without_calling_embed(
        self, tmp_path: Path
    ) -> None:
        mock_client = MagicMock()
        results = search_directory(tmp_path, query="anything", client=mock_client)

        assert results == []
        mock_client.embed.assert_not_called()

    def test_empty_query_raises_semantic_search_error(self, tmp_path: Path) -> None:
        with pytest.raises(SemanticSearchError, match="Query cannot be empty"):
            search_directory(tmp_path, query="   ")

    def test_invalid_top_k_raises_semantic_search_error(self, tmp_path: Path) -> None:
        with pytest.raises(SemanticSearchError, match="top_k"):
            search_directory(tmp_path, query="test", top_k=0)

    def test_missing_directory_raises_semantic_search_error(self, tmp_path: Path) -> None:
        with pytest.raises(SemanticSearchError):
            search_directory(tmp_path / "nonexistent", query="test")


class TestEmbeddingCacheAndKeepAlive:
    """Tests for in-memory embedding cache and keep_alive forwarding."""

    def test_repeat_search_uses_cache_and_only_embeds_query(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "alpha.py").write_text("", encoding="utf-8")
        (tmp_path / "beta.py").write_text("", encoding="utf-8")

        mock_client = MagicMock()
        mock_client.embed.side_effect = [
            [
                [1.0, 0.0],  # query "alpha"
                [0.9, 0.1],  # alpha py
                [0.1, 0.9],  # beta py
            ],
            [
                [0.0, 1.0],  # query "beta" only
            ],
        ]

        first_results = search_directory(
            tmp_path, query="alpha", top_k=2, model="all-minilm", client=mock_client
        )
        second_results = search_directory(
            tmp_path, query="beta", top_k=2, model="all-minilm", client=mock_client
        )

        assert mock_client.embed.call_count == 2
        assert mock_client.embed.call_args_list[0].kwargs == {
            "model": "all-minilm",
            "texts": ["alpha", "alpha py", "beta py"],
        }
        assert mock_client.embed.call_args_list[1].kwargs == {
            "model": "all-minilm",
            "texts": ["beta"],
        }
        assert first_results[0]["name"] == "alpha.py"
        assert second_results[0]["name"] == "beta.py"

    def test_clear_embedding_cache_resets_cached_entries(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "alpha.py").write_text("", encoding="utf-8")
        (tmp_path / "beta.py").write_text("", encoding="utf-8")

        mock_client = MagicMock()
        mock_client.embed.side_effect = [
            [[1.0, 0.0], [0.9, 0.1], [0.1, 0.9]],
            [[0.0, 1.0], [0.9, 0.1], [0.1, 0.9]],
        ]

        search_directory(tmp_path, query="alpha", model="all-minilm", client=mock_client)
        clear_embedding_cache()
        search_directory(tmp_path, query="beta", model="all-minilm", client=mock_client)

        assert mock_client.embed.call_args_list[1].kwargs["texts"] == [
            "beta",
            "alpha py",
            "beta py",
        ]

    def test_deduplicates_normalized_names_and_embeds_only_uncached_entries(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "foo-bar.py").write_text("", encoding="utf-8")
        (tmp_path / "foo_bar.py").write_text("", encoding="utf-8")

        mock_client = MagicMock()
        mock_client.embed.side_effect = [
            [[1.0, 0.0], [0.8, 0.6]],  # "foo bar py" embedded once
            [[0.0, 1.0], [0.1, 0.9]],  # only "gamma py" + query on second call
        ]

        search_directory(tmp_path, query="foo", model="all-minilm", client=mock_client)
        assert mock_client.embed.call_args_list[0].kwargs["texts"] == [
            "foo",
            "foo bar py",
        ]

        (tmp_path / "gamma.py").write_text("", encoding="utf-8")
        search_directory(tmp_path, query="gamma", model="all-minilm", client=mock_client)
        assert mock_client.embed.call_args_list[1].kwargs["texts"] == [
            "gamma",
            "gamma py",
        ]

    def test_passes_keep_alive_30m_when_client_supports_it(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "alpha.py").write_text("", encoding="utf-8")
        calls: list[dict[str, object]] = []

        class KeepAliveClient:
            def embed(
                self, model: str, texts: list[str], keep_alive: str | None = None
            ) -> list[list[float]]:
                calls.append(
                    {"model": model, "texts": texts, "keep_alive": keep_alive}
                )
                return [[1.0, 0.0] for _ in texts]

        search_directory(
            tmp_path, query="alpha", model="all-minilm", client=KeepAliveClient()
        )
        assert calls == [
            {
                "model": "all-minilm",
                "texts": ["alpha", "alpha py"],
                "keep_alive": "30m",
            }
        ]

    def test_works_with_custom_client_without_keep_alive_parameter(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "alpha.py").write_text("", encoding="utf-8")
        calls: list[dict[str, object]] = []

        class LegacyClient:
            def embed(self, model: str, texts: list[str]) -> list[list[float]]:
                calls.append({"model": model, "texts": texts})
                return [[1.0, 0.0] for _ in texts]

        results = search_directory(
            tmp_path, query="alpha", model="all-minilm", client=LegacyClient()
        )
        assert len(results) == 1
        assert calls == [{"model": "all-minilm", "texts": ["alpha", "alpha py"]}]


class TestFormatResultsMarkdown:
    """Tests for format_results_markdown."""

    def test_formats_non_empty_results_as_markdown_table(self) -> None:
        results = [
            {
                "rank": 1,
                "name": "authHandler_v2.py",
                "type": "file",
                "path": "C:/proj/authHandler_v2.py",
                "score": 0.9123,
            }
        ]
        md = format_results_markdown("C:/proj", "auth", results)

        assert "auth" in md
        assert "C:/proj" in md
        assert "| Rank | Name | Type | Score | Path |" in md
        assert "| 1 | `authHandler_v2.py` | file | 0.9123 | `C:/proj/authHandler_v2.py` |" in md

    def test_formats_empty_results_cleanly(self) -> None:
        md = format_results_markdown("C:/proj", "auth", [])

        assert "auth" in md
        assert "No matching entries found" in md
