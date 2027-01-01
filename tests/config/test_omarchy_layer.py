"""Spec 0034: the shipped Omarchy layer, checked against what a real install has (the VM's package list)."""

from __future__ import annotations

from dataclasses import replace

from dotsmith.core.config import Profile, gaps, load, resolve
from dotsmith.host import layout
from dotsmith.tasks import unknown_skips
from tests.conftest import FIXTURES

SHIPPED = set((FIXTURES / "omarchy" / "pacman-Qqe").read_text().split())
LAYER = load(layout.config_file(layout.REPO), repo=layout.REPO, family="omarchy")
EVERYTHING = Profile(personas=tuple(LAYER.personas), bundles=tuple(LAYER.bundles))


def _resolved(profile: Profile = EVERYTHING):
    return resolve(replace(LAYER, profile=profile), nvidia_gpu=True, family="omarchy")


def test_only_bash_is_set_up():
    assert LAYER.shells.install == ("bash",)
    assert not {"fish", "zsh"} & set(_resolved().packages)


def test_what_it_removes_was_really_preinstalled():
    assert set(LAYER.omarchy.remove.packages) <= SHIPPED


def test_nothing_it_keeps_or_installs_is_also_removed():
    assert not set(_resolved(Profile()).packages) & set(LAYER.omarchy.remove.packages)


def test_no_tool_comes_from_both_pacman_and_mise():
    config = _resolved()
    names = {"yq": "go-yq", "delta": "git-delta"}
    both = [tool for tool in config.tools if names.get(tool, tool) in config.packages]
    assert both == ["python"]  # the python toolset's newest version beside the system's own


def test_exactly_these_apps_need_the_users_word():
    """A new app without an Omarchy source has to be a decision, not an accident."""
    found = gaps(replace(LAYER, profile=EVERYTHING), "omarchy", nvidia_gpu=True)
    names = sorted(line.split()[1].rstrip(":") for line in found)
    assert names == ["protonup-qt"]


def test_no_gpu_toolkit_or_path_is_added():
    config = _resolved()
    assert not config.nvidia.cuda and not any("cuda" in p for p in config.path)


def test_every_skipped_task_exists():
    assert unknown_skips(LAYER) == []


def test_pacmans_cache_and_the_logs_stay_where_omarchy_has_them():
    assert not {"/var/cache", "/var/log"} & set(LAYER.snapshots.exclude)
    assert {"/var/lib/docker", "/var/lib/ollama"} <= set(LAYER.snapshots.exclude)


def test_a_saved_window_manager_is_not_linked():
    """A profile from another machine can still say `wm: sway`; Omarchy has its own window manager."""
    config = _resolved(replace(EVERYTHING, wm="sway"))
    assert "sway" not in config.modules and not config.sway.enabled
