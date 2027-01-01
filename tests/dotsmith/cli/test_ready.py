"""Spec 0037: an environment from an older version lacks Click; the command repairs it or says how."""

from __future__ import annotations

import subprocess
import sys

import pytest

from dotsmith.cli import main as cli
from dotsmith.cli import ready
from dotsmith.core.completion import ASKING


@pytest.fixture
def old(monkeypatch, tmp_path):
    """An environment made by `uv tool install`, without Click until something is installed."""
    ran = []
    (tmp_path / "uv-receipt.toml").touch()
    monkeypatch.delenv("_ARGCOMPLETE", raising=False)
    monkeypatch.delenv(ASKING, raising=False)
    monkeypatch.setattr(ready.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(ready, "lacking", lambda: not ran)
    monkeypatch.setattr(ready.subprocess, "run", lambda argv, **kw: ran.append(argv))
    monkeypatch.setattr(ready.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(cli, "main", lambda argv=None: 0)
    return ran


def test_the_missing_library_is_added_and_the_command_goes_on(old, capsys):
    assert ready.start(["plan"]) == 0
    (argv,) = old
    assert argv[:3] == ["/bin/uv", "pip", "install"] and sys.executable in argv
    assert any(a.startswith("click>=") for a in argv)
    assert not capsys.readouterr().out  # standard output may be a JSON document


def test_without_a_network_it_says_what_to_run(old, monkeypatch, capsys):
    def fail(argv, **kw):
        raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(ready.subprocess, "run", fail)
    assert ready.start(["plan"]) == 2
    assert "/bin/uv pip install" in capsys.readouterr().err


def test_the_systems_python_is_left_to_install_sh(old, tmp_path, capsys):
    (tmp_path / "uv-receipt.toml").unlink()
    assert ready.start(["plan"]) == 2 and not old
    assert "install.sh" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["_ARGCOMPLETE", ASKING])
def test_tab_never_installs_or_starts_anything(old, monkeypatch, name):
    monkeypatch.setenv(name, "1")
    monkeypatch.setattr(cli, "main", lambda argv=None: pytest.fail("started"))
    assert ready.start([]) == 0 and not old
