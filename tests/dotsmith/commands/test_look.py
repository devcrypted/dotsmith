"""Spec 0031: `dotsmith look` switches everything together, and back."""

from __future__ import annotations

import io

import pytest
from conftest import write

from dotsmith.cli import main as cli
from dotsmith.commands import look
from dotsmith.core.config import Config, ConfigError, Look, LookSide
from dotsmith.core.config import Gnome as GnomeConfig
from dotsmith.host import dconf

UI = "/org/gnome/desktop/interface"
LOOKS = {
    "demo": Look(
        "A demo", LookSide("Demo-Dark", "Icons", "Pointer"), LookSide("Demo-Light", "Icons", "Absent")
    ),
    "other": Look("Another", LookSide("Other", "Icons", "Pointer"), LookSide("Other", "Icons", "Pointer")),
    "missing": Look("Not there", LookSide("No", "Icons", "Pointer"), LookSide("No", "Icons", "Pointer")),
}


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A pretend dconf."""
    values = {f"{UI}/gtk-theme": "'Mine'", f"{UI}/color-scheme": "'prefer-dark'"}

    def output(argv, **_):
        return dconf.render(values) if argv[0] == "dconf" else values.get(f"{UI}/color-scheme", "'default'")

    def run(argv, **kw):
        if argv[1] == "load":
            values.update(dconf.parse(kw["input"]))
        else:
            values.pop(argv[2], None)

    monkeypatch.setattr(look, "output", output)
    monkeypatch.setattr(look, "run", run)
    monkeypatch.setattr(look, "SYSTEM_DATA", tmp_path / "share")
    return values


@pytest.fixture
def ctx(make_ctx, pc):
    ctx = make_ctx(Config(gnome=GnomeConfig(enabled=True, looks=LOOKS)))
    for name in ("Demo-Dark", "Demo-Light", "Other"):
        write(ctx.home / f".local/share/themes/{name}/gtk-4.0/gtk.css", name)
    write(ctx.home / ".local/share/themes/Demo-Dark/gtk-4.0/assets/x.png")
    for name in ("Icons", "Pointer"):
        (ctx.home / f".local/share/icons/{name}").mkdir(parents=True)
    return ctx


def test_a_look_sets_all_parts_in_the_side_in_use(ctx, pc):
    look.switch(ctx, "demo")
    assert pc[f"{UI}/gtk-theme"] == pc[look.SHELL_THEME] == "'Demo-Dark'"
    assert pc[f"{UI}/icon-theme"] == "'Icons'" and pc[f"{UI}/cursor-theme"] == "'Pointer'"
    assert (ctx.home / ".config/gtk-4.0/gtk.css").read_text() == "Demo-Dark"
    assert (ctx.home / ".config/gtk-4.0/assets/x.png").exists()


def test_light_changes_the_colour_scheme_and_a_missing_cursor_stays(ctx, pc):
    look.switch(ctx, "demo", "light")
    assert pc[f"{UI}/gtk-theme"] == "'Demo-Light'" and pc[f"{UI}/color-scheme"] == "'default'"
    assert f"{UI}/cursor-theme" not in pc


def test_original_restores_settings_and_files_after_several_looks(ctx, pc):
    config = ctx.home / ".config/gtk-4.0"
    write(config / "gtk.css", "my own")
    (config / "gtk-dark.css").symlink_to(ctx.home / ".local/share/themes/Other/gtk-4.0/gtk.css")  # by hand
    write(config / "settings.ini", "keep")
    before = dict(pc)
    for name, side in (("demo", ""), ("other", "light"), ("demo", "light")):
        look.switch(ctx, name, side)
    assert not (config / "assets").exists()  # only Demo-Dark has them
    look.switch(ctx, "original")
    assert pc == before
    assert (config / "gtk.css").read_text() == "my own" and (config / "gtk-dark.css").is_symlink()
    assert sorted(p.name for p in config.iterdir()) == ["gtk-dark.css", "gtk.css", "settings.ini"]
    assert look.current(ctx) == ""
    assert "nothing to undo" in look.switch(ctx, "original")


def test_a_file_written_while_a_look_is_on_is_never_lost(ctx):
    config = ctx.home / ".config/gtk-4.0"
    write(config / "gtk.css", "first")
    look.switch(ctx, "demo")
    (config / "gtk.css").unlink()
    write(config / "gtk.css", "second")
    look.switch(ctx, "other")
    assert (ctx.backup_dir / ".config/gtk-4.0/gtk.css").read_text() == "second"
    look.switch(ctx, "original")
    assert (config / "gtk.css").read_text() == "first"


@pytest.mark.parametrize("name", ["missing", "nonsense"])
def test_a_look_that_cannot_be_shown_changes_nothing(ctx, pc, name):
    before = dict(pc)
    with pytest.raises(ConfigError):
        look.switch(ctx, name)
    assert pc == before and not (ctx.home / ".config/gtk-4.0").exists()


def test_asking_takes_a_number_a_name_or_nothing(ctx, capsys):
    assert look.ask(ctx, io.StringIO("99\n2\n")) == "other"
    assert look.ask(ctx, io.StringIO("Demo\n")) == "demo"
    assert look.ask(ctx, io.StringIO("4\n")) == "original"
    assert look.ask(ctx, io.StringIO("\n")) == ""
    assert "no such look" in capsys.readouterr().out
    assert "4. original" in look.listing(ctx)


def test_the_command(ctx, pc, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_context", lambda args: ctx)
    monkeypatch.setattr("dotsmith.tasks.gnome.shutil.which", lambda name: name)
    assert cli.main(["look", "demo", "--light"]) == 0
    assert pc[f"{UI}/gtk-theme"] == "'Demo-Light'"
    assert cli.main(["look", "--json"]) == 0
    assert '"now": "demo"' in capsys.readouterr().out
    monkeypatch.setattr(cli, "_tty", lambda args: None)
    assert cli.main(["look"]) == 0
    assert "(now)" in capsys.readouterr().out
    assert cli.main(["look", "nonsense"]) == 2 and cli.main(["look", "a", "b"]) == 2
    monkeypatch.setattr("dotsmith.tasks.gnome.shutil.which", lambda name: None)
    assert cli.main(["look", "demo"]) == 2
