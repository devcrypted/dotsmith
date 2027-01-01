"""Spec 0034: the pacman backend."""

from __future__ import annotations

from dataclasses import replace

import pytest

from dotsmith.core.config import Config
from dotsmith.host import system
from dotsmith.pkg import pacman
from dotsmith.pkg.pacman import Pacman
from dotsmith.pkg.pm import package_manager
from tests.conftest import FACTS

OMARCHY = replace(FACTS, distro="omarchy", distro_id="omarchy", family="omarchy", codename="", version="4")


@pytest.fixture
def ran(monkeypatch):
    calls: list[tuple[list[str], dict]] = []
    monkeypatch.setattr(pacman, "run", lambda argv, **kw: calls.append((list(argv), kw)))
    return calls


def test_omarchy_gets_pacman():
    assert isinstance(package_manager(OMARCHY), Pacman)


def test_missing_keeps_the_order_and_knows_providers(monkeypatch):
    """`pacman -T` prints what nothing installed provides, so `ttf-x` is met by `ttf-x-basic`."""
    asked = []

    def output(argv, **kw):
        asked.append(argv)
        return "jq\nfd\n"

    monkeypatch.setattr(pacman, "output", output)
    assert Pacman(OMARCHY).missing(["jq", "git", "fd", "jq"]) == ["jq", "fd"]
    assert asked == [["pacman", "-T", "jq", "git", "fd"]]


def test_nothing_asked_means_nothing_missing(monkeypatch):
    monkeypatch.setattr(pacman, "output", lambda *a, **k: pytest.fail("pacman -T without names"))
    assert Pacman(OMARCHY).missing([]) == []
    assert Pacman(OMARCHY).installed([]) == set()


def test_install_never_refreshes_the_lists_alone(ran):
    """`-Sy` without `-u` is a partial upgrade, which breaks Arch systems."""
    Pacman(OMARCHY).install(["jq", "fd"])
    assert ran == [(["omarchy", "pkg", "add", "jq", "fd"], {"calls_sudo": True})]


def test_reinstall_asks_pacman_itself(ran):
    """Omarchy's command skips what is installed."""
    Pacman(OMARCHY).install(["jq"], reinstall=True)
    assert ran[0][0] == ["pacman", "-S", "--noconfirm", "--", "jq"]


def test_remove_goes_through_omarchy(ran):
    Pacman(OMARCHY).remove(["aether"])
    assert ran == [(["omarchy", "pkg", "drop", "aether"], {"calls_sudo": True})]


def test_upgrade_is_omarchys_own_update_in_the_terminal(ran, monkeypatch):
    """`omarchy update` opens its own terminal, where sudo asks again: the prompt must be seen."""
    monkeypatch.delenv(system.NO_SUDO, raising=False)
    Pacman(OMARCHY).upgrade()
    assert ran == [(["omarchy", "update", "-y"], {"interactive": True, "calls_sudo": False})]


def test_upgrade_never_asks_when_nobody_is_there(ran, monkeypatch):
    monkeypatch.setenv(system.NO_SUDO, "1")
    Pacman(OMARCHY).upgrade()
    assert ran[0][1]["calls_sudo"] is True  # run() then fails at once instead of waiting


def test_the_package_lists_are_left_to_omarchy(ran):
    pm = Pacman(OMARCHY)
    pm.update()
    assert ran == []
    assert pm.declared(Config()) == {}


def test_reasons_are_read_and_changed(monkeypatch, ran):
    monkeypatch.setattr(pacman, "output", lambda argv, **kw: "jq\n" if argv == ["pacman", "-Qqd"] else "")
    pm = Pacman(OMARCHY)
    assert pm.leftovers(["jq", "fd"]) == ["jq"]
    pm.mark_wanted(["jq"])
    assert ran == [(["pacman", "-D", "--asexplicit", "--", "jq"], {"root": True})]
