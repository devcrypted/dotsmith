"""Omarchy's default agent, browser, terminal and editor (spec 0034), each value set once: a later
choice in Omarchy's menu stays."""

from __future__ import annotations

import os
import shutil
from functools import partial

from dotsmith.host.system import output, run

from .base import Change, Context, Task

DONE = "omarchy_defaults"
# `default agent NAME` also opens the agent; --select only chooses it.
EXTRA = {"agent": ["--select"]}


class Defaults(Task):
    name = "defaults"
    summary = "Omarchy: set the default agent, browser, terminal and editor in `omarchy.defaults`"

    def enabled(self, ctx: Context) -> bool:
        return ctx.facts.family == "omarchy" and bool(ctx.config.omarchy.defaults)

    def plan(self, ctx: Context) -> list[Change]:
        pending = _pending(ctx)
        if pending and not os.environ.get("WAYLAND_DISPLAY"):
            # Omarchy's commands answer with desktop notifications and windows.
            ctx.note("The default apps are set when dotsmith runs in a terminal on the desktop.")
            return []
        return [
            Change(f"set the default {kind} to {value}", partial(_set, ctx, kind, value))
            for kind, value in pending.items()
            if _current(kind) != value
        ]

    def commit(self, ctx: Context) -> None:
        for kind, value in _pending(ctx).items():
            if os.environ.get("WAYLAND_DISPLAY") and _current(kind) == value:
                _remember(ctx, kind, value)


def changed(ctx: Context) -> dict[str, tuple[str, str]]:
    """kind -> (the one dotsmith set, the one now), for those changed since. Omarchy answers with a desktop
    file for an app it has no name for; its command could not set that again."""
    done, found = ctx.state.get(DONE, {}), {}
    for kind, wanted in ctx.config.omarchy.defaults.items():
        old = done.get(kind)
        now = _current(kind) if old else ""
        if now not in ("", old, wanted) and not now.endswith(".desktop"):
            found[kind] = (old, now)
    return found


def _pending(ctx: Context) -> dict[str, str]:
    done = ctx.state.get(DONE, {})
    return {k: v for k, v in ctx.config.omarchy.defaults.items() if done.get(k) != v}


def _current(kind: str) -> str:
    return output(["omarchy", "default", kind]).strip()


def _set(ctx: Context, kind: str, value: str) -> None:
    if (
        shutil.which(ctx.config.omarchy.programs.get(value, value)) is None
    ):  # Omarchy would open a window to install it
        ctx.note(f"The default {kind} was not set: {value} is not installed.")
        return
    run(["omarchy", "default", kind, *EXTRA.get(kind, []), value])
    _remember(ctx, kind, value)


def _remember(ctx: Context, kind: str, value: str) -> None:
    ctx.state.put(DONE, {**ctx.state.get(DONE, {}), kind: value})
