"""Validate raw file bytes and normalize them to canonical text."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

NORMALIZER_VERSION = "1"
DEFAULT_MAX_BYTES = 10 * 1024 * 1024

# C0 and C1 control characters except tab (\x09) and line feed (\x0a).
# Carriage returns are converted to line feeds before this pattern is applied.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


class RejectedInput(Exception):
    """Raised when a file cannot be accepted. The message is the reason."""


def read_limited(path: Path, max_bytes: int) -> bytes:
    """Read a file, refusing to load more than ``max_bytes``."""
    size = path.stat().st_size
    if size > max_bytes:
        raise RejectedInput(f"file exceeds size limit ({size} > {max_bytes} bytes)")
    with path.open("rb") as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RejectedInput(f"file exceeds size limit (> {max_bytes} bytes)")
    return data


def normalize_bytes(data: bytes, max_bytes: int = DEFAULT_MAX_BYTES) -> str:
    """Decode strict UTF-8 and return NFC text with LF line endings.

    Raises :class:`RejectedInput` for oversized, undecodable, or textless input.
    """
    if len(data) > max_bytes:
        raise RejectedInput(f"file exceeds size limit ({len(data)} > {max_bytes} bytes)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RejectedInput(f"invalid UTF-8 at byte {exc.start}") from None
    return normalize_text(text)


def normalize_text(text: str) -> str:
    """Normalize already decoded text. See :func:`normalize_bytes`."""
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS.sub("", text)
    text = unicodedata.normalize("NFC", text)
    if not text.strip():
        raise RejectedInput("no readable text")
    return text
