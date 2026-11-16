"""Split normalized Markdown text into passages with exact source locations."""

from __future__ import annotations

import bisect
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from importlib.metadata import version

from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from rag import ids
from rag.normalize import NORMALIZER_VERSION

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 150

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+$")


class ChunkingError(Exception):
    """Raised when passages cannot be mapped back to the source text."""


@dataclass(frozen=True)
class ChunkConfig:
    """Splitter settings. Sizes are measured in characters."""

    chunk_size: int = DEFAULT_CHUNK_SIZE
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

    @cached_property
    def settings(self) -> dict[str, object]:
        return {
            "splitter": "langchain_text_splitters.RecursiveCharacterTextSplitter",
            "language": "markdown",
            "splitter_version": version("langchain-text-splitters"),
            "length_function": "characters",
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "normalizer_version": NORMALIZER_VERSION,
        }

    @cached_property
    def settings_json(self) -> str:
        return json.dumps(self.settings, sort_keys=True, separators=(",", ":"))

    @cached_property
    def config_id(self) -> str:
        return ids.config_id(self.settings_json)


@dataclass(frozen=True)
class Passage:
    """A contiguous slice of the normalized revision text."""

    ordinal: int
    text: str
    start_char: int
    end_char: int
    start_line: int
    end_line: int
    heading_path: tuple[str, ...]
    start_page: int | None = None
    end_page: int | None = None
    parser: str | None = None


def _heading_events(text: str) -> list[tuple[int, int, str]]:
    """Return ``(line_offset, level, title)`` for ATX headings outside code fences."""
    events: list[tuple[int, int, str]] = []
    fence: str | None = None
    offset = 0
    for line in text.split("\n"):
        fence_match = _FENCE.match(line)
        if fence is not None:
            if fence_match and fence_match.group(1)[0] == fence[0] and len(fence_match.group(1)) >= len(fence):
                if not line.strip().lstrip(fence[0]):
                    fence = None
        elif fence_match:
            fence = fence_match.group(1)
        else:
            heading = _ATX_HEADING.match(line)
            if heading:
                title = _CLOSING_HASHES.sub("", heading.group(2) or "").strip()
                if title:
                    events.append((offset, len(heading.group(1)), title))
        offset += len(line) + 1
    return events


class _HeadingTracker:
    """Yield the heading path in effect at non-decreasing text offsets."""

    def __init__(self, text: str) -> None:
        self._events = _heading_events(text)
        self._index = 0
        self._stack: list[tuple[int, str]] = []

    def path_at(self, position: int) -> tuple[str, ...]:
        while self._index < len(self._events) and self._events[self._index][0] <= position:
            _, level, title = self._events[self._index]
            while self._stack and self._stack[-1][0] >= level:
                self._stack.pop()
            self._stack.append((level, title))
            self._index += 1
        return tuple(title for _, title in self._stack)


def _make_splitter(config: ChunkConfig) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter.from_language(
        Language.MARKDOWN,
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        add_start_index=True,
    )


def split_markdown(text: str, config: ChunkConfig) -> list[Passage]:
    """Split normalized text into passages in source order.

    Every passage satisfies ``text[p.start_char:p.end_char] == p.text``.
    """
    documents = _make_splitter(config).create_documents([text])
    line_starts = [0] + [i + 1 for i, ch in enumerate(text) if ch == "\n"]
    headings = _HeadingTracker(text)

    passages: list[Passage] = []
    cursor = 0
    for document in documents:
        chunk = document.page_content
        start = document.metadata.get("start_index", -1)
        if start < 0 or text[start : start + len(chunk)] != chunk:
            start = text.find(chunk, cursor)
        if start < 0:
            raise ChunkingError(f"passage {len(passages)} cannot be located in the source text")
        end = start + len(chunk)
        passages.append(
            Passage(
                ordinal=len(passages),
                text=chunk,
                start_char=start,
                end_char=end,
                start_line=bisect.bisect_right(line_starts, start),
                end_line=bisect.bisect_right(line_starts, max(start, end - 1)),
                heading_path=headings.path_at(start),
            )
        )
        cursor = start
    return passages


def split_extracted_document(
    pages: Sequence[tuple[int | None, str]],
    config: ChunkConfig,
    *,
    parser: str | None = None,
) -> tuple[str, list[Passage]]:
    """Join extracted pages, split into passages, and map char spans back to page ranges."""
    parts: list[str] = []
    page_spans: list[tuple[int, int, int]] = []
    offset = 0
    for page_no, page_text in pages:
        if not page_text.strip():
            continue
        if parts:
            offset += 2  # "\n\n" separator
        start = offset
        end = start + len(page_text)
        parts.append(page_text)
        if page_no is not None:
            page_spans.append((start, end, page_no))
        offset = end

    full_text = "\n\n".join(parts)
    if not full_text.strip():
        return "", []

    raw_passages = split_markdown(full_text, config)
    mapped: list[Passage] = []
    for p in raw_passages:
        overlapping = [
            page_no
            for span_start, span_end, page_no in page_spans
            if span_end > p.start_char and span_start < p.end_char
        ]
        start_page = min(overlapping) if overlapping else None
        end_page = max(overlapping) if overlapping else None
        mapped.append(
            Passage(
                ordinal=p.ordinal,
                text=p.text,
                start_char=p.start_char,
                end_char=p.end_char,
                start_line=p.start_line,
                end_line=p.end_line,
                heading_path=p.heading_path,
                start_page=start_page,
                end_page=end_page,
                parser=parser,
            )
        )
    return full_text, mapped
