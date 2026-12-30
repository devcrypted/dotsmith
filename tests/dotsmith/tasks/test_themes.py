"""Spec 0031: themes no distribution packages, built from a fixed commit."""

from __future__ import annotations

import io
import tarfile

import pytest
from conftest import apply, write

from dotsmith.core.config import Config, ThemeSource, load
from dotsmith.core.config import Gnome as GnomeConfig
from dotsmith.host.layout import REPO, config_file
from dotsmith.tasks import TASKS, themes
from dotsmith.tasks.themes import Themes

INSTALL = """#!/bin/bash
# $1 is -d, $2 the folder, $3 the colour
mkdir -p "$2/Demo-$3/gtk-4.0" "$2/Demo-$3-hdpi" "$HOME/.config"
echo same > "$2/Demo-$3/a.svg"; echo same > "$2/Demo-$3/b.svg"; echo "$3" > "$2/Demo-$3/index.theme"
echo touched > "$HOME/.config/gtk.css"
"""


def _tar(files: dict[str, str]) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            archive.addfile(info, io.BytesIO(text.encode()))
    return data.getvalue()


@pytest.fixture
def ctx(make_ctx, monkeypatch):
    source = ThemeSource(
        "example/demo", "abc", "themes", run=(("Dark",), ("Light",)), copy={"dist": "Pointer"}
    )
    ctx = make_ctx(Config(gnome=GnomeConfig(enabled=True, sources={"demo": source})))
    urls = []
    archive = _tar({"demo-abc/install.sh": INSTALL, "demo-abc/dist/index.theme": "x"})
    monkeypatch.setattr(themes, "fetch", lambda url, **_: urls.append(url) or archive)
    ctx.urls = urls
    return ctx


def _names(ctx):
    return sorted(p.name for p in (ctx.home / ".local/share/themes").iterdir())


def _source(ctx, **changes):
    from dataclasses import replace

    gnome = ctx.config.gnome
    source = replace(gnome.sources["demo"], **changes)
    ctx.config = replace(ctx.config, gnome=replace(gnome, sources={"demo": source}))


def test_a_source_is_built_once_away_from_the_users_settings(ctx):
    apply(Themes().plan(ctx))
    assert ctx.urls == ["https://codeload.github.com/example/demo/tar.gz/abc"]
    assert _names(ctx) == ["Demo-Dark", "Demo-Light", "Pointer"]  # without -hdpi
    assert not (ctx.home / ".config/gtk.css").exists()
    assert [p.name for p in (ctx.home / ".local/share").iterdir()] == ["themes"]  # nothing left behind
    assert Themes().plan(ctx) == []


def test_equal_files_are_stored_once(ctx):
    apply(Themes().plan(ctx))
    there = ctx.home / ".local/share/themes"
    assert (there / "Demo-Dark/a.svg").samefile(there / "Demo-Light/b.svg")
    assert (there / "Demo-Dark/index.theme").read_text() == "Dark\n"


def test_a_new_commit_replaces_and_a_deleted_theme_comes_back(ctx):
    apply(Themes().plan(ctx))
    _source(ctx, commit="def", run=(("Dark",),))
    assert len(Themes().plan(ctx)) == 1
    apply(Themes().plan(ctx))
    assert _names(ctx) == ["Demo-Dark", "Pointer"]
    themes.shutil.rmtree(ctx.home / ".local/share/themes/Pointer")
    assert len(Themes().plan(ctx)) == 1


def test_a_theme_of_the_same_name_that_is_the_users_stays(ctx):
    mine = write(ctx.home / ".local/share/themes/Demo-Dark/mine")
    apply(Themes().plan(ctx))
    assert mine.exists() and "Demo-Light" in _names(ctx)
    assert any("yours already" in n for n in ctx.notes)
    assert Themes().plan(ctx) == []
    _source(ctx, commit="def")
    apply(Themes().plan(ctx))
    assert mine.exists()


def test_a_failure_is_a_note_and_is_tried_again(ctx, monkeypatch):
    def broken(url, **_):
        raise OSError("no network")

    monkeypatch.setattr(themes, "fetch", broken)
    apply(Themes().plan(ctx))
    assert any("demo" in n and "no network" in n for n in ctx.notes)
    assert len(Themes().plan(ctx)) == 1
    monkeypatch.setattr(themes, "fetch", lambda url, **_: _tar({"demo-abc/install.sh": "exit 3\n"}))
    apply(Themes().plan(ctx))
    assert _names(ctx) == [] and len(Themes().plan(ctx)) == 1


def test_it_follows_the_gnome_task_and_its_switch(ctx, monkeypatch):
    names = [t.name for t in TASKS]
    assert names.index("themes") == names.index("gnome") + 1
    monkeypatch.setattr("dotsmith.tasks.gnome.shutil.which", lambda name: name)
    assert Themes().enabled(ctx)
    ctx.config = Config(gnome=GnomeConfig(enabled=False))
    assert not Themes().enabled(ctx)


def test_the_shipped_sources_are_fixed_commits():
    gnome = load(config_file(REPO), repo=REPO).gnome
    assert len(gnome.looks) >= 7
    for source in gnome.sources.values():
        assert len(source.commit) == 40 and (source.run or source.unpack or source.copy)
