"""Good defaults for GNOME (spec 0028): extensions, shortcuts, settings, and themes to choose from.

What to set is data: `gnome:` in config.yaml and config/desktop/gnome/dconf.ini. This file holds the
rule that matters: a setting is written only where the user has none, lists are added to, and an
extension the user turned off stays off. It is a one-time task, so later changes are not reverted.
"""

from __future__ import annotations

import ast
import io
import json
import re
import shutil
import tempfile
import zipfile
from collections.abc import Iterable
from functools import partial
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote

from dotsmith.core.config import Package, names_for
from dotsmith.host import dconf, layout
from dotsmith.host.fsops import write_if_changed
from dotsmith.host.system import fetch, output, run

from .base import Change, Context, Task

SITE = "https://extensions.gnome.org"
SYSTEM_DATA = Path("/usr/share")
SHELL = "org.gnome.shell"
MEDIA_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM = f"/{MEDIA_KEYS.replace('.', '/')}/custom-keybindings"
THEME_DIRS = {
    "/org/gnome/desktop/interface/icon-theme": "icons",
    "/org/gnome/desktop/interface/cursor-theme": "icons",
}


class Gnome(Task):
    name = "gnome"
    summary = "GNOME desktops: dock and other extensions, shortcuts, defaults and themes to choose from"
    once = True

    def enabled(self, ctx: Context) -> bool:
        return ctx.config.gnome.enabled and not ctx.facts.wsl and shutil.which("gnome-shell") is not None

    def packages(self, ctx: Context) -> Iterable[Package]:
        cfg, family = ctx.config.gnome, ctx.facts.family
        # Not every release packages every theme: the absent ones are left out.
        themes = ctx.pm.missing(names_for(cfg.themes, family)) if cfg.themes else []
        return [*cfg.packages, *(name for name in themes if ctx.pm.available(name))]

    def fingerprint(self, ctx: Context) -> object:
        cfg, ini = ctx.config.gnome, _ini(ctx)
        return {
            "extensions": [*cfg.extensions, *cfg.optional_extensions],
            "settings": ini.read_text() if ini.is_file() else "",
            "bundled": {uuid: _bundled(ctx, uuid) for uuid in cfg.extensions},
        }

    def plan(self, ctx: Context) -> list[Change]:
        cfg, changes = ctx.config.gnome, []
        on, off = _list(SHELL, "enabled-extensions"), _list(SHELL, "disabled-extensions")
        for uuid in dict.fromkeys([*cfg.extensions, *cfg.optional_extensions]):
            if uuid in off or any(_present(ctx, other) for other in cfg.extensions.get(uuid, ())):
                continue
            if not _present(ctx, uuid) or _outdated(ctx, uuid):
                changes.append(Change(f"install GNOME extension {uuid}", partial(_install, ctx, uuid)))
            elif uuid not in on:
                changes.append(Change(f"turn on GNOME extension {uuid}", partial(_turn_on, uuid)))
        ini = _ini(ctx)
        settings = _settings(ctx, dconf.parse(ini.read_text())) if ini.is_file() else {}
        if settings:
            summary = f"apply {len(settings)} GNOME setting(s) you have not changed (dconf)"
            changes.append(Change(summary, partial(_load, settings)))
        if any("extension" in change.summary for change in changes):
            ctx.note("Log out and back in once: GNOME starts new extensions (dock, search bar) only then.")
        if changes and cfg.looks:
            ctx.note("Choose how GNOME looks with `dotsmith look`.")
        return changes


def _ini(ctx: Context) -> Path:
    return layout.gnome_dir(ctx.repo) / "dconf.ini"


def _load(settings: dict[str, str]) -> None:
    run(["dconf", "load", "/"], input=dconf.render(settings))


def _list(schema: str, key: str) -> list[str]:
    """A list setting as GNOME sees it now: the user's, else the distribution's default."""
    text = output(["gsettings", "get", schema, key]).strip().removeprefix("@as ")
    return list(ast.literal_eval(text)) if text.startswith("[") else []


# --- settings -----------------------------------------------------------------------


def _shortcuts(value: str) -> set[str]:
    return set(re.findall(r"'((?:<\w+>)+\w+)'", value.lower()))


