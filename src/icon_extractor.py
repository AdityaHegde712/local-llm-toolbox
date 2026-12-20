"""Windows PE executable (.exe) icon extractor using pefile and stdlib struct."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pefile

_RT_ICON = 3
_RT_GROUP_ICON = 14

_GRPICONHEADER_STRUCT = struct.Struct("<HHH")
_GRPICONDIRENTRY_STRUCT = struct.Struct("<BBBBHHIH")
_ICONDIR_STRUCT = struct.Struct("<HHH")
_ICONDIRENTRY_STRUCT = struct.Struct("<BBBBHHII")


class IconExtractorError(Exception):
    """Raised when PE icon extraction fails validation or parsing."""


@dataclass(frozen=True)
class _IconVariant:
    """Parsed icon variant from RT_GROUP_ICON matched with its RT_ICON payload."""

    group_label: str
    raw_width: int
    raw_height: int
    width: int
    height: int
    color_count: int
    planes: int
    bit_count: int
    payload: bytes


def _sanitize_label(label: str) -> str:
    """Sanitize a resource group ID/name into a safe filename component."""
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in label)
    return cleaned.strip("_") or "0"


def _extract_resource_bytes(pe: pefile.PE, lang_entry: Any) -> bytes:
    """Extract raw resource bytes from a pefile language directory entry."""
    data_struct = getattr(getattr(lang_entry, "data", None), "struct", None)
    if data_struct is None:
        return b""
    rva = int(data_struct.OffsetToData)
    size = int(data_struct.Size)
    if size <= 0:
        return b""
    return bytes(pe.get_data(rva, size))


def _collect_rt_icons(pe: pefile.PE, type_entry: Any) -> dict[int, bytes]:
    """Collect RT_ICON payloads keyed by integer resource ID."""
    icons: dict[int, bytes] = {}
    directory = getattr(type_entry, "directory", None)
    if directory is None:
        return icons

    for icon_entry in getattr(directory, "entries", []):
        icon_id = getattr(icon_entry, "id", None)
        if icon_id is None:
            continue
        icon_dir = getattr(icon_entry, "directory", None)
        if icon_dir is None:
            continue
        for lang_entry in getattr(icon_dir, "entries", []):
            payload = _extract_resource_bytes(pe, lang_entry)
            if payload:
                icons[int(icon_id)] = payload
                break
    return icons


def _collect_group_variants(
    pe: pefile.PE,
    group_type_entry: Any,
    rt_icons: dict[int, bytes],
) -> list[tuple[str, list[_IconVariant]]]:
    """Parse RT_GROUP_ICON entries and pair each entry with its RT_ICON payload."""
    groups: list[tuple[str, list[_IconVariant]]] = []
    directory = getattr(group_type_entry, "directory", None)
    if directory is None:
        return groups

    for idx, grp_entry in enumerate(getattr(directory, "entries", [])):
        raw_id = getattr(grp_entry, "id", None)
        raw_name = getattr(grp_entry, "name", None)
        if raw_id is not None:
            group_label = _sanitize_label(str(raw_id))
        elif raw_name is not None:
            group_label = _sanitize_label(str(raw_name))
        else:
            group_label = str(idx)

        grp_dir = getattr(grp_entry, "directory", None)
        if grp_dir is None:
            continue

        grp_bytes = b""
        for lang_entry in getattr(grp_dir, "entries", []):
            grp_bytes = _extract_resource_bytes(pe, lang_entry)
            if grp_bytes:
                break

        if len(grp_bytes) < _GRPICONHEADER_STRUCT.size:
            continue

        _reserved, res_type, count = _GRPICONHEADER_STRUCT.unpack_from(grp_bytes, 0)
        if res_type != 1 or count <= 0:
            continue

        variants: list[_IconVariant] = []
        offset = _GRPICONHEADER_STRUCT.size
        for _ in range(count):
            if offset + _GRPICONDIRENTRY_STRUCT.size > len(grp_bytes):
                break
            (
                raw_w,
                raw_h,
                color_count,
                _entry_reserved,
                planes,
                bit_count,
                _bytes_in_res,
                n_id,
            ) = _GRPICONDIRENTRY_STRUCT.unpack_from(grp_bytes, offset)
            offset += _GRPICONDIRENTRY_STRUCT.size

            payload = rt_icons.get(int(n_id))
            if not payload:
                continue

            width = 256 if raw_w == 0 else raw_w
            height = 256 if raw_h == 0 else raw_h
            variants.append(
                _IconVariant(
                    group_label=group_label,
                    raw_width=raw_w,
                    raw_height=raw_h,
                    width=width,
                    height=height,
                    color_count=color_count,
                    planes=planes,
                    bit_count=bit_count,
                    payload=payload,
                )
            )

        if variants:
            groups.append((group_label, variants))

    return groups


def _build_ico_bytes(variants: list[_IconVariant]) -> bytes:
    """Assemble a valid Windows .ico binary from one or more icon variants."""
    count = len(variants)
    header = _ICONDIR_STRUCT.pack(0, 1, count)
    image_offset = _ICONDIR_STRUCT.size + _ICONDIRENTRY_STRUCT.size * count

    dir_entries: list[bytes] = []
    payloads: list[bytes] = []
    for variant in variants:
        dir_entries.append(
            _ICONDIRENTRY_STRUCT.pack(
                variant.raw_width,
                variant.raw_height,
                variant.color_count,
                0,
                variant.planes,
                variant.bit_count,
                len(variant.payload),
                image_offset,
            )
        )
        payloads.append(variant.payload)
        image_offset += len(variant.payload)

    return header + b"".join(dir_entries) + b"".join(payloads)


def extract_exe_icons(exe_path: str | Path, min_size: int = 100) -> dict[str, Any]:
    """Extract .ico icon files from a Windows PE executable into <exe_stem>_icon/."""
    raw_path = str(exe_path).strip() if exe_path is not None else ""
    if not raw_path:
        raise IconExtractorError("Executable path cannot be empty.")

    path = Path(raw_path)
    if not path.exists():
        raise IconExtractorError(f"Executable not found: {path}")
    if not path.is_file():
        raise IconExtractorError(f"Executable path is not a file: {path}")

    pe: pefile.PE | None = None
    try:
        pe = pefile.PE(str(path), fast_load=True)
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        resource_dir = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
        if resource_dir is None:
            raise IconExtractorError("No icon resources found in executable.")

        rt_icons: dict[int, bytes] = {}
        group_type_entry: Any = None
        for type_entry in getattr(resource_dir, "entries", []):
            entry_id = getattr(type_entry, "id", None)
            if entry_id == _RT_ICON:
                rt_icons = _collect_rt_icons(pe, type_entry)
            elif entry_id == _RT_GROUP_ICON:
                group_type_entry = type_entry

        if group_type_entry is None or not rt_icons:
            raise IconExtractorError("No icon resources found in executable.")

        groups = _collect_group_variants(pe, group_type_entry, rt_icons)
        if not groups:
            raise IconExtractorError("No icon resources found in executable.")
    except IconExtractorError:
        raise
    except (pefile.PEFormatError, OSError, ValueError) as exc:
        raise IconExtractorError(f"Failed to parse executable '{path}': {exc}") from exc
    finally:
        if pe is not None:
            pe.close()

    out_dir = path.parent / f"{path.stem}_icon"
    out_dir.mkdir(parents=True, exist_ok=True)

    extracted_files: list[str] = []
    all_variants: list[_IconVariant] = []
    for group_label, variants in groups:
        all_variants.extend(variants)
        combined_path = out_dir / f"{path.stem}_g{group_label}_all.ico"
        combined_path.write_bytes(_build_ico_bytes(variants))
        extracted_files.append(str(combined_path))

    matching = [v for v in all_variants if v.width >= min_size or v.height >= min_size]
    used_fallback = False
    if not matching:
        used_fallback = True
        max_dim = max(max(v.width, v.height) for v in all_variants)
        matching = [v for v in all_variants if max(v.width, v.height) == max_dim]

    for variant in matching:
        individual_name = (
            f"{path.stem}_g{variant.group_label}_{variant.width}x{variant.height}"
            f"_{variant.bit_count}bit.ico"
        )
        individual_path = out_dir / individual_name
        individual_path.write_bytes(_build_ico_bytes([variant]))
        extracted_files.append(str(individual_path))

    return {
        "exe_path": str(path),
        "output_dir": str(out_dir),
        "extracted_files": extracted_files,
        "total_variants": len(all_variants),
        "used_fallback": used_fallback,
    }


def format_icon_results_markdown(result: dict[str, Any]) -> str:
    """Format icon extraction results as clean GitHub-Flavored Markdown."""
    output_dir = str(result.get("output_dir", ""))
    extracted_files: list[str] = list(result.get("extracted_files", []))
    total_variants = int(result.get("total_variants", 0))
    used_fallback = bool(result.get("used_fallback", False))

    lines = [
        "### EXE Icon Extraction Complete",
        f"- **Output folder**: `{output_dir}`",
        f"- **Extracted files**: {len(extracted_files)} (from {total_variants} icon variant(s))",
    ]
    if used_fallback:
        lines.append(
            "- **Note**: No variants met the minimum size threshold; exported the largest available icon(s)."
        )
    lines.append("")
    lines.append("**Files:**")
    for file_path in extracted_files:
        lines.append(f"- `{Path(file_path).name}`")
    return "\n".join(lines)
