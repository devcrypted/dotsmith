"""The sway tiling window manager (spec 0016).

The task owns the decision: it is enabled on a desktop whose profile chose `wm: sway`, and it
asks the `packages` task for sway's packages (names in config.yaml `sway.packages`). The
config files come from the `sway` module in home/, which `resolve()` adds under the same
condition and the `links` task symlinks. It changes nothing itself.
"""

from __future__ import annotations

from collections.abc import Iterable

from dotsmith.core.config import Package

from .base import Change, Context, Task


class Sway(Task):
    name = "sway"
    summary = "Sway tiling window manager: its packages (bar, launcher, lock, notifications) and config"

    def enabled(self, ctx: Context) -> bool:
        return ctx.config.sway.enabled and not ctx.facts.wsl

    def packages(self, ctx: Context) -> Iterable[Package]:
        return ctx.config.sway.packages

    def plan(self, ctx: Context) -> list[Change]:
        return []  # packages and links are installed by the tasks that own them
