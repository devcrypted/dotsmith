"""What Omarchy's menus write, kept in the user's repo and put back (spec 0036).

The menus change files in ~/.config that Omarchy owns, so those are copied, never linked:
`dotsmith save` copies them to omarchy/captured/ in the user's repo, and this task copies them back.
For each one the state remembers what this machine and the repo last agreed on, which tells a newer
change here from a newer one in the repo. Nothing is overwritten when both changed, unless the user says so.
"""

from __future__ import annotations

import difflib
import os
from collections.abc import Callable
from dataclasses import dataclass
from fnmatch import fnmatch
from functools import partial
from pathlib import Path

import yaml

from dotsmith.core.state import fingerprint
from dotsmith.host import layout
from dotsmith.host.fsops import backup, remove_block, upsert_block, write_if_changed
from dotsmith.host.system import output, run

from .base import Change, Context, Task
from .links import overlays, shipped

NAMES = "names.yaml"  # what is kept by name, such as the theme
AGREED, KEPT, DECLINED = "captured", "captured_kept", "captured_declined"  # in the state
COMMENTS = ("#", "--")
MAX_BYTES = 1_000_000


@dataclass(frozen=True)
class Item:
    name: str  # a path below $HOME, or what is kept by name ("theme")
    here: str | None  # without dotsmith's block
    saved: str | None
    default: str | None = None  # Omarchy's own, when it is known
    by_name: bool = False


class Captured(Task):
    name = "captured"
    summary = "Omarchy: put back the menu changes that `dotsmith save` kept"

    def enabled(self, ctx: Context) -> bool:
        return ctx.facts.family == "omarchy" and bool(
            ctx.config.omarchy.capture.files or ctx.config.omarchy.capture.names
        )

    def plan(self, ctx: Context) -> list[Change]:
        changes = []
        for item in items(ctx):
            what = _verdict(ctx, item)
            if item.by_name and what in ("restore", "ask") and not os.environ.get("WAYLAND_DISPLAY"):
                ctx.note(f"The {item.name} you saved is set when dotsmith runs in a terminal on the desktop.")
            elif what == "restore":
                summary = f"set the {item.name} to {item.saved}" if item.by_name else f"restore {_show(item)}"
                changes.append(Change(f"{summary} (from your repo)", partial(_restore, ctx, item)))
            elif what == "ask" and ctx.ask:
                changes.append(
                    Change(f"ask about {_show(item)}: here and in your repo differ", partial(_ask, ctx, item))
                )
            elif what == "ask":
                ctx.note(
                    f"{_show(item)} here differs from the one in your repo, so it is left alone. "
                    "Run `dots apply` in a terminal to choose, or `dots save` to keep this one."
                )
        return changes

    def commit(self, ctx: Context) -> None:
        """Remember what this machine and the repo agree on, and the theme a new machine started with."""
        agreed = dict(ctx.state.get(AGREED, {}))
        for item in items(ctx):
            first_look = item.by_name and item.saved is None and item.name not in agreed
            if item.here is not None and (item.here == item.saved or first_look):
                agreed[item.name] = fingerprint(item.here)
        if agreed != ctx.state.get(AGREED, {}):
            ctx.state.put(AGREED, agreed)


def items(ctx: Context) -> list[Item]:
    if ctx.facts.family != "omarchy":
        return []
    capture, kept = ctx.config.omarchy.capture, layout.user_captured(ctx.repo)
    names: dict[str, None] = {}
    for pattern in capture.files:
        for root in (ctx.home, kept):
            names.update((str(p.relative_to(root)), None) for p in sorted(root.glob(pattern)) if p.is_file())
    found = []
    for name in names:
        path = ctx.home / name
        if path.is_symlink() or any(fnmatch(name, pattern) for pattern in capture.skip):
            continue  # dotsmith's own link, or an app's file
        try:
            here, saved = _read(path), _read(kept / name)
            theirs = shipped(ctx, path)
            found.append(Item(name, here, saved, _read(theirs) if theirs else None))
        except (UnicodeDecodeError, ValueError):
            continue  # not a settings file
    saved_names = _names(ctx)
    for name, how in capture.names.items():
        now = output(list(how.get)).strip()
        if now and now != "Unknown":
            found.append(Item(name, now, saved_names.get(name), by_name=True))
    return found


def unsaved(ctx: Context, *, declined: bool = True) -> list[Item]:
    """The changes made here that the repo does not have; with ``declined=False``, only those that the
    user was not asked about yet."""
    found = [i for i in items(ctx) if _verdict(ctx, i) in ("unsaved", "ask") and i.here is not None]
    said_no = ctx.state.get(DECLINED, {})
    return [i for i in found if declined or said_no.get(i.name) != fingerprint(i.here)]


