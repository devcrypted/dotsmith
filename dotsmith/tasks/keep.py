"""Omarchy's update removes packages nobody asked for; say that these were asked for (spec 0034).

`packages` installs what is missing. But a package that first came as a dependency, or that Omarchy
shipped and later drops, stays marked as a leftover, because installing it again changes nothing.
"""

from __future__ import annotations

from functools import partial

from .base import Change, Context, Task


class Keep(Task):
    name = "keep"
    summary = "Omarchy: mark the packages your config installs as wanted"

    def enabled(self, ctx: Context) -> bool:
        return ctx.facts.family == "omarchy"

    def plan(self, ctx: Context) -> list[Change]:
        aur = [package for app in ctx.config.apps.values() for package in app.aur]
        loose = ctx.pm.leftovers([*ctx.config.packages, *aur])
        if not loose:
            return []
        summary = f"keep {len(loose)} package(s) through Omarchy's updates: {' '.join(loose)}"
        return [Change(summary, partial(ctx.pm.mark_wanted, loose))]
