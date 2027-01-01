"""Spec 0036: with --json every command prints one document, never asks, and keeps its exit code."""

from __future__ import annotations

import argparse
import json

import pytest

from dotsmith.cli import main as cli
from dotsmith.commands import onboard
from dotsmith.commands import repo as dotrepo
from dotsmith.host import layout
from dotsmith.tasks.base import Change


def _forbidden(*a, **k):
    raise AssertionError("asked a question")


def _run(repo, capsys, *argv):
    code = cli.main([*argv, "--json", "--config", str(layout.config_file(repo))])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def machine(repo, monkeypatch, tmp_path):
    (tmp_path / "home").mkdir(exist_ok=True)
    monkeypatch.setattr(cli, "TASKS", ())
    monkeypatch.setattr(
        dotrepo, "save", lambda *a, **k: {"committed": [], "outside_user": [], "pushed": False, "login": ""}
    )
    monkeypatch.setattr(dotrepo, "init", lambda *a, **k: {"created": []})
    monkeypatch.setattr(
        dotrepo, "update", lambda *a, **k: {"merged": 0, "from": "origin/main", "older_copy": False}
    )
    monkeypatch.setattr(dotrepo, "check", lambda *a, **k: {"ok": True, "findings": ""})
    monkeypatch.setattr(onboard._Asker, "_ask", _forbidden)
    return repo


COMMANDS = [c for c in cli.COMMANDS if c != "cloud"]  # apply by another name; it writes a VM's config


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_gives_one_document(machine, capsys, monkeypatch, command):
    """With nothing else on the line: some work, some say what is missing. All answer in JSON."""
    if command == "catalog":  # it prints this repo's own data
        monkeypatch.setattr(cli, "REPO", layout.REPO)
    code, document = _run(machine, capsys, command)
    assert code in (0, 1, 2)
    assert isinstance(document, dict) and document
    if code == 2:
        assert document["error"]


def test_a_failure_names_its_error(machine, capsys):
    code, document = _run(machine, capsys, "apply", "--only", "nonsense")
    assert code == 2 and "nonsense" in document["error"]


def test_status_lists_each_task(repo, capsys, monkeypatch):
    class Fake(cli.Task):
        name = "fake"
        summary = "x"

        def plan(self, ctx):
            return [cli.Change("add a thing", lambda: None)]

    monkeypatch.setattr(cli, "TASKS", (Fake(),))
    code, document = _run(repo, capsys, "status")
    assert code == 0
    assert document["tasks"] == [{"task": "fake", "status": "pending", "detail": "1 pending"}]


def test_a_failed_change_carries_its_error(repo, capsys, monkeypatch):
    def broken():
        raise OSError("disk full")

    class Fake(cli.Task):
        name = "fake"
        summary = "x"

        def plan(self, ctx):
            return [cli.Change("add a thing", broken)]

    monkeypatch.setattr(cli, "TASKS", (Fake(),))
    code, document = _run(repo, capsys, "apply", "--yes")
    assert code == 1
    assert document["changes"][0]["status"] == "failed" and "disk full" in document["changes"][0]["error"]


def test_the_profile_is_not_written_by_a_look_at_the_machine(repo, capsys):
    _run(repo, capsys, "doctor")
    assert not (repo / "profile.yaml").exists()


def test_doctor_looks_again_after_it_moved_a_folder(make_ctx, monkeypatch):
    """What was just put right is not reported, or remembered, as wrong."""
    large, moved = {"/srv/big": 6}, []
    monkeypatch.setattr(cli.repo, "doctor", lambda _repo: {"checks": []})
    monkeypatch.setattr(cli, "_context", lambda _args: make_ctx())
    monkeypatch.setattr(cli.onboard, "terminal", lambda: object())
    monkeypatch.setattr(cli.machine, "_folders", lambda _ctx, _ask: {} if moved else large)
    change = Change("move it", lambda: moved.append(1))
    monkeypatch.setattr(cli.machine, "offer", lambda _ctx, _folders, _yes: [change])
    result = cli._doctor(argparse.Namespace(json=False, yes=False))
    assert moved and result["large"] == {}
    assert next(c for c in result["checks"] if c["name"] == "no large folder in snapshots")["ok"]
    assert len({c["name"] for c in result["checks"]}) == len(result["checks"])
