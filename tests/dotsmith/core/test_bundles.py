"""App categories, bundles and the bigger catalogue (spec 0013)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from conftest import FIXTURES

from dotsmith.core import presets
from dotsmith.core.config import ConfigError, Profile, load, resolve
from dotsmith.host import layout

REPO = layout.REPO
CATEGORIES = {
    "browsers",
    "development",
    "terminals",
    "containers",
    "communication",
    "productivity",
    "media",
    "system",
    "ai",
}
BEFORE = json.loads((FIXTURES / "app_selection_before_0013.json").read_text())


def _config(**kw):
    return load(layout.config_file(REPO), repo=REPO, **kw)


def _local(tmp_path, text):
    local = tmp_path / "config.local.yaml"
    local.write_text(text)
    return load(layout.config_file(REPO), local, repo=REPO)


def test_nine_categories_and_every_app_has_one():
    config = _config()
    assert set(config.categories) == CATEGORIES
    assert {a.category for a in config.apps.values()} <= CATEGORIES
    assert all(a.category for a in config.apps.values())


def test_four_bundles_naming_only_real_apps():
    config = _config()
    assert set(config.bundles) == {"essentials", "developer", "creator", "gaming"}
    for bundle in config.bundles.values():
        assert bundle.about and bundle.apps and set(bundle.apps) <= set(config.apps)


def test_unknown_category_is_a_config_error_and_a_removed_app_leaves_its_bundles(tmp_path):
    with pytest.raises(ConfigError, match=r"apps\.zed\.category"):
        _local(tmp_path, "apps: {zed: {category: games}}")
    # `apps: {timeshift: null}` (config/cloud.yaml does this) must not break the bundle that lists it.
    config = _local(tmp_path, "apps: {timeshift: null}")
    assert "timeshift" not in resolve(config, nvidia_gpu=False, family="debian").apps


def test_a_config_without_bundles_installs_every_app_that_fits(tmp_path):
    config = _local(tmp_path, "bundles: null\nprofile: {role: desktop, heavy: true}\n")
    apps = resolve(config, nvidia_gpu=False, family="debian").apps
    assert {"vlc", "steam", "slack"} <= set(apps)  # no bundles: the older rule


def test_the_catalogue_grew_to_40_to_60_popular_apps():
    assert 40 <= len(_config().apps) <= 60


@pytest.mark.parametrize("case", sorted(BEFORE))
def test_existing_machines_get_exactly_what_they_got_before(case):
    """The default bundles hold every app that installed before 0013 (spec 0013)."""
    name, family, gpu = case.split("/")
    found = presets.available([layout.presets_dir(REPO)])
    config = _config(preset=found[name]) if name != "default" else _config()
    if config.profile is None:
        config = replace(config, profile=Profile())
    assert sorted(resolve(config, nvidia_gpu=gpu == "gpu", family=family).apps) == BEFORE[case]


def test_a_machine_gets_bundles_plus_persona_apps_plus_added_minus_skipped(tmp_path):
    profile = (
        "profile: {role: desktop, heavy: true, docker: true, gpu: false, personas: [node],"
        " bundles: [creator], add_apps: [vlc], skip_apps: [gimp]}\n"
    )
    apps = set(resolve(_local(tmp_path, profile), nvidia_gpu=False, family="debian").apps)
    assert {"obs-studio", "krita", "vlc", "doppler", "claude-code"} <= apps  # creator, added, persona
    assert "gimp" not in apps and "brave" not in apps and "steam" not in apps  # skipped, not chosen


def test_bundles_and_added_apps_have_flags():
    from dotsmith.cli import main as cli

    args = cli._parse(["plan", "--bundles", "essentials,gaming", "--add-apps", "vlc"])
    assert args.bundles == ["essentials", "gaming"] and args.add_apps == ["vlc"]


def test_onboarding_asks_which_bundles(tmp_path):
    import io

    from conftest import FACTS

    from dotsmith.commands import onboard
    from dotsmith.commands.onboard import Hardware

    hw = Hardware(ram_gb=32, cpus=8, desktop=True, gpu="")
    profile = onboard.onboard(
        _config(), FACTS, given={}, tty=io.StringIO("creator gaming\n"), hw=hw, only=frozenset({"bundles"})
    )
    assert profile.bundles == ("creator", "gaming")


def test_x86_only_sources_declare_it():
    apps = _config().apps
    for name in ("slack", "discord", "zoom", "spotify", "steam", "lutris", "bruno"):
        assert apps[name].requires.get("arch") == ("amd64",), name


def test_the_catalogue_carries_categories_and_bundles_for_the_website():
    from dotsmith.core.catalog import build

    data = build(REPO)
    assert data["categories"]["media"] == "Media & graphics"
    assert "steam" in data["bundles"]["gaming"]["apps"]
    assert data["linux"]["apps"]["vlc"]["category"] == "media"
