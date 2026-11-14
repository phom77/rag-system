from __future__ import annotations

import unicodedata

import pytest

from rag.ids import revision_id
from rag.normalize import RejectedInput, normalize_bytes, read_limited

VIETNAMESE = "Tiếng Việt có dấu: người, được, hướng dẫn."


def test_nfc_and_nfd_vietnamese_share_a_revision():
    nfc = unicodedata.normalize("NFC", VIETNAMESE).encode("utf-8")
    nfd = unicodedata.normalize("NFD", VIETNAMESE).encode("utf-8")
    assert nfc != nfd

    assert normalize_bytes(nfc) == normalize_bytes(nfd)
    assert revision_id(normalize_bytes(nfc)) == revision_id(normalize_bytes(nfd))


def test_line_endings_do_not_change_the_revision():
    lf = "# Title\nline one\nline two\n".encode()
    crlf = lf.replace(b"\n", b"\r\n")
    assert revision_id(normalize_bytes(lf)) == revision_id(normalize_bytes(crlf))


def test_bom_and_control_characters_are_removed():
    data = "\ufeff# T\x00itle\x07\n\tindented\n".encode()
    assert normalize_bytes(data) == "# Title\n\tindented\n"


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"\xff\xfe broken", "invalid UTF-8 at byte 0"),
        (b"", "no readable text"),
        (b"  \n\t\r\n ", "no readable text"),
    ],
)
def test_invalid_input_is_rejected_with_reason(data, reason):
    with pytest.raises(RejectedInput, match=reason):
        normalize_bytes(data)


def test_oversized_file_is_rejected_before_reading(write):
    path = write("big.md", "x" * 101)
    with pytest.raises(RejectedInput, match="exceeds size limit"):
        read_limited(path, max_bytes=100)
    assert read_limited(path, max_bytes=101) == b"x" * 101
