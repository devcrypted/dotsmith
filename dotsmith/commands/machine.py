"""The machine's half of `dotsmith doctor`, and the weekly reminder (spec 0036)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from dotsmith.core import paths
from dotsmith.core.config import Doctor
from dotsmith.host import layout
from dotsmith.tasks.base import Change, Context, active
from dotsmith.tasks.btrfs import Btrfs
from dotsmith.tasks.captured import unsaved
from dotsmith.tasks.links import Links
from dotsmith.tasks.overlays import Overlays
from dotsmith.tasks.packages import wanted

from . import default_apps
from .software import write_yaml

WEEK = 7 * 24 * 60 * 60
GB = 1024**3
DEPTH = 6  # how deep folders are looked at
_ALIAS = re.compile(r"""^\s*alias (?P<name>[\w.-]+)=(?P<quote>["'])(?P<value>.*)(?P=quote)\s*$""", re.M)


def doctor(ctx: Context, *, ask_password: bool = False) -> dict[str, Any]:
    """{"checks": [{name, ok, fix}], "notes": [...], "large": {folder: GB}}; changes nothing."""
    found: list[tuple[str, bool, str]] = []
    notes: list[str] = []
    pending = _pending(ctx)
    found.append(("your settings are loaded", not pending, f"run `dots apply`: {'; '.join(pending)}"))
    missing = ctx.pm.missing(wanted(ctx))
    found.append(("your packages are installed", not missing, f"run `dots apply`: {', '.join(missing)}"))
    if ctx.facts.family == "omarchy":
        gone = _commands(ctx)
        fix = f"run `dots update`: this dotsmith needs {', '.join(gone)}, which Omarchy no longer has"
        found.append(("Omarchy's commands", not gone, fix))
        new = [i.name for i in [*unsaved(ctx), *default_apps.unsaved(ctx)]]
        found.append(("menu changes are saved", not new, f"run `dots save`: {', '.join(new)}"))
        notes += _alias_clashes(ctx)
    large_folders = _folders(ctx, ask_password)
    if large_folders is None:
        notes.append("Large folders in snapshots were not looked for: that needs your password.")
    else:
        remember_large(large_folders)
        listed = ", ".join(f"{path} ({gb} GB)" for path, gb in large_folders.items())
        fix = f"run `dots doctor` in a terminal to keep them out, or add them to snapshots.exclude: {listed}"
        found.append(("no large folder in snapshots", not large_folders, fix))
    checks = [{"name": n, "ok": ok, "fix": "" if ok else fix} for n, ok, fix in found]
    return {"checks": checks, "notes": notes, "large": large_folders or {}}


def _pending(ctx: Context) -> list[str]:
    return [c.summary for task in (Links(), Overlays()) if active(task, ctx) for c in task.plan(ctx)]


def _commands(ctx: Context) -> list[str]:
    """Omarchy's commands that dotsmith uses and this Omarchy does not have."""
    names = [Path(p).name for p in ctx.config.omarchy.relies_on if p.startswith("bin/")]
    return [name for name in names if shutil.which(name) is None]


def _alias_clashes(ctx: Context) -> list[str]:
    file = Path(ctx.config.omarchy.aliases)
    if not file.is_file():
        return []
    theirs = {m["name"]: m["value"] for m in _ALIAS.finditer(file.read_text())}
    return [
        f"the alias `{name}` is yours ({value}), not Omarchy's ({theirs[name]})"
        for name, value in ctx.config.aliases.items()
        if name in theirs and theirs[name] != value
    ]


# -- large folders in snapshots ---------------------------------------------------------------------


def large(du: str, settings: Doctor) -> dict[str, int]:
    """folder -> GB, from `du`'s output: each folder over the limit, unless one inside it is."""
    sizes: dict[str, int] = {}
    for line in du.splitlines():
        size, _, path = line.partition("\t")
        if size.isdigit() and int(size) >= settings.large_gb * GB and _may_move(path, settings):
            sizes[path] = int(size) // GB
    return {p: gb for p, gb in sizes.items() if not any(q.startswith(f"{p}/") for q in sizes)}


def _may_move(path: str, settings: Doctor) -> bool:
    if path in settings.never:
        return False
    return not any(path == p or path.startswith(f"{p}/") for p in settings.system)


def _folders(ctx: Context, ask_password: bool) -> dict[str, int] | None:
    """Large folders in the root snapshots, or None when nobody gave the password."""
    if not Btrfs().enabled(ctx):
        return {}
    if subprocess.run(["sudo", "-n", "true"], capture_output=True, check=False).returncode != 0:
        if not ask_password:
            return None
        print("Looking for large folders in snapshots needs your password (Ctrl+D skips it).")
        if subprocess.run(["sudo", "-v"], check=False).returncode != 0:
            return None
    # -x: other subvolumes, which snapshots leave out, count as other file systems.
    argv = ["sudo", "-n", "du", "-x", "--block-size=1", f"--max-depth={DEPTH}", "/"]
    return large(subprocess.run(argv, capture_output=True, text=True, check=False).stdout, ctx.config.doctor)


def exclude(ctx: Context, folder: str, *, everywhere: bool) -> Path:
    """Add ``folder`` to `snapshots.exclude`, for all the user's machines or this one. Returns the file."""
    path = layout.user_config(ctx.repo) if everywhere else paths.machine_dir() / "config.local.yaml"
    text = path.read_text() if path.exists() else ""
    data = yaml.safe_load(text) or {}
    entry = {"snapshots": {"exclude": {folder: {}}}}
    if "snapshots" not in data:  # add to the end, so the user's comments stay
        path.parent.mkdir(parents=True, exist_ok=True)
        gap = "" if not text or text.endswith("\n") else "\n"
        path.write_text(text + gap + yaml.safe_dump(entry, sort_keys=False))
        return path
    snapshots = data["snapshots"] = data["snapshots"] or {}
    snapshots["exclude"] = {**(snapshots.get("exclude") or {}), folder: {}}
    write_yaml(path, data)
    return path


def offer(ctx: Context, folders: dict[str, int], yes: Callable[[str], bool]) -> list[Change]:
    """Ask about each folder; returns the changes that move the ones the user said yes to."""
    picked = {}
    for folder, gb in folders.items():
        question = (
            f"Keep {folder} ({gb} GB) out of snapshots? It moves to a place of its own on the disk and "
            "nothing is deleted. Close what uses it first."
        )
        if yes(question):
            where = exclude(ctx, folder, everywhere=yes("On all your machines? No: only this one."))
            print(f"  added to {ctx.show(where)}")
            picked[folder] = None
    return Btrfs().exclude(ctx, list(picked))


# -- the weekly reminder ----------------------------------------------------------------------------


def _reminder_file() -> Path:
    return paths.state_file().with_name("reminder.json")


def _reminder() -> dict[str, Any]:
    try:
        data = json.loads(_reminder_file().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _remember(**values: Any) -> None:
    path = _reminder_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**_reminder(), **values}) + "\n")


def remember_large(folders: dict[str, int]) -> None:
    _remember(large=folders)


def reminder(ctx: Context, *, now: float | None = None) -> list[str]:
    """One or two lines, at most once a week. Cheap: folders are those the last `doctor` found."""
    now, known = time.time() if now is None else now, _reminder()
    if not ctx.config.reminders or 0 <= now - float(known.get("at", -WEEK - 1)) < WEEK:
        return []
    lines = []
    if count := len(unsaved(ctx, declined=False) + default_apps.unsaved(ctx, declined=False)):
        what = "menu change is" if count == 1 else "menu changes are"
        lines.append(f"{count} {what} not in your repo yet: `dots save`")
    if count := len(known.get("large") or {}):
        what = "large folder is" if count == 1 else "large folders are"
        lines.append(f"{count} {what} in your system snapshots: `dots doctor`")
    if lines:
        _remember(at=now)
    return lines
