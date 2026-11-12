"""Discover Markdown source files in a local directory."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})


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


def _is_markdown(name: str) -> bool:
    return Path(name).suffix.lower() in MARKDOWN_SUFFIXES


def discover(root: Path) -> DiscoveryResult:
    """Walk ``root`` recursively and select Markdown files.

    Hidden files and directories are ignored. Symbolic links are never
    followed; links to Markdown files and to directories are reported as
    skipped. Files are returned sorted by their relative POSIX path.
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
            if _is_hidden(name) or not _is_markdown(name):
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
