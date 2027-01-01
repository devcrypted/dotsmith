"""Symlink every file under config/modules/<module>/ into $HOME, backing up whatever was there."""

from __future__ import annotations

import shutil
from functools import partial
from pathlib import Path

from dotsmith.core.config import ConfigError, Overlay
from dotsmith.host import layout
from dotsmith.host.fsops import backup, ensure_real_dir, link_target

from .base import Change, Context, Task


class Links(Task):
    name = "links"
    summary = "Symlink each file in config/modules/<module>/ into $HOME; back up and prune"

    def plan(self, ctx: Context) -> list[Change]:
        desired = desired_links(ctx)
        changes = []
        for target, source in desired.items():
            if link_target(target) == source:
                continue
            exists = target.exists() or target.is_symlink()
            summary = f"link {ctx.show(target)}" + (" (existing one backed up)" if exists else "")
            changes.append(Change(summary, partial(_link, ctx, target, source)))

        for target in sorted(_previously_managed(ctx) - desired.keys()):
            if not _ours(target, ctx):
                continue
            if theirs := shipped(ctx, target):
                summary = f"give {ctx.show(target)} back: Omarchy ships this file now"
                changes.append(Change(summary, partial(_give_back, target, theirs)))
            else:
                summary = f"unlink {ctx.show(target)} (no longer in the repo or config)"
                changes.append(Change(summary, target.unlink))
        return changes

    def commit(self, ctx: Context) -> None:
        ctx.state.put("links", sorted(str(t) for t in desired_links(ctx)))


def desired_links(ctx: Context) -> dict[Path, Path]:
    """Map of target path in $HOME -> source file in the repo, for enabled modules."""
    links: dict[Path, Path] = {}
    owner: dict[Path, str] = {}
    roots = layout.user_module_roots(ctx.repo, ctx.facts.family)
    mine = sorted(p.name for root in roots if root.is_dir() for p in root.iterdir() if p.is_dir())
    only_here = ctx.config.omarchy.modules if _omarchy(ctx) else ()
    # Every module folder in the user's modules/ is the user's own and always linked (spec 0011).
    for module in dict.fromkeys([*ctx.config.enabled_modules, *only_here, *mine]):
        for target, source in sorted(_module_files(ctx, module).items()):
            if target in links:
                raise ConfigError(
                    f"{ctx.show(target)} is provided by both modules {owner[target]!r} and {module!r}"
                )
            links[target] = source
            owner[target] = module
    return links


def _module_files(ctx: Context, module: str) -> dict[Path, Path]:
    """target in $HOME -> source for one module: the shared modules/<module>/, with each file of this
    system's own variant (spec 0035) and then of the user's modules/<module>/ (spec 0011) replacing the
    one at the same path."""
    files: dict[Path, Path] = {}
    for root in (folder / module for folder in layout.module_roots(ctx.repo, ctx.facts.family)):
        for source in sorted(root.rglob("*")):
            if source.is_dir() and not source.is_symlink():
                continue
            files[ctx.home / source.relative_to(root)] = source
    return _beside_omarchy(ctx, files) if _omarchy(ctx) else files


def _omarchy(ctx: Context) -> bool:
    return ctx.facts.family == "omarchy"


def overlays(ctx: Context) -> dict[str, Overlay]:
    return ctx.config.omarchy.overlays if _omarchy(ctx) else {}


def _beside_omarchy(ctx: Context, files: dict[Path, Path]) -> dict[Path, Path]:
    """Move each file that Omarchy has its own version of to its place in `omarchy.overlays`, and never
    link over a file that Omarchy ships: its commands copy over those, and would write into the repo."""
    places = {ctx.home / a: b for o in overlays(ctx).values() for a, b in o.files.items()}
    found: dict[Path, Path] = {}
    for target, source in files.items():
        mine = source.is_relative_to(layout.user_dir(ctx.repo))
        place = places.get(target)
        if place == "" and not mine:
            continue  # Omarchy's own version is kept on purpose
        target = ctx.home / place if place else target
        if shipped(ctx, target):
            ctx.note(f"{ctx.show(target)} is a file that Omarchy ships, so yours is not linked there")
            continue
        found[target] = source
    return found


def shipped(ctx: Context, target: Path) -> Path | None:
    """Omarchy's own default for ``target``, or None. Looked up on every run, as updates change it."""
    if not _omarchy(ctx):
        return None
    for root, place in ctx.config.omarchy.shipped.items():
        base = ctx.home / place
        if target.is_relative_to(base) and (theirs := Path(root) / target.relative_to(base)).is_file():
            return theirs
    return None


def _give_back(target: Path, theirs: Path) -> None:
    target.unlink()
    shutil.copy2(theirs, target)


def _previously_managed(ctx: Context) -> set[Path]:
    """Links recorded by earlier runs, plus top-level repo links left by GNU Stow."""
    recorded = {Path(p) for p in ctx.state.get("links", [])}
    stowed = {p for p in ctx.home.iterdir() if _ours(p, ctx)}
    return recorded | stowed


def _ours(path: Path, ctx: Context) -> bool:
    return any(_points_into(path, d) for d in (ctx.repo, layout.own_repo(ctx.repo)))


def _points_into(path: Path, directory: Path) -> bool:
    """True for a symlink to something *inside* ``directory`` (not to the directory itself)."""
    target = link_target(path)
    return target is not None and target != directory and target.is_relative_to(directory)


def _link(ctx: Context, target: Path, source: Path) -> None:
    # Fix symlinked parents first, so a backup never moves a file that lives elsewhere.
    ensure_real_dir(target.parent, ctx.home, ctx.backup_dir)
    if target.exists() or target.is_symlink():
        backup(target, ctx.home, ctx.backup_dir)
        ctx.note(f"Replaced files were backed up under {ctx.show(ctx.backup_dir)}")
    target.symlink_to(source)
