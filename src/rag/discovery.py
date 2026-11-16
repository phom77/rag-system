"""Discover supported plain-text and rich document files in a local directory."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})
PLAIN_TEXT_SUFFIXES = frozenset({".md", ".markdown", ".txt"})
DOCLING_DOCUMENT_SUFFIXES = frozenset(
    {
        ".pdf",
        ".docx",
        ".docm",
        ".dotx",
        ".dotm",
        ".pptx",
        ".pptm",
        ".potx",
        ".potm",
        ".ppsx",
        ".ppsm",
        ".xlsx",
        ".xls",
        ".csv",
        ".html",
        ".htm",
        ".xhtml",
        ".adoc",
        ".asciidoc",
        ".asc",
    }
)
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp"})


def is_plain_text(path: Path) -> bool:
    """Return True when ``path`` is handled locally without Docling."""
    return path.suffix.lower() in PLAIN_TEXT_SUFFIXES


def is_supported_filename(name: str, *, include_images: bool = False) -> bool:
    """Return True when ``name`` has an enabled document extension."""
    suffix = Path(name).suffix.lower()
    if suffix in PLAIN_TEXT_SUFFIXES or suffix in DOCLING_DOCUMENT_SUFFIXES:
        return True
    return include_images and suffix in IMAGE_SUFFIXES


@dataclass
class DiscoveryResult:
    """Files selected for ingestion and entries that were left out."""

    root: Path
    files: list[Path] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """True when every directory under the root could be listed."""
        return not self.errors

    def relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


def _is_hidden(name: str) -> bool:
    return name.startswith(".")


def discover(root: Path, *, include_images: bool = False) -> DiscoveryResult:
    """Walk ``root`` recursively and select supported documents.

    Hidden files and directories are ignored. Symbolic links are never
    followed; links to files and directories are reported as skipped.
    Files are returned sorted by their relative POSIX path.
    """
    root = root.resolve()
    result = DiscoveryResult(root=root)

    def on_error(exc: OSError) -> None:
        location = Path(exc.filename) if exc.filename else root
        try:
            rel = location.relative_to(root).as_posix() or "."
        except ValueError:
            rel = str(location)
        result.errors.append((rel, f"cannot list directory: {exc.strerror or exc}"))

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_error, followlinks=False):
        current = Path(dirpath)
        kept_dirs = []
        for name in dirnames:
            if _is_hidden(name):
                continue
            path = current / name
            if path.is_symlink():
                result.skipped.append((result.relative(path), "symbolic link"))
                continue
            kept_dirs.append(name)
        dirnames[:] = sorted(kept_dirs)

        for name in filenames:
            if _is_hidden(name) or not is_supported_filename(name, include_images=include_images):
                continue
            path = current / name
            if path.is_symlink():
                result.skipped.append((result.relative(path), "symbolic link"))
                continue
            if path.is_file():
                result.files.append(path)

    result.files.sort(key=result.relative)
    result.skipped.sort()
    return result