def decline(ctx: Context, some: list[Item]) -> None:
    ctx.state.put(DECLINED, {**ctx.state.get(DECLINED, {}), **{i.name: fingerprint(i.here) for i in some}})


def take(ctx: Context, some: list[Item]) -> Callable[[], None]:
    """Copy ``some`` into the user's repo. Returns what undoes it, for when the secret check says no."""
    kept = layout.user_captured(ctx.repo)
    write = {kept / i.name: i.here or "" for i in some if not i.by_name}
    if names := {i.name: i.here for i in some if i.by_name}:
        write[kept / NAMES] = yaml.safe_dump({**_names(ctx), **names}, allow_unicode=True)
    before = {path: path.read_bytes() if path.exists() else None for path in write}
    agreed = ctx.state.get(AGREED, {})
    for path, text in write.items():
        write_if_changed(path, text)
    ctx.state.put(AGREED, {**agreed, **{i.name: fingerprint(i.here) for i in some}})

    def undo() -> None:
        ctx.state.put(AGREED, agreed)
        for path, old in before.items():
            if old is None:
                path.unlink()
            else:
                path.write_bytes(old)

    return undo


def difference(item: Item) -> str:
    """What changes when ``item`` is saved: from the one in the repo, or Omarchy's, to the one here."""
    if item.by_name:
        return f"  {item.name}: {item.saved or '(not saved yet)'} -> {item.here}"
    old, label = (item.saved, "in your repo") if item.saved is not None else (item.default, "Omarchy's")
    lines = difflib.unified_diff(
        (old or "").splitlines(), (item.here or "").splitlines(), label, "on this machine", lineterm="", n=1
    )
    return "\n".join(f"  {line}" for line in lines)


def _verdict(ctx: Context, item: Item) -> str:
    """same | restore (the repo's is newer) | unsaved (the one here is) | ask."""
    here, saved, agreed = item.here, item.saved, ctx.state.get(AGREED, {}).get(item.name)
    if here == saved:
        return "same"
    if saved is None:
        if item.by_name:
            return "unsaved" if agreed and agreed != fingerprint(here) else "same"
        return "same" if here == item.default else "unsaved"
    untouched = here is None or here == item.default
    if not agreed and item.name in ctx.config.omarchy.capture.ask:
        found = "ask"  # e.g. the screens of another machine
    elif untouched or agreed == fingerprint(here) or (item.by_name and not agreed):
        found = "restore"
    elif agreed == fingerprint(saved):
        found = "unsaved"
    else:
        found = "ask"
    if found == "ask" and ctx.state.get(KEPT, {}).get(item.name) == _both(item):
        return "same" if untouched else "unsaved"
    return found


def _both(item: Item) -> str:
    return fingerprint([item.here, item.saved])


def _show(item: Item) -> str:
    return f"the {item.name}" if item.by_name else f"~/{item.name}"


def _read(path: Path) -> str | None:
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path} is too large for a settings file")
    text = path.read_text()
    for comment in COMMENTS:
        text = remove_block(text, comment=comment)
    return text


def _names(ctx: Context) -> dict[str, str]:
    path = layout.user_captured(ctx.repo) / NAMES
    data = yaml.safe_load(path.read_text()) if path.is_file() else None
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def _restore(ctx: Context, item: Item) -> None:
    saved = item.saved or ""
    if item.by_name:
        run([*ctx.config.omarchy.capture.names[item.name].set, saved])
        return
    path = ctx.home / item.name
    if path.is_file() and path.read_text() != item.here:  # it holds our block: keep that
        for overlay in overlays(ctx).values():
            if overlay.into == item.name:
                saved = upsert_block(saved, overlay.block, comment=overlay.comment, first=overlay.first)
                break
        else:
            saved = _with_old_block(path.read_text(), item.here or "", saved)
    write_if_changed(path, saved)


def _with_old_block(text: str, bare: str, saved: str) -> str:
    """``saved`` with the block that ``text`` has at its end."""
    return saved + text.removeprefix(bare) if text.startswith(bare) else saved


def _ask(ctx: Context, item: Item) -> None:
    if item.by_name:
        print(f"\n  {item.name}: {item.here} here, {item.saved} in your repo")
    else:
        print(f"\n{difference(item)}")
    if ctx.ask and ctx.ask(f"Replace {_show(item)} on this machine with the one in your repo?"):
        path = ctx.home / item.name
        block_kept = path.read_text() if path.is_file() else ""
        if not item.by_name and path.exists():
            backup(path, ctx.home, ctx.backup_dir)
            ctx.note(f"Replaced files were backed up under {ctx.show(ctx.backup_dir)}")
            write_if_changed(path, block_kept)
        _restore(ctx, item)
    else:
        ctx.state.put(KEPT, {**ctx.state.get(KEPT, {}), item.name: _both(item)})
