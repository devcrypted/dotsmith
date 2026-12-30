"""Popular GNOME themes that no distribution packages, for `dotsmith look` and Tweaks (spec 0031).

Each source in `gnome.sources` is one GitHub project at a fixed commit. It is built in a temporary folder
with a temporary home, so its install script leaves the user's settings alone; only the finished themes are
moved out.
Not a one-time task: a source that failed is tried again on the next run.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Iterable
from functools import partial
from pathlib import Path

from dotsmith.core.config import ThemeSource
from dotsmith.host.system import CommandError, fetch, output, run

from .base import Change, Context, Task
from .gnome import Gnome

ARCHIVE = "https://codeload.github.com/{repo}/tar.gz/{commit}"
STATE = "gnome_themes"  # source -> {"id": what it was built from, "names": the folders it installed}
_SAFE = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}


class Themes(Task):
    name = "themes"
    summary = "GNOME desktops: popular app, shell, icon and cursor themes for `dotsmith look` and Tweaks"

    def enabled(self, ctx: Context) -> bool:
        return Gnome().enabled(ctx)

    def plan(self, ctx: Context) -> list[Change]:
        done = ctx.state.get(STATE, {})
        return [
            Change(f"install GNOME themes: {name}", partial(_install, ctx, name, source))
            for name, source in ctx.config.gnome.sources.items()
            if not _installed(ctx, source, done.get(name, {}))
        ]


def _id(source: ThemeSource) -> str:
    return hashlib.sha256(repr(source).encode()).hexdigest()[:16]


def folder(ctx: Context, kind: str) -> Path:
    return ctx.home / ".local/share" / kind


def _installed(ctx: Context, source: ThemeSource, record: dict) -> bool:
    there = folder(ctx, source.into)
    return record.get("id") == _id(source) and all((there / name).is_dir() for name in record["names"])


def _install(ctx: Context, name: str, source: ThemeSource) -> None:
    dest = folder(ctx, source.into)
    dest.mkdir(parents=True, exist_ok=True)
    record = ctx.state.get(STATE, {})
    ours = set(record.get(name, {}).get("names", ()))
    try:
        # Beside the target, not in /tmp: icon sets are many thousands of files, too many for a small tmpfs.
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".dotsmith-themes-") as tmp:
            built = _build(Path(tmp), source)
            if not built:
                raise OSError("it built no theme")
            _link_equal_files(built)
            names = []
            for theme in built:
                target = dest / theme.name
                if target.exists() and theme.name not in ours:
                    ctx.note(f"{ctx.show(target)} is yours already: kept, dotsmith's was not installed.")
                    continue
                if target.exists():
                    shutil.rmtree(target)
                theme.rename(target)
                names.append(theme.name)
    except (OSError, CommandError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        ctx.note(f"GNOME themes {name} were not installed, the next run tries again: {exc}")
        return
    for old in ours - set(names):
        shutil.rmtree(dest / old, ignore_errors=True)
    ctx.state.put(STATE, {**record, name: {"id": _id(source), "names": sorted(names)}})


def _build(tmp: Path, source: ThemeSource) -> list[Path]:
    """The finished themes of ``source``, inside ``tmp``."""
    out, home = tmp / "out", tmp / "home"
    out.mkdir()
    home.mkdir()
    data = fetch(ARCHIVE.format(repo=source.repo, commit=source.commit), timeout=300)
    _extract(io.BytesIO(data), tmp / "source")
    code = next((tmp / "source").iterdir())
    for args in source.run:
        env = {"HOME": str(home), "XDG_DATA_HOME": str(home / ".local/share")}
        run(["bash", "./install.sh", "-d", str(out), *args], cwd=code, env=env, input="")
    for archive in source.unpack:
        _extract(io.BytesIO((code / archive).read_bytes()), out)
    for path, theme in source.copy.items():
        shutil.copytree(code / path, out / theme, symlinks=True)
    for theme in list(out.iterdir()):
        if re.search(r"-x?hdpi$", theme.name):  # window borders of the Xfce desktop only
            shutil.rmtree(theme)
        else:
            _unbundle(theme / "gtk-4.0")
    return sorted(out.iterdir())


def _extract(data: io.BytesIO, into: Path) -> None:
    with tarfile.open(fileobj=data) as archive:
        archive.extractall(into, **_SAFE)


def _unbundle(gtk: Path) -> None:
    """Some themes keep their GTK 4 part in one bundle, which only works from a theme folder. Unpacked,
    it also works from ~/.config/gtk-4.0, the one place that newer GNOME apps read."""
    bundle = gtk / "gtk.gresource"
    if not bundle.is_file():
        return
    for resource in output(["gresource", "list", str(bundle)]).split():
        target = gtk / resource.partition("/theme/")[2]
        if target == gtk or ".." in target.parts:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as file:  # images too, so not through `output`, which reads text
            subprocess.run(["gresource", "extract", str(bundle), resource], stdout=file, check=True)
    bundle.unlink()


def _link_equal_files(themes: Iterable[Path]) -> None:
    """Store equal files once: the colour variants of an icon set differ only in their folders."""
    seen: dict[tuple[int, bytes], Path] = {}
    for theme in themes:
        for path in theme.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            data = path.read_bytes()
            first = seen.setdefault((path.stat().st_mode, hashlib.sha256(data).digest()), path)
            if first is not path:
                path.unlink()
                os.link(first, path)
