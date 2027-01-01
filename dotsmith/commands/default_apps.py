"""The default apps the user chose after dotsmith set its own (spec 0038).

`dotsmith save` writes them to ``omarchy.defaults`` in the user's repo, which wins over dotsmith's, so the
`defaults` task sets them on a new install. An app can make itself the default, so none is kept without a yes.
"""

from __future__ import annotations

from collections.abc import Callable

import yaml

from dotsmith.core.state import fingerprint
from dotsmith.host import layout
from dotsmith.tasks import defaults
from dotsmith.tasks.base import Context, active
from dotsmith.tasks.captured import DECLINED, Item

from .software import write_yaml

PREFIX = "default "


def unsaved(ctx: Context, *, declined: bool = True) -> list[Item]:
    """Those that changed here since dotsmith set them; with ``declined=False``, only those that the user
    was not asked about yet."""
    if not active(defaults.Defaults(), ctx):
        return []
    said_no = ctx.state.get(DECLINED, {})
    changed = defaults.changed(ctx).items()
    found = [Item(PREFIX + kind, new, old, by_name=True) for kind, (old, new) in changed]
    return [i for i in found if declined or said_no.get(i.name) != fingerprint(i.here)]


def take(ctx: Context, some: list[Item]) -> Callable[[], None]:
    """Write ``some`` to the user's repo. Returns what undoes it."""
    path = layout.user_family_config(ctx.repo, ctx.facts.family)
    before = path.read_bytes() if path.exists() else None
    done = ctx.state.get(defaults.DONE, {})
    chosen = {i.name.removeprefix(PREFIX): i.here for i in some}
    if chosen:
        data = (yaml.safe_load(before) if before else None) or {}
        omarchy = data.get("omarchy") or {}
        data["omarchy"] = {**omarchy, "defaults": {**(omarchy.get("defaults") or {}), **chosen}}
        write_yaml(path, data)
        ctx.state.put(defaults.DONE, {**done, **chosen})

    def undo() -> None:
        if not chosen:
            return
        ctx.state.put(defaults.DONE, done)
        if before is None:
            path.unlink()
        else:
            path.write_bytes(before)

    return undo
