from __future__ import annotations

import os

from rag.discovery import discover


def test_selects_nested_markdown_only(write):
    write("a.md", "# A\n")
    write("sub/b.MARKDOWN", "# B\n")
    write("sub/deeper/c.md", "# C\n")
    write("notes.txt", "not markdown")
    write("image.png", b"\x89PNG")

    result = discover(write.root)

    assert [result.relative(p) for p in result.files] == ["a.md", "sub/b.MARKDOWN", "sub/deeper/c.md"]
    assert result.skipped == []
    assert result.complete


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
        "b.md", "m/0.md", "m/a.md", "z.md",
    ]
