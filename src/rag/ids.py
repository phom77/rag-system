"""Stable identifiers for corpora, documents, revisions, and passages."""

from __future__ import annotations

import hashlib

_ID_LENGTH = 32


def _digest(*parts: str) -> str:
    joined = "\0".join(parts).encode("utf-8")
    return hashlib.sha256(joined).hexdigest()[:_ID_LENGTH]


def corpus_id(root_path: str) -> str:
    """Identify a corpus by the resolved absolute path of its root directory."""
    return _digest("corpus", root_path)


def doc_id(corpus: str, source_path: str) -> str:
    """Identify a document by its corpus and relative POSIX path."""
    return _digest("doc", corpus, source_path)


def revision_id(normalized_text: str) -> str:
    """Identify a revision by the hash of its normalized text."""
    return _digest("revision", normalized_text)


def config_id(settings_json: str) -> str:
    """Identify a chunking configuration by its canonical JSON."""
    return _digest("config", settings_json)


def chunk_id(document: str, revision: str, config: str, ordinal: int) -> str:
    """Identify a passage by its document, revision, configuration, and position."""
    return _digest("chunk", document, revision, config, str(ordinal))