def _settings(ctx: Context, wanted: dict[str, str]) -> dict[str, str]:
    """The part of ``wanted`` to write: keys the user has no value for, whose shortcut is free, and
    whose program or theme is on this machine."""
    have = dconf.parse(output(["dconf", "dump", "/"]))
    used = set().union(*(_shortcuts(value) for value in have.values()))
    custom: dict[str, dict[str, str]] = {}
    chosen = {}
    for path, value in wanted.items():
        folder = path.rpartition("/")[0]
        if folder.startswith(f"{CUSTOM}/"):
            custom.setdefault(folder, {})[path] = value
        elif path not in have and not _shortcuts(value) & used and _theme_exists(ctx, path, value):
            chosen[path] = value
    added = []
    for folder, keys in custom.items():
        program = keys[f"{folder}/command"].strip("'").split()[0]
        taken = _shortcuts(keys[f"{folder}/binding"]) & used
        if any(path in have for path in keys) or taken or shutil.which(program) is None:
            continue
        chosen |= keys
        added.append(f"{folder}/")
    if added:
        chosen[CUSTOM] = str([*_list(MEDIA_KEYS, "custom-keybindings"), *added])
    return chosen


def _theme_exists(ctx: Context, path: str, value: str) -> bool:
    kind = THEME_DIRS.get(path)
    theme = value.strip("'")
    return kind is None or _in_data_dirs(ctx, f"{kind}/{theme}")


def _in_data_dirs(ctx: Context, name: str) -> bool:
    return any((data / name).is_dir() for data in (SYSTEM_DATA, ctx.home / ".local/share"))


# --- extensions ---------------------------------------------------------------------


def _present(ctx: Context, uuid: str) -> bool:
    return _in_data_dirs(ctx, f"gnome-shell/extensions/{uuid}")


def _bundled(ctx: Context, uuid: str) -> dict[str, str]:
    """The files of ``uuid`` when it is one of our own, else nothing."""
    data, code = layout.gnome_extension(ctx.repo, uuid)
    return _files(data) | _files(code)


def _own(ctx: Context, uuid: str) -> Path:
    return ctx.home / ".local/share/gnome-shell/extensions" / uuid


def _files(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): p.read_text() for p in sorted(folder.rglob("*")) if p.is_file()}


def _outdated(ctx: Context, uuid: str) -> bool:
    bundled = _bundled(ctx, uuid)
    return bool(bundled) and bundled != _files(_own(ctx, uuid))


def _turn_on(uuid: str) -> None:
    on = _list(SHELL, "enabled-extensions")
    if uuid not in on:
        _load({f"/{SHELL.replace('.', '/')}/enabled-extensions": str([*on, uuid])})


def _install(ctx: Context, uuid: str) -> None:
    """Install ``uuid`` (ours, else from extensions.gnome.org) and turn it on, or note that it doesn't fit."""
    match = re.search(r"\d+", output(["gnome-shell", "--version"]))
    version = match.group() if match else ""
    bundled = _bundled(ctx, uuid)
    data = None if bundled else _download(uuid, version)
    if not (_fits(json.loads(bundled["metadata.json"]), version) if bundled else data):
        ctx.note(f"GNOME extension {uuid} has no version for GNOME {version} yet: skipped.")
        return
    if data is None:
        shutil.rmtree(_own(ctx, uuid), ignore_errors=True)
        for name, text in bundled.items():
            write_if_changed(_own(ctx, uuid) / name, text)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / f"{uuid}.zip"
            archive.write_bytes(data)
            run(["gnome-extensions", "install", "--force", str(archive)])
    _turn_on(uuid)


def _fits(metadata: dict, version: str) -> bool:
    return version in {str(v).split(".")[0] for v in metadata.get("shell-version", [])}


def _download(uuid: str, version: str) -> bytes | None:
    """The extension's zip, or None when it doesn't support GNOME ``version``."""
    try:
        info = json.loads(fetch(f"{SITE}/extension-info/?uuid={quote(uuid)}&shell_version={version}"))
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    path = info.get("download_url") or ""
    if not path.startswith("/download-extension/"):
        raise OSError(f"{uuid}: unexpected download address {path!r}")
    data = fetch(SITE + path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.namelist():
            if Path(member).is_absolute() or ".." in Path(member).parts:
                raise OSError(f"{uuid}: unexpected entry {member!r}")
        meta = json.loads(archive.read("metadata.json"))
    if meta.get("uuid") != uuid:
        raise OSError(f"{uuid}: the download is for {meta.get('uuid')!r}")
    # The site answers with its newest version when none fits, so the zip itself decides.
    return data if _fits(meta, version) else None
