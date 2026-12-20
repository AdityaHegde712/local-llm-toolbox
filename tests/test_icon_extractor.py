"""Unit tests for EXE icon extraction in src.icon_extractor."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.icon_extractor import (
    IconExtractorError,
    extract_exe_icons,
    format_icon_results_markdown,
)


def _build_grp_icon_dir(entries: list[tuple[int, int, int, int, int, int, int, int]]) -> bytes:
    """Build a raw RT_GROUP_ICON resource payload.

    Each entry tuple is:
    (width_byte, height_byte, color_count, reserved, planes, bit_count, bytes_in_res, n_id)
    """
    header = struct.pack("<HHH", 0, 1, len(entries))
    body = b"".join(struct.pack("<BBBBHHIH", *entry) for entry in entries)
    return header + body


def _make_mock_pe(
    groups: list[tuple[int | str, bytes]],
    icons: dict[int, bytes],
) -> MagicMock:
    """Create a deterministic mock pefile.PE object with RT_GROUP_ICON and RT_ICON entries."""
    rva_map: dict[int, bytes] = {}
    next_rva = 0x1000

    def _make_lang_entry(payload: bytes) -> MagicMock:
        nonlocal next_rva
        rva = next_rva
        next_rva += 0x1000
        rva_map[rva] = payload

        lang_entry = MagicMock()
        lang_entry.data.struct.OffsetToData = rva
        lang_entry.data.struct.Size = len(payload)
        return lang_entry

    grp_entries: list[MagicMock] = []
    for grp_id, payload in groups:
        grp_entry = MagicMock()
        if isinstance(grp_id, int):
            grp_entry.id = grp_id
            grp_entry.name = None
        else:
            grp_entry.id = None
            grp_entry.name = grp_id
        grp_entry.directory.entries = [_make_lang_entry(payload)]
        grp_entries.append(grp_entry)

    icon_entries: list[MagicMock] = []
    for icon_id, payload in icons.items():
        icon_entry = MagicMock()
        icon_entry.id = icon_id
        icon_entry.name = None
        icon_entry.directory.entries = [_make_lang_entry(payload)]
        icon_entries.append(icon_entry)

    rt_group_icon = MagicMock()
    rt_group_icon.id = 14
    rt_group_icon.directory.entries = grp_entries

    rt_icon = MagicMock()
    rt_icon.id = 3
    rt_icon.directory.entries = icon_entries

    pe = MagicMock()
    pe.DIRECTORY_ENTRY_RESOURCE.entries = [rt_group_icon, rt_icon]
    pe.get_data.side_effect = lambda rva, size: rva_map[rva][:size]
    return pe


def test_extract_exe_icons_missing_file_raises(tmp_path: Path) -> None:
    """extract_exe_icons raises IconExtractorError when exe_path does not exist."""
    missing = tmp_path / "does_not_exist.exe"
    with pytest.raises(IconExtractorError, match="not found|does not exist"):
        extract_exe_icons(missing)


def test_extract_exe_icons_directory_path_raises(tmp_path: Path) -> None:
    """extract_exe_icons raises IconExtractorError when exe_path is a directory."""
    with pytest.raises(IconExtractorError, match="file"):
        extract_exe_icons(tmp_path)


def test_extract_exe_icons_no_resources_raises(tmp_path: Path) -> None:
    """extract_exe_icons raises IconExtractorError when PE has no icon resources."""
    exe_file = tmp_path / "empty.exe"
    exe_file.write_bytes(b"MZ" + b"\x00" * 64)

    pe = MagicMock()
    pe.DIRECTORY_ENTRY_RESOURCE = None

    with patch("src.icon_extractor.pefile.PE", return_value=pe):
        with pytest.raises(IconExtractorError, match="No icon resources found in executable."):
            extract_exe_icons(exe_file)

    pe.close.assert_called_once()


def test_extract_exe_icons_filters_by_min_size_and_builds_valid_ico(tmp_path: Path) -> None:
    """extract_exe_icons writes _all.ico and >= min_size individual .ico files with valid headers."""
    exe_file = tmp_path / "MyApp.exe"
    exe_file.write_bytes(b"MZ" + b"\x00" * 64)

    # Group 101 has 3 variants: 32x32 (n_id=1), 128x128 (n_id=2), 256x256 stored as 0x0 (n_id=3)
    png_256 = b"\x89PNG\r\n\x1a\n" + b"A" * 40
    bmp_128 = b"\x28\x00\x00\x00" + b"B" * 30
    bmp_32 = b"\x28\x00\x00\x00" + b"C" * 20

    grp_payload = _build_grp_icon_dir([
        (32, 32, 0, 0, 1, 32, len(bmp_32), 1),
        (128, 128, 0, 0, 1, 32, len(bmp_128), 2),
        (0, 0, 0, 0, 1, 32, len(png_256), 3),
    ])
    mock_pe = _make_mock_pe(
        groups=[(101, grp_payload)],
        icons={1: bmp_32, 2: bmp_128, 3: png_256},
    )

    with patch("src.icon_extractor.pefile.PE", return_value=mock_pe):
        result = extract_exe_icons(exe_file, min_size=100)

    expected_dir = tmp_path / "MyApp_icon"
    assert expected_dir.is_dir()
    assert result["exe_path"] == str(exe_file)
    assert result["output_dir"] == str(expected_dir)
    assert result["total_variants"] == 3
    assert result["used_fallback"] is False

    filenames = [Path(p).name for p in result["extracted_files"]]
    assert "MyApp_g101_all.ico" in filenames
    assert "MyApp_g101_128x128_32bit.ico" in filenames
    assert "MyApp_g101_256x256_32bit.ico" in filenames
    assert "MyApp_g101_32x32_32bit.ico" not in filenames

    # Verify ICO magic bytes (00 00 01 00) and image count in _all.ico
    all_ico_bytes = (expected_dir / "MyApp_g101_all.ico").read_bytes()
    assert all_ico_bytes[:4] == b"\x00\x00\x01\x00"
    reserved, ico_type, count = struct.unpack("<HHH", all_ico_bytes[:6])
    assert (reserved, ico_type, count) == (0, 1, 3)

    # Verify individual 256x256 ICO header & payload
    ico_256_bytes = (expected_dir / "MyApp_g101_256x256_32bit.ico").read_bytes()
    assert ico_256_bytes[:4] == b"\x00\x00\x01\x00"
    assert struct.unpack("<HHH", ico_256_bytes[:6]) == (0, 1, 1)
    w, h, cc, res, planes, bpp, size, offset = struct.unpack("<BBBBHHII", ico_256_bytes[6:22])
    assert (w, h, bpp, size, offset) == (0, 0, 32, len(png_256), 22)
    assert ico_256_bytes[offset : offset + size] == png_256


def test_extract_exe_icons_legacy_fallback_largest_variant(tmp_path: Path) -> None:
    """When no variants meet min_size, extract_exe_icons falls back to largest variant(s)."""
    exe_file = tmp_path / "Legacy.exe"
    exe_file.write_bytes(b"MZ" + b"\x00" * 64)

    bmp_16 = b"16x16"
    bmp_48 = b"48x48_largest"

    grp_payload = _build_grp_icon_dir([
        (16, 16, 0, 0, 1, 32, len(bmp_16), 1),
        (48, 48, 0, 0, 1, 32, len(bmp_48), 2),
    ])
    mock_pe = _make_mock_pe(
        groups=[(1, grp_payload)],
        icons={1: bmp_16, 2: bmp_48},
    )

    with patch("src.icon_extractor.pefile.PE", return_value=mock_pe):
        result = extract_exe_icons(exe_file, min_size=100)

    assert result["used_fallback"] is True
    assert result["total_variants"] == 2

    filenames = [Path(p).name for p in result["extracted_files"]]
    assert "Legacy_g1_all.ico" in filenames
    assert "Legacy_g1_48x48_32bit.ico" in filenames
    assert "Legacy_g1_16x16_32bit.ico" not in filenames


def test_format_icon_results_markdown_lists_folder_count_and_files(tmp_path: Path) -> None:
    """format_icon_results_markdown renders output folder, variant count, and filenames."""
    out_dir = tmp_path / "App_icon"
    result: dict[str, Any] = {
        "exe_path": str(tmp_path / "App.exe"),
        "output_dir": str(out_dir),
        "extracted_files": [
            str(out_dir / "App_g1_all.ico"),
            str(out_dir / "App_g1_256x256_32bit.ico"),
        ],
        "total_variants": 3,
        "used_fallback": False,
    }

    md = format_icon_results_markdown(result)
    assert str(out_dir) in md
    assert "2" in md
    assert "App_g1_all.ico" in md
    assert "App_g1_256x256_32bit.ico" in md
