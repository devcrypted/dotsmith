"""Spec 0034: names, sources and the config layer for Omarchy."""

from __future__ import annotations

from dataclasses import replace

import pytest

from dotsmith.core.config import (
    App,
    Config,
    ConfigError,
    Named,
    Omarchy,
    Profile,
    Script,
    gaps,
    load,
    resolve,
)
from dotsmith.host import layout


def _resolve(config: Config) -> Config:
    return resolve(replace(config, profile=Profile()), nvidia_gpu=False, family="omarchy")


def _apps(omarchy: Omarchy | None = None, **apps: App) -> Config:
    return Config(apps=apps, omarchy=omarchy or Omarchy())


@pytest.fixture
def repo(tmp_path):
    for path, text in {
        layout.config_file(tmp_path): "packages: [git]\ntools: {fzf: latest, hugo: latest}\n",
        layout.family_config(tmp_path, "omarchy"): "tools: {fzf: null}\nskip_tasks: [swap]\n",
    }.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


def test_the_familys_layer_is_read_only_on_that_family(repo):
    base = layout.config_file(repo)
    assert load(base, repo=repo).tools == {"fzf": "latest", "hugo": "latest"}
    assert load(base, repo=repo, family="fedora").skip_tasks == ()
    there = load(base, repo=repo, family="omarchy")
    assert there.tools == {"hugo": "latest"}
    assert there.skip_tasks == ("swap",)


def test_the_users_own_layer_wins_over_ours(repo):
    mine = layout.user_family_config(repo, "omarchy")
    mine.parent.mkdir(parents=True)
    mine.write_text("skip_tasks: []\n")
    layout.user_config(repo).write_text("tools: {hugo: '0.150'}\n")
    config = load(layout.config_file(repo), repo=repo, family="omarchy")
    assert config.skip_tasks == ()
    assert config.tools == {"hugo": "0.150"}


def test_a_package_can_name_pacman_only(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("packages: [{pacman: base-devel}]\n")
    assert load(path).packages == (Named(pacman="base-devel"),)


def test_pacman_names_are_used_and_a_missing_one_is_reported():
    config = Config(packages=("git", Named(apt="a", dnf="b", pacman="c"), Named(apt="x", dnf="y")))
    assert _resolve(config).packages == ("git", "c")
    assert gaps(config, "omarchy", nvidia_gpu=False) == [
        "package x: no pacman name (use an empty string to leave it out on purpose)"
    ]


def test_what_keep_lists_is_installed_too():
    assert _resolve(Config(packages=("git",), omarchy=Omarchy(keep=("fzf",)))).packages == ("git", "fzf")


def test_an_app_gets_one_source_and_pacman_is_first():
    app = App(
        pacman=("zed",), mise={"zed": "latest"}, flatpak="dev.zed.Zed", script=Script("zed", "https://x")
    )
    config = _resolve(_apps(zed=app))
    assert config.packages == ("zed",)
    assert config.tools == {}
    assert config.apps["zed"].script is None
    assert config.apps["zed"].flatpak == ""


def test_debian_sources_never_reach_omarchy():
    app = App(apt=("code",), dnf=("code",))
    config = _apps(code=app)
    assert _resolve(config).apps == {}
    assert gaps(config, "omarchy", nvidia_gpu=False) == [
        "app code: no source for omarchy (add pacman, aur, mise or script)"
    ]


def test_mise_and_then_a_script_are_the_fallbacks():
    script = Script("y", "https://example.com/y")
    config = _resolve(_apps(x=App(mise={"x": "latest"}, script=script), y=App(script=script)))
    assert config.tools == {"x": "latest"}
    assert config.apps["x"].script is None
    assert config.apps["y"].script == script


def test_the_aur_and_flathub_need_the_users_word():
    app = App(aur=("todoist-appimage",), flatpak="com.todoist.Todoist")
    config = _apps(todoist=app)
    assert _resolve(config).apps == {}
    (gap,) = gaps(config, "omarchy", nvidia_gpu=False)
    assert "omarchy: {sources: {todoist: aur}}" in gap

    allowed = _resolve(_apps(Omarchy(sources={"todoist": "aur"}), todoist=app)).apps["todoist"]
    assert (allowed.aur, allowed.flatpak) == (("todoist-appimage",), "")
    allowed = _resolve(_apps(Omarchy(sources={"todoist": "flatpak"}), todoist=app)).apps["todoist"]
    assert (allowed.aur, allowed.flatpak) == ((), "com.todoist.Todoist")


def test_a_source_an_app_does_not_have_is_an_error(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("apps: {x: {pacman: [x]}}\nomarchy: {sources: {x: aur}}\n")
    with pytest.raises(ConfigError, match=r"omarchy\.sources\.x"):
        load(path)


def test_an_unknown_task_cannot_be_skipped(repo):
    from dotsmith.tasks import TASKS, unknown_skips

    config = load(layout.config_file(repo), repo=repo, family="omarchy")
    assert unknown_skips(config) == []
    assert unknown_skips(replace(config, skip_tasks=("swpa",))) == ["swpa"]
    assert {t.name for t in TASKS} >= {"debloat", "keep", "defaults"}
