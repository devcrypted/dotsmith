"""``dotsmith after-update``: what Omarchy's post-update hook runs (spec 0035).

It repairs files in $HOME only, asks nothing, and never makes the update fail: a problem is a line of
text. Packages need a password, so missing ones are only named.
"""

from __future__ import annotations

from dotsmith.host.system import CommandError
from dotsmith.tasks.base import Change, Context, active
from dotsmith.tasks.links import Links
from dotsmith.tasks.overlays import Overlays
from dotsmith.tasks.packages import wanted
from dotsmith.tasks.shellenv import ShellEnv
from dotsmith.tasks.shells import Shells, rc_changes


def run(ctx: Context) -> list[str]:
    """Repair, and return what to tell the user."""
    if ctx.facts.family != "omarchy":
        return ["nothing to do: this is for Omarchy's updates"]
    lines: list[str] = []
    known = list(ctx.notes)  # about the config, not about this update
    for change in _changes(ctx):
        try:
            change.apply()
            lines.append(change.summary)
        except (OSError, CommandError) as exc:
            lines.append(f"could not {change.summary}: {exc}")
    if active(Links(), ctx):
        Links().commit(ctx)
    if missing := ctx.pm.missing(wanted(ctx)):
        lines.append(f"not installed any more: {', '.join(missing)}. Run `dots apply` to install them.")
    return [*lines, *(n for n in ctx.notes if n not in known)]


def _changes(ctx: Context) -> list[Change]:
    found: list[Change] = []
    for task in (Links(), Overlays(), ShellEnv()):
        if active(task, ctx):
            found += task.plan(ctx)
    return found + (rc_changes(ctx) if active(Shells(), ctx) else [])
