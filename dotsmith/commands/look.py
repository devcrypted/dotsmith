"""`dotsmith look`: switch apps, shell, icons and cursor together (spec 0031).

The values from before the first look are kept in the state file, so `original` can put them back. Newer GNOME
apps ignore the theme setting and read only ~/.config/gtk-4.0, so the theme's GTK 4 part is linked there.
"""

from __future__ import annotations

from pathlib import Path
from typing import TextIO

from dotsmith.core.config import ConfigError, Look, LookSide
from dotsmith.host import dconf
from dotsmith.host.fsops import backup
from dotsmith.host.system import output, run
from dotsmith.tasks.base import Context

ORIGINAL = "original"
STATE = "gnome_look"  # {"name", "side", "before": {setting: value or None}, "links": {file: target}}
INTERFACE = "/org/gnome/desktop/interface"
SHELL_THEME = "/org/gnome/shell/extensions/user-theme/name"
GTK4 = ("gtk.css", "gtk-dark.css", "assets", "windows-assets")
KEPT = ".before-look"
SYSTEM_DATA = Path("/usr/share")


def current(ctx: Context) -> str:
    return ctx.state.get(STATE, {}).get("name", "")


def side_now() -> str:
    return (
        "dark"
        if "dark" in output(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
        else "light"
    )


def listing(ctx: Context) -> str:
    looks = ctx.config.gnome.looks
    width = max(map(len, [*looks, ORIGINAL]))
    rows = [(name, look.about) for name, look in looks.items()] + [(ORIGINAL, "What you had before")]
    now = current(ctx) or ORIGINAL
    return "\n".join(
        f"  {n:>2}. {name:<{width}}  {about}{'  (now)' if name == now else ''}"
        for n, (name, about) in enumerate(rows, 1)
    )


def ask(ctx: Context, tty: TextIO) -> str:
    """The look they pick by number or name; "" to leave it as it is."""
    names = [*ctx.config.gnome.looks, ORIGINAL]
    while True:
        print("\nWhich look? A number or name, Enter to leave it: ", end="", flush=True)
        answer = tty.readline().strip().lower()
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        if not answer or answer in names:
            return answer
        print("There is no such look.", end="")


def switch(ctx: Context, name: str, side: str = "") -> str:
    """Switch to look ``name``; returns what to tell the user."""
    if name == ORIGINAL:
        return _original(ctx)
    looks = ctx.config.gnome.looks
    if name not in looks:
        raise ConfigError(f"no look {name!r} (available: {', '.join([*looks, ORIGINAL])})")
    side = side or side_now()
    chosen = _side(looks[name], side)
    shell = chosen.shell or chosen.theme
    theme = _find(ctx, "themes", chosen.theme)
    parts = (("themes", chosen.theme), ("themes", shell), ("icons", chosen.icons))
    missing = dict.fromkeys(part for kind, part in parts if _find(ctx, kind, part) is None)
    if missing or theme is None:
        raise ConfigError(f"{', '.join(missing)} not installed yet: run `dotsmith apply --only themes`")
    values = {
        f"{INTERFACE}/color-scheme": "'prefer-dark'" if side == "dark" else "'default'",
        f"{INTERFACE}/gtk-theme": f"'{chosen.theme}'",
        f"{INTERFACE}/icon-theme": f"'{chosen.icons}'",
        SHELL_THEME: f"'{shell}'",
    }
    if _find(ctx, "icons", chosen.cursor):  # a distribution may not package it: the cursor stays
        values[f"{INTERFACE}/cursor-theme"] = f"'{chosen.cursor}'"
    _remember(ctx, name, side)
    run(["dconf", "load", "/"], input=dconf.render(values))
    _link_gtk4(ctx, theme / "gtk-4.0")
    return f"Now: {name}, {side}. Restart open apps to see it there. Back: dotsmith look {ORIGINAL}"


def _side(look: Look, side: str) -> LookSide:
    return look.dark if side == "dark" else look.light


def _find(ctx: Context, kind: str, name: str) -> Path | None:
    places = (ctx.home / ".local/share" / kind, ctx.home / f".{kind}", SYSTEM_DATA / kind)
    return next((place / name for place in places if (place / name).is_dir()), None)


def _remember(ctx: Context, name: str, side: str) -> None:
    record = ctx.state.get(STATE, {})
    before = record.get("before")
    if before is None:
        have = dconf.parse(output(["dconf", "dump", "/"]))
        keys = ("color-scheme", "gtk-theme", "icon-theme", "cursor-theme")
        before = {path: have.get(path) for path in (*(f"{INTERFACE}/{key}" for key in keys), SHELL_THEME)}
    ctx.state.put(STATE, {**record, "name": name, "side": side, "before": before})
    ctx.state.save()  # before anything changes, so a broken-off switch can be undone


def _original(ctx: Context) -> str:
    before = ctx.state.get(STATE, {}).get("before")
    if before is None:
        return "No look was chosen yet, so there is nothing to undo."
    run(["dconf", "load", "/"], input=dconf.render({k: v for k, v in before.items() if v is not None}))
    for path in (k for k, v in before.items() if v is None):
        run(["dconf", "reset", path])
    _link_gtk4(ctx, None)
    ctx.state.put(STATE, {})
    ctx.state.save()
    return "Back to what you had before the first look."


def _link_gtk4(ctx: Context, theme: Path | None) -> None:
    """Point ~/.config/gtk-4.0 at ``theme``; None puts the user's own files back."""
    config = ctx.home / ".config/gtk-4.0"
    config.mkdir(parents=True, exist_ok=True)
    record = ctx.state.get(STATE, {})
    ours = record.get("links", {})
    links = {name: str(theme / name) for name in GTK4 if theme and (theme / name).exists()}
    for name in GTK4:
        link, kept = config / name, config / f"{name}{KEPT}"
        if link.is_symlink() and str(link.readlink()) == ours.get(name):
            link.unlink()
        elif theme and _there(link):
            if _there(kept):  # put there while a look was on: the one from before stays the one to restore
                backup(link, ctx.home, ctx.backup_dir)
            else:
                link.rename(kept)
        if name in links:
            link.symlink_to(links[name])
        elif not theme and _there(kept) and not _there(link):
            kept.rename(link)
    ctx.state.put(STATE, {**record, "links": links})
    ctx.state.save()


def _there(path: Path) -> bool:
    return path.exists() or path.is_symlink()
