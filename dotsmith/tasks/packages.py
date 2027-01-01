"""System packages from the distro archive."""

from __future__ import annotations

from dotsmith.core.config import names_for

from .base import Change, Context, Task, active


class Packages(Task):
    name = "packages"
    summary = "Install `packages` plus whatever enabled tasks need, in one package-manager transaction"

    def plan(self, ctx: Context) -> list[Change]:
        missing = ctx.pm.missing(wanted(ctx))
        if not missing:
            return []
        summary = f"install {len(missing)} package(s): {' '.join(missing)}"
        return [Change(summary, lambda: ctx.pm.install(missing))]


def wanted(ctx: Context) -> list[str]:
    from dotsmith.tasks import TASKS

    names = list(ctx.config.packages)  # already resolved to this family's names
    for task in TASKS:
        if active(task, ctx):
            names += names_for(task.packages(ctx), ctx.facts.family)
    return names
