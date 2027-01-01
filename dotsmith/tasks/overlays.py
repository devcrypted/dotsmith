"""One managed block in each Omarchy file that has to load dotsmith's own (spec 0035).

Omarchy's commands copy its defaults over the files in ~/.config. So those files stay Omarchy's, except
for a block that loads ours; when a copy removes it, the next run or Omarchy's update hook puts it back.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from dotsmith.core.config import Overlay
from dotsmith.host.fsops import remove_block, upsert_block, write_if_changed

from .base import Change, Context, Task
from .links import desired_links, overlays


class Overlays(Task):
    name = "overlays"
    summary = "Omarchy: add one marked block to its config files that loads your own"

    def enabled(self, ctx: Context) -> bool:
        return any(o.into for o in overlays(ctx).values())

    def plan(self, ctx: Context) -> list[Change]:
        links = desired_links(ctx)
        found = (_change(ctx, o, links) for o in overlays(ctx).values() if o.into)
        return [change for change in found if change]


def own_file(ctx: Context, overlay: Overlay) -> Path | None:
    """The file of ours that ``overlay`` loads."""
    place = overlay.needs or next(filter(None, overlay.files.values()), "")
    return ctx.home / place if place else None


def _change(ctx: Context, overlay: Overlay, links: dict[Path, Path]) -> Change | None:
    path = ctx.home / overlay.into
    wanted = own_file(ctx, overlay) in links
    if path.is_symlink():
        if wanted:
            ctx.note(f"{ctx.show(path)} is a link, so it is left alone and your own settings are not loaded")
        return None
    if not path.is_file() and not overlay.create:
        if wanted:
            ctx.note(f"{ctx.show(path)} is gone or renamed by Omarchy, so your own settings are not loaded")
        return None
    if not path.exists() and not wanted:
        return None
    current = path.read_text() if path.exists() else ""
    if wanted:
        text = upsert_block(current, overlay.block, comment=overlay.comment, first=overlay.first)
        summary = f"add the block that loads your settings to {ctx.show(path)}"
    else:
        text = remove_block(current, comment=overlay.comment)
        summary = f"remove the dotfiles block from {ctx.show(path)}"
    return None if text == current else Change(summary, partial(write_if_changed, path, text))
