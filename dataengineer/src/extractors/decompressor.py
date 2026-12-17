from __future__ import annotations

import gzip
import lzma
import shutil
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from src.extractors.file_detector import CompressionType, detect_compression

_CHUNK_BYTES = 4 * 1024 * 1024


@dataclass
class DecompressedFileItem:
    path: Path
    original_name: str
    compression: CompressionType
    original_size_bytes: int
    decompressed_size_bytes: int


def _strip_compression_ext(filename: str, suffix: str) -> str:
    if filename.lower().endswith(suffix):
        return filename[: -len(suffix)]
    return f"{filename}.out"


def _stream_copy_with_limit(src_fh, dest_path: Path, max_bytes: int) -> int:
    total = 0
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with dest_path.open("wb") as out_fh:
        while True:
            chunk = src_fh.read(_CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(
                    f"Decompressed output exceeded safety limit ({max_bytes / (1024 * 1024):.0f} MB)"
                )
            out_fh.write(chunk)
    return total


def _is_ignored_archive_member(name: str) -> bool:
    parts = Path(name).parts
    if not parts:
        return True
    if "__MACOSX" in parts:
        return True
    base = parts[-1]
    return base.startswith(".") or base.startswith("._")


def decompress_to_directory(
    source_path: str | Path,
    dest_dir: str | Path,
    *,
    max_output_mb: float = 1500.0,
    max_pickle_compressed_mb: float = 100.0,
    allow_large_pickle: bool = False,
) -> list[DecompressedFileItem]:
    """
    Detect compression by magic bytes and safely decompress into `dest_dir`.
    Protects against Zip-Slip path traversal and decompression bombs.
    """
    src = Path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    out_root = Path(dest_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    orig_size = src.stat().st_size
    max_bytes = int(max_output_mb * 1024 * 1024)
    compression = detect_compression(src)

    if compression == "none":
        return [
            DecompressedFileItem(
                path=src,
                original_name=src.name,
                compression="none",
                original_size_bytes=orig_size,
                decompressed_size_bytes=orig_size,
            )
        ]

    if compression == "xz":
        if (
            src.name.lower().endswith(".pkl.xz")
            and not allow_large_pickle
            and (orig_size / (1024 * 1024)) > max_pickle_compressed_mb
        ):
            raise ValueError(
                f"Compressed pickle '{src.name}' ({orig_size / (1024 * 1024):.1f} MB) exceeds "
                f"max_pickle_compressed_mb={max_pickle_compressed_mb}. Set allow_large_pickle=True to override."
            )
        inner_name = _strip_compression_ext(src.name, ".xz")
        dest_file = out_root / inner_name
        with lzma.open(src, "rb") as lz_fh:
            written = _stream_copy_with_limit(lz_fh, dest_file, max_bytes)
        return [
            DecompressedFileItem(
                path=dest_file,
                original_name=src.name,
                compression="xz",
                original_size_bytes=orig_size,
                decompressed_size_bytes=written,
            )
        ]

    if compression == "gzip":
        inner_name = _strip_compression_ext(src.name, ".gz")
        dest_file = out_root / inner_name
        with gzip.open(src, "rb") as gz_fh:
            written = _stream_copy_with_limit(gz_fh, dest_file, max_bytes)
        return [
            DecompressedFileItem(
                path=dest_file,
                original_name=src.name,
                compression="gzip",
                original_size_bytes=orig_size,
                decompressed_size_bytes=written,
            )
        ]

    if compression == "zip":
        items: list[DecompressedFileItem] = []
        total_written = 0
        with zipfile.ZipFile(src, "r") as zf:
            for member in zf.infolist():
                if member.is_dir() or _is_ignored_archive_member(member.filename):
                    continue
                target = (out_root / member.filename).resolve()
                if not str(target).startswith(str(out_root) + "/") and target != out_root:
                    raise ValueError(f"Unsafe zip member path (Zip-Slip blocked): {member.filename}")
                with zf.open(member, "r") as m_fh:
                    written = _stream_copy_with_limit(m_fh, target, max_bytes - total_written)
                total_written += written
                items.append(
                    DecompressedFileItem(
                        path=target,
                        original_name=Path(member.filename).name,
                        compression="zip",
                        original_size_bytes=member.compress_size,
                        decompressed_size_bytes=written,
                    )
                )
        if not items:
            raise ValueError(f"ZIP archive '{src.name}' contains no extractable data files")
        return items

    if compression == "tar_gz":
        items = []
        total_written = 0
        with tarfile.open(src, "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile() or _is_ignored_archive_member(member.name):
                    continue
                target = (out_root / member.name).resolve()
                if not str(target).startswith(str(out_root) + "/") and target != out_root:
                    raise ValueError(f"Unsafe tar member path (path traversal blocked): {member.name}")
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                with extracted:
                    written = _stream_copy_with_limit(extracted, target, max_bytes - total_written)
                total_written += written
                items.append(
                    DecompressedFileItem(
                        path=target,
                        original_name=Path(member.name).name,
                        compression="tar_gz",
                        original_size_bytes=orig_size,
                        decompressed_size_bytes=written,
                    )
                )
        if not items:
            raise ValueError(f"tar.gz archive '{src.name}' contains no extractable data files")
        return items

    # Fallback copy
    dest_file = out_root / src.name
    shutil.copy2(src, dest_file)
    return [
        DecompressedFileItem(
            path=dest_file,
            original_name=src.name,
            compression="none",
            original_size_bytes=orig_size,
            decompressed_size_bytes=orig_size,
        )
    ]
