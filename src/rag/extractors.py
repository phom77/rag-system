"""Two-path document extraction: local plain-text fast path and Docling Serve."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from rag.discovery import is_plain_text
from rag.docling_client import DoclingConversionResult, ExtractedPage
from rag.normalize import DEFAULT_MAX_BYTES, normalize_bytes, read_limited

PLAIN_TEXT_PARSER_KEY = "plain_text"


class DoclingConverter(Protocol):
    """Minimal Docling client contract used by extraction and ingestion."""

    @property
    def parser_key(self) -> str: ...

    def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult: ...


@dataclass(frozen=True)
class ExtractedDocument:
    """Normalized extracted text and page blocks ready for chunking."""

    full_text: str
    pages: tuple[ExtractedPage, ...]
    parser_key: str
    source_sha256: str
    byte_size: int


def sha256_hex(data: bytes) -> str:
    """Return the lowercase SHA-256 hex digest of raw file bytes."""
    return hashlib.sha256(data).hexdigest()


def extract_file(
    path: Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    docling_client: DoclingConverter | None = None,
) -> ExtractedDocument:
    """Read ``path`` within ``max_bytes`` and extract normalized text + page lineage."""
    data = read_limited(path, max_bytes)
    digest = sha256_hex(data)
    if is_plain_text(path):
        text = normalize_bytes(data, max_bytes)
        return ExtractedDocument(
            full_text=text,
            pages=(ExtractedPage(page_no=None, text=text),),
            parser_key=PLAIN_TEXT_PARSER_KEY,
            source_sha256=digest,
            byte_size=len(data),
        )

    if docling_client is None:
        raise RuntimeError(f"Docling client is required to extract {path.name!r}")
    converted = docling_client.convert_bytes(path.name, data)
    return ExtractedDocument(
        full_text=converted.full_text,
        pages=converted.pages,
        parser_key=converted.parser_key,
        source_sha256=digest,
        byte_size=len(data),
    )
