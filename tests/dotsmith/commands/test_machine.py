"""Spec 0036: what `doctor` says about the machine, and the weekly reminder."""

from __future__ import annotations

import yaml

from dotsmith.commands import machine
from dotsmith.core import paths
from dotsmith.core.config import Config, Doctor, Omarchy
from dotsmith.host import layout
from tests.conftest import write
from tests.dotsmith.tasks.test_overlays import OMARCHY

GB = 1024**3
DU = "\n".join(
    f"{int(size * GB)}\t{path}"
    for size, path in (
        (60, "/"),
        (30, "/var"),
        (29, "/var/lib"),
        (20, "/var/lib/models"),
        (18, "/var/lib/models/blobs"),
        (6, "/var/lib/pacman"),
        (12, "/usr"),
        (9, "/usr/lib"),
        (7, "/opt/big"),
        (1, "/srv"),
    )
)


def test_large_folders_are_the_most_specific_ones_and_never_the_system():
    assert machine.large(DU, Doctor()) == {"/var/lib/models/blobs": 18}
    assert machine.large(DU, Doctor(large_gb=19)) == {"/var/lib/models": 20}
    assert machine.large(DU, Doctor(large_gb=100)) == {}
    assert machine.large("garbage\n\nx\t/var/x", Doctor()) == {}


def test_a_folder_is_kept_out_for_this_machine_or_for_all(make_ctx):
    ctx = make_ctx(Config())
    local = write(paths.machine_dir() / "config.local.yaml", "# mine\nupgrade: false # slow line\n")
    machine.exclude(ctx, "/var/lib/models", everywhere=False)
    text = local.read_text()
    assert "# slow line" in text  # comments survive
    assert yaml.safe_load(text) == {"upgrade": False, "snapshots": {"exclude": {"/var/lib/models": {}}}}
    machine.exclude(ctx, "/srv/big", everywhere=False)
    assert set(yaml.safe_load(local.read_text())["snapshots"]["exclude"]) == {"/var/lib/models", "/srv/big"}
    machine.exclude(ctx, "/var/lib/models", everywhere=True)
    shared = yaml.safe_load(layout.user_config(ctx.repo).read_text())
    assert shared == {"snapshots": {"exclude": {"/var/lib/models": {}}}}


def _checks(ctx, monkeypatch, **given):
    defaults = {"_folders": lambda c, ask: {}, "_pending": lambda c: [], "_commands": lambda c: []}
    for name, value in (defaults | given).items():
        monkeypatch.setattr(machine, name, value)
    monkeypatch.setattr(ctx.pm, "missing", lambda names: [])
    return machine.doctor(ctx)


def test_each_problem_says_how_to_fix_it(make_ctx, monkeypatch):
    ctx = make_ctx(Config(omarchy=Omarchy()))
    ctx.facts = OMARCHY
    report = _checks(ctx, monkeypatch)
    assert all(c["ok"] and c["fix"] == "" for c in report["checks"])
    report = _checks(
        ctx,
        monkeypatch,
        _folders=lambda c, ask: {"/srv/big": 9},
        _pending=lambda c: ["add a block"],
        _commands=lambda c: ["omarchy-pkg-add"],
    )
    bad = {c["name"]: c["fix"] for c in report["checks"] if not c["ok"]}
    assert "dots apply" in bad["your settings are loaded"]
    assert "omarchy-pkg-add" in bad["Omarchy's commands"]
    assert "/srv/big" in bad["no large folder in snapshots"]
    assert all(set(c) == {"name", "ok", "fix"} for c in report["checks"])


def test_large_folders_without_sudo_are_a_note_not_a_failure(make_ctx, monkeypatch):
    ctx = make_ctx(Config())
    report = _checks(ctx, monkeypatch, _folders=lambda c, ask: None)
    assert "no large folder in snapshots" not in {c["name"] for c in report["checks"]}
    assert any("password" in n for n in report["notes"])


def test_alias_clashes_are_for_information(make_ctx, monkeypatch, tmp_path):
    aliases = write(tmp_path / "aliases", "alias g='git'\n  alias cd=\"zd\"\nalias x='y'\n")
    ctx = make_ctx(Config(aliases={"g": "git", "cd": "z"}, omarchy=Omarchy(aliases=str(aliases))))
    ctx.facts = OMARCHY
    report = _checks(ctx, monkeypatch)
    assert [n for n in report["notes"] if "alias" in n] == ["the alias `cd` is yours (z), not Omarchy's (zd)"]
    assert all(c["ok"] for c in report["checks"])


def test_the_reminder_shows_at_most_once_in_seven_days(make_ctx, monkeypatch):
    ctx = make_ctx(Config())
    machine.remember_large({"/srv/big": 9})
    day = 24 * 3600
    assert machine.reminder(ctx, now=100 * day) == [
        "1 large folder is in your system snapshots: `dots doctor`"
    ]
    assert machine.reminder(ctx, now=106 * day) == []
    assert machine.reminder(ctx, now=107 * day + 1) != []
    ctx.config = Config(reminders=False)
    assert machine.reminder(ctx, now=200 * day) == []


def test_nothing_to_say_does_not_use_up_the_week(make_ctx):
    ctx = make_ctx(Config())
    assert machine.reminder(ctx, now=1e9) == []
    machine.remember_large({"/srv/big": 9})
    assert machine.reminder(ctx, now=1e9 + 60) != []
