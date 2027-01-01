"""Spec 0036: what Omarchy's menus change is kept by `save` and put back by `apply`."""

from __future__ import annotations

import pytest

from dotsmith.core.config import Capture, CapturedName, Config, Omarchy
from dotsmith.host import layout
from dotsmith.host.fsops import upsert_block
from dotsmith.pkg.pacman import Pacman
from dotsmith.tasks import captured
from tests.conftest import apply, write
from tests.dotsmith.tasks.test_overlays import OMARCHY

KEYS = ".config/hypr/bindings.lua"
SCREENS = ".config/hypr/monitors.lua"
HOOKS = ".config/omarchy/hooks/*.d/*"


@pytest.fixture
def box(make_ctx, tmp_path, monkeypatch):
    skel = tmp_path / "skel"
    capture = Capture(
        files=(KEYS, SCREENS, HOOKS),
        skip=(".config/omarchy/hooks/*/omazed",),
        ask=(SCREENS,),
        names={"theme": CapturedName(get=("omarchy", "theme", "current"), set=("omarchy", "theme", "set"))},
    )
    ctx = make_ctx(Config(omarchy=Omarchy(capture=capture, shipped={str(skel): ""})))
    ctx.facts, ctx.pm = OMARCHY, Pacman(OMARCHY)
    for root in (skel, ctx.home):
        write(root / KEYS, "-- default\n")
        write(root / SCREENS, "-- default screens\n")
    ctx.theme = "Tokyo Night"
    monkeypatch.setattr(captured, "output", lambda argv: ctx.theme + "\n")
    monkeypatch.setattr(captured, "run", lambda argv, **k: setattr(ctx, "theme", argv[-1]))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    ctx.skel = skel
    return ctx


def _names(ctx):
    return [i.name for i in captured.unsaved(ctx)]


def _apply(ctx):
    changes = captured.Captured().plan(ctx)
    apply(changes)
    captured.Captured().commit(ctx)
    return [c.summary for c in changes]


def _save(ctx):
    captured.take(ctx, captured.unsaved(ctx))


def _fresh(ctx):
    """The same repo on a new install."""
    for name in ("captured", "captured_kept"):
        ctx.state.put(name, {})
    for rel in (KEYS, SCREENS):
        write(ctx.home / rel, (ctx.skel / rel).read_text())
    ctx.theme = "Tokyo Night"


def test_an_untouched_install_has_nothing_to_save(box):
    assert _apply(box) == []
    assert _names(box) == []


def test_menu_changes_are_found_saved_without_blocks_and_restored(box):
    _apply(box)
    write(box.home / KEYS, upsert_block("-- mine\n", "ours", comment="--"))
    hook = write(box.home / ".config/omarchy/hooks/theme-set.d/mine", "echo hi\n")
    box.theme = "Gruvbox"
    assert _names(box) == [KEYS, ".config/omarchy/hooks/theme-set.d/mine", "theme"]
    _save(box)
    kept = layout.user_captured(box.repo)
    assert (kept / KEYS).read_text() == "-- mine\n"
    assert _names(box) == [] and _apply(box) == []

    _fresh(box)
    hook.unlink()
    assert _names(box) == []  # a default is not a change to save over what is kept
    assert len(_apply(box)) == 3
    assert (box.home / KEYS).read_text() == "-- mine\n" and hook.read_text() == "echo hi\n"
    assert box.theme == "Gruvbox"
    assert _apply(box) == []


def test_a_block_in_the_file_survives_the_restore(box):
    write(layout.user_captured(box.repo) / KEYS, "-- mine\n")
    write(box.home / KEYS, upsert_block("-- default\n", "ours", comment="--"))
    _apply(box)
    assert (box.home / KEYS).read_text() == upsert_block("-- mine\n", "ours", comment="--")


def test_a_newer_change_here_stays_and_is_offered_by_save(box):
    write(box.home / KEYS, "-- one\n")
    _save(box)
    write(box.home / KEYS, "-- two\n")
    assert _apply(box) == []
    assert (box.home / KEYS).read_text() == "-- two\n" and _names(box) == [KEYS]


def test_a_change_from_another_machine_comes_in(box):
    write(box.home / KEYS, "-- one\n")
    _save(box)
    write(layout.user_captured(box.repo) / KEYS, "-- from the other one\n")
    _apply(box)
    assert (box.home / KEYS).read_text() == "-- from the other one\n"


@pytest.mark.parametrize("answer", [None, False, True])
def test_when_both_changed_it_asks_and_never_overwrites_silently(box, answer, capsys):
    write(box.home / KEYS, "-- one\n")
    _save(box)
    write(layout.user_captured(box.repo) / KEYS, "-- theirs\n")
    write(box.home / KEYS, "-- here\n")
    box.ask = None if answer is None else (lambda question: answer)
    _apply(box)
    assert (box.home / KEYS).read_text() == ("-- theirs\n" if answer else "-- here\n")
    if answer is None:
        assert any(KEYS in n and "differs" in n for n in box.notes)
    else:
        assert "-- theirs" in capsys.readouterr().out  # the difference was shown
        assert _apply(box) == []  # and it does not ask again
    if answer:
        assert (box.backup_dir / KEYS).read_text() == "-- here\n"


def test_screens_are_always_asked_about_on_another_machine(box):
    write(layout.user_captured(box.repo) / SCREENS, "-- big screen\n")
    _apply(box)
    assert (box.home / SCREENS).read_text() == "-- default screens\n"
    box.ask = lambda question: True
    _apply(box)
    assert (box.home / SCREENS).read_text() == "-- big screen\n"


def test_links_of_ours_and_odd_files_are_not_captured(box, tmp_path):
    folder = box.home / ".config/omarchy/hooks/post-update.d"
    folder.mkdir(parents=True)
    (folder / "90-dotsmith").symlink_to(write(tmp_path / "hook"))
    write(folder / "omazed", "an app put this here\n")
    (folder / "binary").write_bytes(b"\xff\xfe\x00")
    assert _names(box) == []


def test_without_a_desktop_the_theme_waits(box, monkeypatch):
    write(layout.user_captured(box.repo) / captured.NAMES, "theme: Gruvbox\n")
    monkeypatch.delenv("WAYLAND_DISPLAY")
    assert _apply(box) == []
    assert box.theme == "Tokyo Night" and any("theme" in n for n in box.notes)


def test_take_can_be_undone(box):
    write(box.home / KEYS, "-- one\n")
    undo = captured.take(box, captured.unsaved(box))
    undo()
    assert not layout.user_captured(box.repo).exists() or not any(
        p.is_file() for p in layout.user_captured(box.repo).rglob("*")
    )
    assert _names(box) == [KEYS]


def test_a_declined_change_is_not_reminded_about_until_it_changes_again(box):
    write(box.home / KEYS, "-- one\n")
    captured.decline(box, captured.unsaved(box))
    assert _names(box) == [KEYS]
    assert captured.unsaved(box, declined=False) == []
    write(box.home / KEYS, "-- two\n")
    assert len(captured.unsaved(box, declined=False)) == 1


def test_other_systems_have_none_of_this(box):
    from tests.conftest import FACTS

    box.facts = FACTS
    assert not captured.Captured().enabled(box) and captured.unsaved(box) == []
