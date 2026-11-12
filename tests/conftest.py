from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_CORPUS = FIXTURES / "sample_corpus"


@pytest.fixture
def write(tmp_path: Path):
    """Write a file under ``tmp_path / 'corpus'`` and return its path."""
    root = tmp_path / "corpus"
    root.mkdir()

    def _write(relative: str, content: str | bytes) -> Path:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8", newline="")
        return path

    _write.root = root
    return _write


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "db" / "rag.sqlite3"
