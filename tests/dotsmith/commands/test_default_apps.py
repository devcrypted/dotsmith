"""Spec 0038: `save` keeps the default apps the user chose, and only after a yes."""

from __future__ import annotations

from dataclasses import replace

import pytest
import yaml

from dotsmith.cli import main as cli
from dotsmith.cli.parser import parse
from dotsmith.commands import default_apps, machine, onboard
from dotsmith.commands import repo as dotrepo
from dotsmith.core.config import Config, Omarchy
from dotsmith.host import layout
from dotsmith.tasks import captured, defaults
from tests.conftest import FACTS, apply, write
from tests.dotsmith.tasks.test_overlays import OMARCHY


@pytest.fixture
def box(make_ctx, monkeypatch):
    """A machine where dotsmith set Brave and VS Code."""
    ctx = make_ctx(Config(omarchy=Omarchy(defaults={"browser": "brave", "editor": "code"})))
    ctx.facts = OMARCHY
    ctx.now = {"browser": "chromium", "editor": "plain"}
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.setattr(defaults, "_current", lambda kind: ctx.now[kind])
    monkeypatch.setattr(defaults, "run", lambda argv, **k: ctx.now.update({argv[2]: argv[-1]}))
    monkeypatch.setattr(defaults.shutil, "which", lambda name: f"/usr/bin/{name}")
    ctx.fresh = lambda: ctx.state.put(defaults.DONE, {})
    return ctx


def _apply(ctx):
    apply(defaults.Defaults().plan(ctx))
    defaults.Defaults().commit(ctx)


def _found(ctx, **kw):
    return [(i.name, i.saved, i.here) for i in default_apps.unsaved(ctx, **kw)]


def _file(ctx):
    return layout.user_family_config(ctx.repo, "omarchy")


def _reload(ctx):
    """What loading the config again gives: the user's file over dotsmith's."""
    mine = yaml.safe_load(_file(ctx).read_text())["omarchy"]["defaults"]
    ctx.config = replace(
        ctx.config, omarchy=replace(ctx.config.omarchy, defaults={**ctx.config.omarchy.defaults, **mine})
    )


def test_only_a_change_after_dotsmith_set_it_is_found(box):
    assert _found(box) == []  # not set yet: Omarchy's own default is nobody's choice
    _apply(box)
    assert box.now == {"browser": "brave", "editor": "code"} and _found(box) == []
    box.now["browser"] = "firefox"
    assert _found(box) == [("default browser", "brave", "firefox")]


def test_a_kept_choice_is_what_a_new_install_sets(box):
    _apply(box)
    write(_file(box), "# mine\nskip_tasks: [fonts]\n")
    box.now["browser"] = "firefox"
    default_apps.take(box, default_apps.unsaved(box))
    assert _file(box).read_text().startswith("# mine\n")
    assert yaml.safe_load(_file(box).read_text()) == {
        "skip_tasks": ["fonts"],
        "omarchy": {"defaults": {"browser": "firefox"}},
    }
    _reload(box)
    assert _found(box) == [] and defaults.Defaults().plan(box) == []

    box.fresh()
    box.now["browser"] = "chromium"
    _apply(box)
    assert box.now["browser"] == "firefox"


def test_a_newer_value_in_the_repo_is_not_a_change_made_here(box):
    _apply(box)
    box.config = replace(box.config, omarchy=Omarchy(defaults={"browser": "firefox"}))
    assert _found(box) == []


def test_what_omarchy_cannot_set_by_name_is_not_offered(box):
    _apply(box)
    box.now.update(browser="nightly.desktop", editor="")
    assert _found(box) == []


def test_keeping_can_be_undone(box):
    _apply(box)
    before = box.state.get(defaults.DONE)
    box.now["browser"] = "firefox"
    default_apps.take(box, default_apps.unsaved(box))()
    assert not _file(box).exists() and box.state.get(defaults.DONE) == before
    write(_file(box), "# mine\n")
    default_apps.take(box, default_apps.unsaved(box))()
    assert _file(box).read_text() == "# mine\n"


def test_keeping_nothing_writes_nothing(box):
    default_apps.take(box, [])
    assert not _file(box).exists()


def test_other_systems_and_a_skipped_task_have_none_of_this(box):
    _apply(box)
    box.now["browser"] = "firefox"
    skipped = replace(box.config, skip_tasks=("defaults",))
    mine, box.config = box.config, skipped
    assert _found(box) == []
    box.config, box.facts = mine, FACTS
    assert _found(box) == []


def test_the_reminder_counts_it_until_a_no(box):
    _apply(box)
    box.now["browser"] = "firefox"
    assert any("menu change is" in line for line in machine.reminder(box, now=1e10))
    captured.decline(box, default_apps.unsaved(box))
    assert _found(box) and _found(box, declined=False) == []
    assert machine.reminder(box, now=2e10) == []


# -- `dotsmith save` ----------------------------------------------------------------------


@pytest.fixture
def save(box, monkeypatch):
    _apply(box)
    box.now["browser"] = "chrome"
    asked = []

    def run(*argv, answer=None):
        def confirm(tty, question, default=False):
            asked.append((question, default))
            return answer

        monkeypatch.setattr(onboard, "terminal", lambda: object() if answer is not None else None)
        monkeypatch.setattr(onboard, "confirm", confirm)
        return cli._save(parse(["save", *argv]))

    monkeypatch.setattr(cli, "detect", lambda: OMARCHY)
    monkeypatch.setattr(cli, "_context", lambda args: box)
    monkeypatch.setattr(dotrepo, "save", lambda *a, **k: {"committed": [], "pushed": False})
    run.asked = asked
    return run


def test_save_asks_with_the_old_and_the_new_one(box, save, capsys):
    assert save(answer=True)["captured"] == ["default browser"]
    assert "brave -> chrome" in capsys.readouterr().out
    assert "chrome" in _file(box).read_text()


def test_a_no_keeps_the_repo_as_it_is(box, save):
    assert save(answer=False)["not_captured"] == ["default browser"]
    assert not _file(box).exists() and len(save.asked) == 1


@pytest.mark.parametrize("flag", ["-y", "--json"])
def test_without_an_answer_it_is_never_kept(box, save, flag):
    result = save(flag)
    assert result["captured"] == [] and result["not_captured"] == ["default browser"]
    assert not _file(box).exists() and save.asked == []


def test_yes_never_asks_also_in_a_terminal(box, save):
    assert save("-y", answer=True)["not_captured"] == ["default browser"]
    assert save.asked == []


def test_a_refused_save_changes_nothing(box, save, monkeypatch):
    def refuse(*a, **k):
        raise dotrepo.RepoError("a secret")

    monkeypatch.setattr(dotrepo, "save", refuse)
    with pytest.raises(dotrepo.RepoError):
        save(answer=True)
    assert not _file(box).exists()
    assert _found(box) == [("default browser", "brave", "chrome")]
