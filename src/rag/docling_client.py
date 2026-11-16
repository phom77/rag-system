"""HTTP client and JSON extractor for ``docling-serve``."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from rag.config import DoclingConfig
from rag.normalize import RejectedInput, normalize_text

IMAGE_PLACEHOLDER = "<!-- image -->"
PASSWORD_PROTECTED_PDF_DETAIL = "PDF is password-protected (Incorrect password)"

# Map Kangxi/CJK radical code points back to CJK Unified Ideographs (adapted from OpenRAG).
_CJK_RADICAL_TABLE = {
    cp: unicodedata.normalize("NFKC", chr(cp))
    for cp in range(0x2E80, 0x2FE0)
    if unicodedata.normalize("NFKC", chr(cp)) != chr(cp)
}

_EASYOCR_LANGUAGES: dict[str, str] = {
    "en": "en",
    "vi": "vi",
    "ja": "ja",
    "ko": "ko",
    "zh-Hans": "ch_sim",
    "zh-Hant": "ch_tra",
    "fr": "fr",
    "de": "de",
    "es": "es",
    "it": "it",
    "pt": "pt",
    "ru": "ru",
    "uk": "uk",
    "th": "th",
    "ar": "ar",
}

_PDF_ENCRYPT_RE = re.compile(rb"/Encrypt\s*(?:\d+\s+\d+\s+R|<<)")
_STARTXREF_RE = re.compile(rb"startxref\s+(\d+)")
_XREF_SECTION_START_RE = re.compile(rb"\s*(?:(xref)|\d+\s+\d+\s+obj\b)")
_OBJ_DICT_END_RE = re.compile(rb"stream|endobj")
_XREF_TYPE_RE = re.compile(rb"/Type\s*/XRef\b")


class DoclingServiceUnavailableError(Exception):
    """Raised when ``docling-serve`` cannot be reached or returns HTTP 5xx."""


class DoclingConversionError(Exception):
    """Raised when ``docling-serve`` rejects or fails to convert a document."""


@dataclass(frozen=True)
class ExtractedPage:
    """Normalized Markdown/text block for one page (or unpaged section)."""

    page_no: int | None
    text: str


@dataclass(frozen=True)
class DoclingConversionResult:
    """Structured extraction output returned by ``DoclingServeClient``."""

    pages: tuple[ExtractedPage, ...]
    full_text: str
    parser_key: str
    mimetype: str | None = None


def normalize_cjk_radicals(text: str) -> str:
    """Replace Kangxi/CJK radical look-alikes with unified ideographs."""
    return text.translate(_CJK_RADICAL_TABLE)


def resolve_easyocr_languages(languages: Sequence[str]) -> list[str]:
    """Translate neutral language tags to EasyOCR codes, keeping English last."""
    prioritized = [lang for lang in languages if lang != "en"]
    if "en" in languages:
        prioritized.append("en")
    return [_EASYOCR_LANGUAGES.get(lang, lang) for lang in prioritized]


def _active_trailer_dict(content: bytes) -> bytes | None:
    header = content.find(b"%PDF-", 0, 1024)
    if header < 0:
        return None
    matches = list(_STARTXREF_RE.finditer(content, max(0, len(content) - 1024)))
    if not matches:
        return None
    offset = int(matches[-1].group(1))
    for start in dict.fromkeys((offset, offset + header)):
        section = _XREF_SECTION_START_RE.match(content, start)
        if section is None:
            continue
        if section.group(1):
            trailer = content.find(b"trailer", section.end())
            if trailer < 0:
                return None
            end = content.find(b"startxref", trailer)
            return content[trailer : end if end >= 0 else None]
        dict_end = _OBJ_DICT_END_RE.search(content, section.end())
        xref_dict = content[section.end() : dict_end.start() if dict_end else None]
        if _XREF_TYPE_RE.search(xref_dict):
            return xref_dict
    return None


def is_encrypted_pdf(content: bytes) -> bool:
    """Return True when ``content`` is a PDF declaring an active ``/Encrypt`` trailer."""
    trailer = _active_trailer_dict(content)
    return trailer is not None and _PDF_ENCRYPT_RE.search(trailer) is not None


def _format_docling_errors(payload: dict[str, Any]) -> str:
    errors = payload.get("errors")
    parts: list[str] = []
    if isinstance(errors, list):
        for item in errors:
            if isinstance(item, dict):
                msg = item.get("error_message") or item.get("message") or item.get("detail")
                if msg:
                    parts.append(str(msg))
            elif item:
                parts.append(str(item))
    detail = payload.get("detail") or payload.get("error")
    if isinstance(detail, str) and detail.strip():
        parts.append(detail.strip())
    joined = "; ".join(dict.fromkeys(parts))
    return joined[:400] if joined else "Docling conversion failed"


def _format_text_item(item: dict[str, Any]) -> str:
    raw = str(item.get("text") or "").strip()
    if not raw:
        return ""
    label = str(item.get("label") or "").lower()
    if label in {"title", "section_header"}:
        raw_level = item.get("level")
        level = int(raw_level) if isinstance(raw_level, int) and raw_level >= 1 else (1 if label == "title" else 2)
        level = min(max(level, 1), 6)
        return f"{'#' * level} {raw}"
    if label == "list_item":
        return raw if raw.startswith(("- ", "* ")) else f"- {raw}"
    if label == "code":
        return f"```\n{raw}\n```"
    return raw


def _format_table_markdown(table: dict[str, Any]) -> str:
    table_data = table.get("data")
    if not isinstance(table_data, dict):
        return ""
    rows: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for cell in table_data.get("table_cells") or []:
        if not isinstance(cell, dict):
            continue
        r = int(cell.get("start_row_offset_idx") or 0)
        c = int(cell.get("start_col_offset_idx") or 0)
        text = str(cell.get("text") or "").replace("|", "\\|").replace("\n", " ").strip()
        rows[r].append((c, text))
    if not rows:
        return ""
    ordered_rows = []
    max_cols = 0
    for r in sorted(rows):
        cells = [text for _, text in sorted(rows[r], key=lambda pair: pair[0])]
        max_cols = max(max_cols, len(cells))
        ordered_rows.append(cells)
    if max_cols == 0:
        return ""
    lines: list[str] = []
    for idx, cells in enumerate(ordered_rows):
        padded = cells + [""] * (max_cols - len(cells))
        lines.append("| " + " | ".join(padded) + " |")
        if idx == 0:
            lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    return "\n".join(lines)


def _extract_page_no(entry: dict[str, Any]) -> int | None:
    prov = entry.get("prov")
    if isinstance(prov, list) and prov and isinstance(prov[0], dict):
        page_no = prov[0].get("page_no")
        if isinstance(page_no, int) and page_no >= 1:
            return page_no
    return None


def extract_pages_from_docling_json(doc_dict: dict[str, Any]) -> list[ExtractedPage]:
    """Extract ordered, page-grouped Markdown blocks from Docling ``json_content``."""
    grouped: dict[int | None, list[str]] = defaultdict(list)

    for item in doc_dict.get("texts") or []:
        if not isinstance(item, dict):
            continue
        formatted = _format_text_item(item)
        if not formatted:
            continue
        grouped[_extract_page_no(item)].append(formatted)

    for table in doc_dict.get("tables") or []:
        if not isinstance(table, dict):
            continue
        md_table = _format_table_markdown(table)
        if md_table:
            grouped[_extract_page_no(table)].append(md_table)

    pictures = [p for p in (doc_dict.get("pictures") or []) if isinstance(p, dict)]
    for picture in pictures:
        descriptions = [
            str(ann.get("text") or "").strip()
            for ann in (picture.get("annotations") or [])
            if isinstance(ann, dict) and ann.get("kind") == "description" and str(ann.get("text") or "").strip()
        ]
        if descriptions:
            grouped[_extract_page_no(picture)].append("\n".join(descriptions))

    if not grouped and pictures:
        grouped[_extract_page_no(pictures[0])].append(IMAGE_PLACEHOLDER)

    pages: list[ExtractedPage] = []
    ordered_keys = sorted(grouped.keys(), key=lambda key: (key is None, key or 0))
    for page_no in ordered_keys:
        joined = normalize_cjk_radicals("\n\n".join(grouped[page_no]))
        if joined.strip():
            pages.append(ExtractedPage(page_no=page_no, text=joined))
    return pages


class DoclingServeClient:
    """Synchronous HTTP client for ``docling-serve`` ``POST /v1/convert/file``."""

    def __init__(self, config: DoclingConfig, client: httpx.Client | None = None) -> None:
        self._config = config
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=config.timeout)

    @property
    def parser_key(self) -> str:
        return self._config.parser_key

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> DoclingServeClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def health(self) -> bool:
        """Return True when ``docling-serve`` answers HTTP 200 on ``/health``."""
        try:
            resp = self._client.get(f"{self._config.url.rstrip('/')}/health", timeout=5.0)
        except httpx.HTTPError:
            return False
        return resp.status_code == 200

    def convert_bytes(self, filename: str, content: bytes) -> DoclingConversionResult:
        """Convert ``content`` via ``docling-serve`` and return normalized page blocks."""
        endpoint = f"{self._config.url.rstrip('/')}/v1/convert/file"
        data: dict[str, Any] = {
            "to_formats": ["json", "md"],
            "image_export_mode": "placeholder",
            "do_ocr": str(self._config.ocr).lower(),
            "ocr_engine": "easyocr",
            "do_table_structure": str(self._config.table_structure).lower(),
        }
        if self._config.ocr:
            data["ocr_lang"] = resolve_easyocr_languages(self._config.ocr_languages)

        try:
            response = self._client.post(
                endpoint,
                files={"files": (filename, content)},
                data=data,
            )
        except httpx.HTTPError as exc:
            raise DoclingServiceUnavailableError(
                f"docling-serve request failed ({type(exc).__name__}); ensure docling-serve is running at {self._config.url}"
            ) from exc

        if response.status_code >= 500:
            raise DoclingServiceUnavailableError(f"docling-serve returned HTTP {response.status_code}")

        if response.status_code >= 400:
            if filename.lower().endswith(".pdf") and is_encrypted_pdf(content):
                raise RejectedInput(PASSWORD_PROTECTED_PDF_DETAIL)
            raise DoclingConversionError(f"docling-serve rejected {filename!r} with HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise DoclingConversionError("docling-serve returned invalid JSON") from exc

        if not isinstance(payload, dict):
            raise DoclingConversionError("docling-serve response must be a JSON object")

        if payload.get("status") == "failure" or payload.get("errors"):
            detail = _format_docling_errors(payload)
            if "could not load document" in detail.lower() and is_encrypted_pdf(content):
                raise RejectedInput(PASSWORD_PROTECTED_PDF_DETAIL)
            raise DoclingConversionError(f"Docling conversion failed: {detail}")

        document = payload.get("document")
        if not isinstance(document, dict):
            raise DoclingConversionError("docling-serve response missing 'document' object")

        raw_pages: list[ExtractedPage] = []
        json_content = document.get("json_content")
        mimetype: str | None = None
        if isinstance(json_content, dict):
            origin = json_content.get("origin")
            if isinstance(origin, dict) and origin.get("mimetype"):
                mimetype = str(origin["mimetype"])
            raw_pages = extract_pages_from_docling_json(json_content)

        if not raw_pages:
            md_content = document.get("md_content")
            if isinstance(md_content, str) and md_content.strip():
                raw_pages = [ExtractedPage(page_no=None, text=normalize_cjk_radicals(md_content))]

        normalized_pages: list[ExtractedPage] = []
        for page in raw_pages:
            try:
                norm_text = normalize_text(page.text)
            except RejectedInput:
                continue
            normalized_pages.append(ExtractedPage(page_no=page.page_no, text=norm_text))

        if not normalized_pages:
            raise RejectedInput("no readable text")

        full_text = "\n\n".join(p.text for p in normalized_pages)
        return DoclingConversionResult(
            pages=tuple(normalized_pages),
            full_text=full_text,
            parser_key=self._config.parser_key,
            mimetype=mimetype,
        )
