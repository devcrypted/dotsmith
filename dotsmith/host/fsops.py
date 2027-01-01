"""Filesystem primitives shared by tasks: backups, links, managed blocks."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

_START, _END = ">>> dotfiles >>>", "<<< dotfiles <<<"
BLOCK_START = f"# {_START}"
BLOCK_END = f"# {_END}"


def backup(path: Path, home: Path, backup_dir: Path) -> Path:
    """Move ``path`` (file, dir or symlink) into ``backup_dir``, mirroring its place in home."""
    rel = path.relative_to(home) if path.is_relative_to(home) else path.relative_to(path.anchor)
    dest = backup_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(path, dest)
    return dest


def ensure_real_dir(directory: Path, home: Path, backup_dir: Path) -> None:
    """Make every component of ``directory`` below ``home`` a real directory.

    A symlinked or non-directory component is backed up first; otherwise new files
    would land wherever that symlink points (for example inside this repo).
    """
    current = home
    for part in directory.relative_to(home).parts:
        current = current / part
        if current.is_symlink() or (current.exists() and not current.is_dir()):
            backup(current, home, backup_dir)
        current.mkdir(exist_ok=True)


def link_target(path: Path) -> Path | None:
    """Absolute, normalised destination of symlink ``path``, or None if it isn't one."""
    if not path.is_symlink():
        return None
    return Path(os.path.normpath(path.parent / path.readlink()))


def write_if_changed(path: Path, content: str) -> bool:
    """Write ``content`` unless the file already holds exactly that. Returns True on write."""
    if path.is_file() and not path.is_symlink() and path.read_text() == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(content)
    tmp.replace(path)
    return True


def _marks(comment: str) -> tuple[str, str]:
    close = " -->" if comment == "<!--" else ""  # Markdown
    return f"{comment} {_START}{close}", f"{comment} {_END}{close}"


def _find_block(text: str, comment: str) -> re.Match[str] | None:
    start, end = map(re.escape, _marks(comment))
    return re.search(rf"^{start}\n.*?^{end}\n?", text, re.M | re.S)


def upsert_block(text: str, body: str, *, comment: str = "#", first: bool = False) -> str:
    """Insert or replace the dotfiles-managed block in ``text``; everything else is kept.
    ``comment`` starts a comment in that file's language; ``first`` puts a new block at the top."""
    start, end = _marks(comment)
    block = f"{start}\n{body.rstrip()}\n{end}\n"
    if found := _find_block(text, comment):
        return text[: found.start()] + block + text[found.end() :]
    if first:
        return f"{block}\n{text}" if text else block
    if text and not text.endswith("\n"):
        text += "\n"
    return f"{text}\n{block}" if text else block


def remove_block(text: str, *, comment: str = "#") -> str:
    """Take the managed block out again, with the empty line `upsert_block` put beside it."""
    found = _find_block(text, comment)
    if found is None:
        return text
    before, after = text[: found.start()], text[found.end() :]
    if before.endswith("\n\n"):
        before = before[:-1]
    elif not before:
        after = after.removeprefix("\n")
    return before + after


def display(path: Path, home: Path) -> str:
    """``~/``-relative path for messages."""
    return f"~/{path.relative_to(home)}" if path.is_relative_to(home) else str(path)
