"""Spec 0034: Omarchy is recognised, and other Arch systems are refused."""

from __future__ import annotations

import pytest

from dotsmith.host import system
from dotsmith.host.system import UnsupportedSystem, detect
from tests.conftest import FIXTURES

OS_RELEASE = FIXTURES / "omarchy" / "os-release"


def test_omarchys_own_os_release_is_enough(tmp_path):
    facts = detect(OS_RELEASE, omarchy=tmp_path / "missing")
    assert (facts.family, facts.distro, facts.distro_id, facts.version) == (
        "omarchy",
        "omarchy",
        "omarchy",
        "4",
    )
    assert facts.pm_name == "pacman"
    assert facts.rule_facts()["distro"] == "omarchy"
    assert facts.pretty.startswith("omarchy 4 ")


def test_an_arch_os_release_with_omarchys_folder_is_omarchy(tmp_path):
    release = tmp_path / "os-release"
    release.write_text("ID=arch\n")
    (tmp_path / "omarchy").mkdir()
    assert detect(release, omarchy=tmp_path / "omarchy").distro_id == "omarchy"


@pytest.mark.parametrize("text", ["ID=arch\n", "ID=endeavouros\nID_LIKE=arch\n"])
def test_plain_arch_is_refused_and_told_why(tmp_path, text):
    release = tmp_path / "os-release"
    release.write_text(text)
    with pytest.raises(UnsupportedSystem, match="Omarchy is the only Arch system"):
        detect(release, omarchy=tmp_path / "missing")


def test_omarchys_folder_does_not_turn_another_system_into_omarchy(tmp_path):
    release = tmp_path / "os-release"
    release.write_text("ID=fedora\nVERSION_ID=43\n")
    (tmp_path / "omarchy").mkdir()
    assert detect(release, omarchy=tmp_path / "omarchy").family == "fedora"


def test_dpkg_is_not_asked_for_the_architecture(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(system, "output", lambda argv, **kw: calls.append(argv[0]) or "")
    detect(OS_RELEASE, omarchy=tmp_path)
    assert "dpkg" not in calls


def test_a_sudo_that_needs_no_password_is_not_asked_for_one(monkeypatch):
    """`sudo -v` can ask even when every command is allowed without a password."""
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return system.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(system.subprocess, "run", run)
    fresh = system._Sudo()
    fresh.ensure()
    fresh.stop()
    assert calls == [["sudo", "-n", "true"]]


def test_omarchys_commands_get_the_path_they_need_outside_its_shell(monkeypatch):
    """Over ssh, from a service or an AI assistant, nothing has set OMARCHY_PATH and `omarchy update` fails."""
    monkeypatch.delenv("OMARCHY_PATH", raising=False)
    system.prepare("fedora")
    assert "OMARCHY_PATH" not in system.os.environ
    system.prepare("omarchy")
    assert system.os.environ["OMARCHY_PATH"] == str(system.OMARCHY)
    monkeypatch.setenv("OMARCHY_PATH", "/home/ada/omarchy")  # a developer's own checkout
    system.prepare("omarchy")
    assert system.os.environ["OMARCHY_PATH"] == "/home/ada/omarchy"
