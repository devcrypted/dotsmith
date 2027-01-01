"""Spec 0035: what runs after `omarchy update`. It may never fail, ask or wait."""

from __future__ import annotations

import json

import pytest

from dotsmith.commands import after_update
from dotsmith.core.config import Config, Omarchy
from dotsmith.host import system
from dotsmith.pkg.pacman import Pacman
from dotsmith.tasks import Change
from tests.dotsmith.tasks.test_overlays import OMARCHY


@pytest.fixture
def ctx(make_ctx, monkeypatch):
    ctx = make_ctx(Config(packages=("fzf", "jq"), omarchy=Omarchy()))
    ctx.facts, ctx.pm = OMARCHY, Pacman(OMARCHY)
    monkeypatch.setattr(ctx.pm, "missing", lambda names: [n for n in names if n == "fzf"], raising=False)
    return ctx


def test_it_repairs_files_and_only_names_packages(ctx, monkeypatch):
    done = []
    monkeypatch.setattr(after_update, "_changes", lambda c: [Change("add the block", lambda: done.append(1))])
    lines = after_update.run(ctx)
    assert done == [1]
    assert any("add the block" in line for line in lines)
    assert any("fzf" in line and "dots apply" in line for line in lines)


def test_nothing_to_do_says_nothing(ctx, monkeypatch):
    monkeypatch.setattr(after_update, "_changes", lambda c: [])
    monkeypatch.setattr(ctx.pm, "missing", lambda names: [])
    assert after_update.run(ctx) == []


def test_one_failed_repair_does_not_stop_the_others(ctx, monkeypatch):
    done = []

    def broken():
        raise OSError("disk full")

    changes = [Change("first", broken), Change("second", lambda: done.append(1))]
    monkeypatch.setattr(after_update, "_changes", lambda c: changes)
    lines = after_update.run(ctx)
    assert done == [1] and any("disk full" in line for line in lines)


def test_a_password_is_never_asked_for(monkeypatch):
    monkeypatch.setenv(system.NO_SUDO, "1")
    monkeypatch.setattr(system.subprocess, "run", lambda *a, **k: pytest.fail("sudo was called"))
    with pytest.raises(system.CommandError):
        system._Sudo().ensure()


@pytest.mark.parametrize("broken", ["config", "task"])
def test_the_command_always_succeeds(repo, monkeypatch, capsys, broken):
    from dotsmith.cli import main as cli

    (repo / "profile.yaml").write_text("profile: {role: desktop}\n")
    if broken == "config":
        cli.layout.config_file(repo).write_text("no: [valid\n")
    else:
        monkeypatch.setattr(after_update, "run", lambda ctx: 1 / 0)
    code = cli.main(["after-update", "--config", str(cli.layout.config_file(repo))])
    assert code == 0
    assert "dotsmith" in capsys.readouterr().out


def test_json_is_one_document(repo, monkeypatch, capsys):
    from dotsmith.cli import main as cli

    (repo / "profile.yaml").write_text("profile: {role: desktop}\n")
    monkeypatch.setattr(after_update, "run", lambda ctx: ["a line"])
    assert cli.main(["after-update", "--json", "--config", str(cli.layout.config_file(repo))]) == 0
    assert json.loads(capsys.readouterr().out) == {"messages": ["a line"]}
