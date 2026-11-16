from __future__ import annotations

import os

from rag.discovery import discover


def test_selects_supported_documents_and_excludes_images_by_default(write):
    write("a.md", "# A\n")
    write("sub/b.MARKDOWN", "# B\n")
    write("sub/deeper/notes.txt", "plain text")
    write("docs/manual.pdf", b"%PDF-1.4")
    write("docs/spec.docx", b"PK\x03\x04")
    write("docs/page.html", "<html></html>")
    write("image.png", b"\x89PNG")
    write("program.exe", b"MZ")

    result = discover(write.root)

    assert [result.relative(p) for p in result.files] == [
        "a.md",
        "docs/manual.pdf",
        "docs/page.html",
        "docs/spec.docx",
        "sub/b.MARKDOWN",
        "sub/deeper/notes.txt",
    ]
    assert result.skipped == []
    assert result.complete

    with_images = discover(write.root, include_images=True)
    assert "image.png" in [with_images.relative(p) for p in with_images.files]
    assert "program.exe" not in [with_images.relative(p) for p in with_images.files]


def test_skips_hidden_entries_and_symlinks(write):
    target = write("real.md", "# Real\n")
    write(".hidden.md", "# Hidden file\n")
    write(".git/inside.md", "# Hidden dir\n")
    os.symlink(target, write.root / "link.md")
    os.symlink(write.root / ".git", write.root / "linked-dir")

    result = discover(write.root)

    assert [result.relative(p) for p in result.files] == ["real.md"]
    assert result.skipped == [("link.md", "symbolic link"), ("linked-dir", "symbolic link")]


def test_order_is_deterministic(write):
    for name in ["z.md", "m/a.md", "b.md", "m/0.md"]:
        write(name, "# x\n")

    first = [p.name for p in discover(write.root).files]
    second = [p.name for p in discover(write.root).files]

    assert first == second
    assert [discover(write.root).relative(p) for p in discover(write.root).files] == [
        "b.md",
        "m/0.md",
        "m/a.md",
        "z.md",
    ]
