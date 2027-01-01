"""Omarchy's preinstalled extras, removed once (spec 0034).

Every item is remembered as soon as it is gone: what the user installs or adds later is theirs, and
"remove all web apps" would otherwise take it away again.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from dotsmith.host.system import run

from .base import Change, Context, Task

DONE = "omarchy_removed"


class Debloat(Task):
    name = "debloat"
    summary = "Omarchy: remove the preinstalled apps in `omarchy.remove`, each once"

    def enabled(self, ctx: Context) -> bool:
        remove = ctx.config.omarchy.remove
        return ctx.facts.family == "omarchy" and bool(remove.packages or remove.run)

    def plan(self, ctx: Context) -> list[Change]:
        remove, done = ctx.config.omarchy.remove, set(ctx.state.get(DONE, []))
        changes = []
        wanted = set(ctx.config.packages)
        present = ctx.pm.installed([p for p in remove.packages if p not in done and p not in wanted])
        if packages := [p for p in remove.packages if p in present]:
            summary = f"remove {len(packages)} preinstalled package(s): {' '.join(packages)}"
            changes.append(Change(summary, _then(ctx, packages, partial(ctx.pm.remove, packages))))
        for what, argv in remove.run.items():
            if what not in done:
                command = [str(ctx.home / a[2:]) if a.startswith("~/") else a for a in argv]
                changes.append(Change(f"remove {what}", _then(ctx, [what], partial(run, command))))
        return changes

    def commit(self, ctx: Context) -> None:
        # What was never there counts as gone too, so a package the user adds later stays.
        remove = ctx.config.omarchy.remove
        _remember(ctx, [*remove.packages, *remove.run])


def _then(ctx: Context, items: list[str], act: Callable[[], object]) -> Callable[[], None]:
    def apply() -> None:
        act()
        if mark := ctx.config.omarchy.remove.mark:
            path = ctx.home / mark.removeprefix("~/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        _remember(ctx, items)

    return apply


def _remember(ctx: Context, items: list[str]) -> None:
    ctx.state.put(DONE, sorted({*ctx.state.get(DONE, []), *items}))
