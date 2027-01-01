"""Omarchy's preinstalled extras, removed once (spec 0034).

Every item is remembered as soon as it is gone: what the user installs or adds later is theirs.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from dotsmith.host.system import run

from .base import Change, Context, Task

DONE = "omarchy_removed"
WEB_APP = "web app "  # in DONE, before a web app's name
LAUNCHERS = ".local/share/applications"


class Debloat(Task):
    name = "debloat"
    summary = "Omarchy: remove the preinstalled apps in `omarchy.remove`, each once"

    def enabled(self, ctx: Context) -> bool:
        remove = ctx.config.omarchy.remove
        return ctx.facts.family == "omarchy" and bool(remove.packages or remove.web_apps)

    def plan(self, ctx: Context) -> list[Change]:
        remove, done = ctx.config.omarchy.remove, set(ctx.state.get(DONE, []))
        changes = []
        wanted = set(ctx.config.packages)
        present = ctx.pm.installed([p for p in remove.packages if p not in done and p not in wanted])
        if packages := [p for p in remove.packages if p in present]:
            summary = f"remove {len(packages)} preinstalled package(s): {' '.join(packages)}"
            changes.append(Change(summary, _then(ctx, packages, partial(ctx.pm.remove, packages))))
        file = ctx.home / remove.kept.removeprefix("~/")
        kept = file.read_text().splitlines() if remove.kept and file.is_file() else []
        if names := [
            name
            for name in remove.web_apps
            if WEB_APP + name not in done
            and name not in kept
            and (ctx.home / LAUNCHERS / f"{name}.desktop").is_file()
        ]:
            summary = f"remove {len(names)} preinstalled web app(s): {', '.join(names)}"
            items = [WEB_APP + name for name in names]
            changes.append(Change(summary, _then(ctx, items, partial(_remove_web_apps, names))))
        return changes

    def commit(self, ctx: Context) -> None:
        # What was never there counts as gone too, so a package the user adds later stays.
        remove = ctx.config.omarchy.remove
        _remember(ctx, [*remove.packages, *(WEB_APP + name for name in remove.web_apps)])


def _remove_web_apps(names: list[str]) -> None:
    for name in names:  # without a notification for each
        run(["env", "OMARCHY_REMOVE_NOTIFY=false", "omarchy", "webapp", "remove", name])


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
