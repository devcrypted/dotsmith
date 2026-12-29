"""Where things live (specs 0011, 0019). Standard library only: the PyPI launcher uses it first.

Three places, never mixed. The user's repo (`~/.dotfiles`) holds what they want on every machine.
dotsmith itself is in `~/.local/share/dotsmith` (spec 0024), which nobody edits.
The local folder, `~/.config/dotsmith/`, holds only what must stay off git: `profile.yaml` (your git
identity and answers), `config.local.yaml`, `source.yaml` (which fork this machine uses), `presets/`
(private ones), `state/`, `backups/` and the generated `shell/` snippets.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
from pathlib import Path

ALLOWED = ("profile.yaml", "config.local.yaml", "source.yaml", "presets", "state", "backups", "shell")
# https, git@host:path (ssh) or file:// (a local mirror, used by the tests); never ext:: or an option.
URL_OK = re.compile(r"^(https://[^\s/]+/\S+|git@[A-Za-z0-9.-]+:\S+|file:///\S+)$")
SOURCE_HEADER = "# Which dotfiles repo this machine uses (spec 0019). Never in git; no secrets here.\n"
# What the old folder held that is still meaningful; the generated snippets are rebuilt by `apply`.
MOVED = ("profile.yaml", "config.local.yaml", "presets")


def machine_dir() -> Path:
    """This machine's own files, never in git."""
    for name in ("DOTSMITH_HOME", "DOTFILES_MACHINE_DIR"):
        if os.environ.get(name):
            return Path(os.environ[name])
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "dotsmith"


def state_file() -> Path:
    return machine_dir() / "state" / "state.json"


def shell_dir() -> Path:
    """Generated shell snippets (env, aliases, completion). The rc files in home/ source exactly
    this path, so it does not follow $DOTSMITH_HOME."""
    return Path.home() / ".config" / "dotsmith" / "shell"


def _legacy_config() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "dotfiles"


def _legacy_state() -> Path:
    return Path.home() / ".local" / "state" / "dotfiles"


def migrate() -> list[str]:
    """Move an old install's files into the local folder, once. Never overwrites: a file that
    exists in both places stays where it was and is reported. Returns what happened."""
    out: list[str] = []
    new, old = machine_dir(), _legacy_config()
    if old.is_dir() and old != new:
        for name in MOVED:
            src, dst = old / name, new / name
            if not (src.exists() or src.is_symlink()):
                continue
            if dst.exists() or dst.is_symlink():
                out.append(f"{src} left in place: {dst} already exists")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(src, dst)
            out.append(f"moved {src} to {dst}")
        _drop_if_only_generated(old)
    state = _legacy_state()
    if (state / "state.json").is_file():
        dst = state_file()
        if dst.exists():
            out.append(f"{state / 'state.json'} left in place: {dst} already exists")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(state / "state.json", dst)
            out.append(f"moved {state / 'state.json'} to {dst}")
        _rmdir_quiet(state)
    return out


def _drop_if_only_generated(old: Path) -> None:
    """Remove the old folder once nothing but regenerable snippets is left in it."""
    left = [p for p in old.iterdir() if p.name not in MOVED]
    if any(p.name in MOVED for p in old.iterdir()):
        return
    if all(p.is_file() and re.fullmatch(r"(aliases|env|completion|abbr|mask)\.\w+", p.name) for p in left):
        shutil.rmtree(old, ignore_errors=True)


def _rmdir_quiet(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.rmdir()


def source_file() -> Path:
    return machine_dir() / "source.yaml"


def read_source() -> dict[str, str]:
    """`url` and optional `path` of this machine's fork. A tiny parser: no PyYAML before bootstrap."""
    try:
        text = source_file().read_text()
    except OSError:
        return {}
    found = {}
    for key in ("url", "path"):
        match = re.search(rf"^{key}:\s*(.+?)\s*$", text, re.M)
        if match:
            found[key] = match.group(1).strip("\"'")
    return found


def write_source(url: str, path: str = "") -> None:
    if url and not URL_OK.match(url):
        raise ValueError(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
    target = source_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    body = SOURCE_HEADER + (f'url: "{url}"\n' if url else "") + (f'path: "{path}"\n' if path else "")
    target.write_text(body)


def engine_dir() -> Path:
    """dotsmith's own folder: code and shared config, the same for everyone."""
    if os.environ.get("DOTSMITH_ENGINE"):
        return Path(os.environ["DOTSMITH_ENGINE"])
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "dotsmith"


def repo_dir() -> Path:
    """The user's repo on this machine: $DOTFILES_DIR, else source.yaml's path, else ~/.dotfiles."""
    if os.environ.get("DOTFILES_DIR"):
        return Path(os.environ["DOTFILES_DIR"])
    if read_source().get("path"):
        return Path(read_source()["path"])
    return Path.home() / ".dotfiles"
