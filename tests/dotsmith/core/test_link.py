"""The link is the config (spec 0014): parsing, refusing, and what a run keeps."""

from __future__ import annotations

import argparse
import io

import pytest
from conftest import run_cli, saved_profile

from dotsmith.commands import onboard
from dotsmith.core import link
from dotsmith.core.link import LinkError
from dotsmith.host import layout


def test_every_key_parses():
    parsed = link.parse(
        "preset=fullstack-developer&role=server&harden=standard&gpu=1&docker=0&heavy=1"
        "&personas=node,python&bundles=essentials,creator&apps=+vlc,-zed"
        "&os=fedora&hybrid=1&arch=amd64&machine=laptop"
        "&set.snapshots.keep.weekly=3&set.swap.size=4G&set.nvidia.flavor=open&set.prompt=builtin"
    )
    assert parsed.answers == {
        "preset": "fullstack-developer",
        "role": "server",
        "harden": "standard",
        "gpu": True,
        "docker": False,
        "heavy": True,
        "personas": ["node", "python"],
        "bundles": ["essentials", "creator"],
        "add_apps": ["vlc"],
        "skip_apps": ["zed"],
    }
    assert parsed.declared == {"os": "fedora", "hybrid": "1", "arch": "amd64", "machine": "laptop"}
    assert parsed.settings == {
        "snapshots": {"keep": {"weekly": 3}},
        "swap": {"size": "4G"},
        "nvidia": {"flavor": "open"},
        "prompt": "builtin",
    }


def test_a_gpu_type_declares_hardware_and_answers_the_driver_question():
    assert link.parse("gpu=nvidia-legacy").answers == {"gpu": True}
    assert link.parse("gpu=nvidia-legacy").declared == {"gpu": "nvidia-legacy"}
    assert link.parse("gpu=amd").answers == {"gpu": False}


def test_the_empty_link_and_none_lists():
    assert link.parse("").answers == {}
    assert link.parse("personas=none&bundles=none").answers == {"personas": [], "bundles": []}


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ("colour=red", "unknown key 'colour'"),
        ("role=laptop", "role: expected desktop or server"),
        ("gpu=maybe", "gpu: expected"),
        ("set.sudo_nopasswd=true", "set.sudo_nopasswd can't be set from a link"),
        ("set.user.name=Ada", "set.user.name can't be set from a link"),
        ("set.snapshots.keep.weekly=lots", "set.snapshots.keep.weekly: expected a whole number"),
        ("set.swap.size=4T", "set.swap.size: expected auto or a size"),
        ("apps=vlc", r"apps: each name starts with \+ or -"),
        ("personas=Node!", "characters"),
    ],
)
def test_unknown_keys_bad_values_and_refused_settings_are_errors(query, message):
    with pytest.raises(LinkError, match=message):
        link.parse(query)


@pytest.mark.parametrize(
    "hostile",
    [
        "preset='x'",
        'preset="x"',
        "preset=$(id)",
        "preset=x;rm",
        "preset=x`id`",
        "preset=x\nrm",
        "preset=a b",
        "a" * 2049,
    ],
)
def test_hostile_links_are_refused_before_anything_else(hostile):
    with pytest.raises(LinkError):
        link.parse(hostile)


def test_flags_typed_on_the_command_line_win_over_the_link():
    args = argparse.Namespace(role="desktop", personas=None, preset=None, add_apps=None, skip_apps=None)
    link.apply(link.parse("role=server&personas=node&preset=minimal-server&apps=+vlc"), args)
    assert args.role == "desktop"  # typed: kept
    assert args.personas == ["node"] and args.preset == "minimal-server" and args.add_apps == ["vlc"]


def test_declared_hardware_that_differs_is_reported_and_detected_wins():
    from dataclasses import replace

    from conftest import FACTS

    from dotsmith.host.hardware import Hardware

    facts = replace(FACTS, distro_id="linuxmint", hardware=Hardware(gpu="nvidia", laptop=False))
    notes = link.mismatches(link.parse("os=fedora&gpu=amd&machine=desktop").declared, facts)
    assert notes == [
        "link said os=fedora; this machine is mint: using what is here",
        "link said gpu=amd; this machine has nvidia: using what is here",
    ]


# A run with a link, end to end through the CLI (the `repo` fixture in conftest: a temp repo, no tty).


def test_a_link_sets_the_answers_and_keeps_its_settings_for_later_runs(repo):
    ctx = run_cli(repo, "plan", "-y", "--link", "role=server&personas=node&set.prompt=builtin")
    assert ctx.config.profile.role == "server" and ctx.config.profile.personas == ("node",)
    assert ctx.config.prompt == "builtin"  # the advanced setting applies now...
    later = run_cli(repo, "plan", "-y")  # ...and on the next run without the link
    assert later.config.prompt == "builtin" and later.config.profile.personas == ("node",)
    assert saved_profile(repo)["prompt"] == "builtin"


def test_saving_the_profile_again_keeps_the_links_settings(repo):
    run_cli(repo, "plan", "-y", "--link", "set.prompt=builtin")
    run_cli(repo, "setup", "-y", "--role", "desktop")  # rewrites profile.yaml
    assert saved_profile(repo)["prompt"] == "builtin" and saved_profile(repo)["profile"]["role"] == "desktop"


def test_a_bad_link_stops_before_anything(repo, capsys):
    from dotsmith.cli import main as cli

    assert cli.main(["--config", str(layout.config_file(repo)), "plan", "-y", "--link", "preset=$(id)"]) == 2
    assert "characters a setup link never has" in capsys.readouterr().err
    assert not (repo / "profile.yaml").exists()


def test_ram_is_declared_hardware_and_the_hardware_link_parses_back():
    from dotsmith.host.hardware import Hardware, link_query

    hw = Hardware(gpu="nvidia", hybrid=True, laptop=True, arch="amd64", ram_gb=16)
    parsed = link.parse(link_query(hw, os="fedora"))
    assert parsed.declared == {
        "os": "fedora",
        "gpu": "nvidia",
        "hybrid": "1",
        "arch": "amd64",
        "machine": "laptop",
        "ram": "16",
    }
    with pytest.raises(LinkError, match="ram: expected a whole number"):
        link.parse("ram=lots")


def test_the_website_learns_each_settings_kind_choices_and_default_from_python():
    from dotsmith.core.config import Config

    described = link.describe(Config())
    assert list(described) == list(link.SETTINGS)
    assert described["snapshots.keep.weekly"] == {"kind": "int", "default": 0}
    assert described["swap.size"] == {"kind": "size", "default": "auto"}
    assert described["nvidia.flavor"] == {
        "kind": "choice",
        "choices": ["auto", "open", "proprietary"],
        "default": "auto",
    }
    assert sorted(described["shells.default"]["choices"]) == ["bash", "fish", "zsh"]
    assert described["btrfs.balance"] == {"kind": "bool", "default": False}


def test_the_catalogue_carries_the_advanced_settings_for_the_website():
    from pathlib import Path

    from dotsmith.core import catalog

    settings = catalog.build(Path())["settings"]
    assert set(settings) == set(link.SETTINGS)
    assert settings["prompt"]["default"] == "starship"


# --- the board keeps its word (spec 0030) ---------------------------------------------------------


@pytest.fixture
def shop(repo):
    """The throwaway repo with two more apps than its preset knows."""
    config = layout.config_file(repo)
    more = "".join(
        f"  {name}: {{about: An app, when: [desktop], apt: [{name}]}}\n" for name in ("brave", "zed")
    )
    config.write_text(config.read_text() + more)
    return repo


def _skipped(repo, *args):
    return set(run_cli(repo, "plan", "-y", *args).config.profile.skip_apps)


def test_a_link_adds_to_what_its_preset_leaves_out(shop):
    assert _skipped(shop, "--link", "preset=node-dev&apps=-brave") == {"jan", "brave"}


def test_a_link_puts_back_an_app_its_preset_leaves_out(shop):
    ctx = run_cli(shop, "plan", "-y", "--link", "preset=node-dev&apps=+jan")
    assert ctx.config.profile.skip_apps == () and ctx.config.profile.add_apps == ("jan",)


def test_typed_app_flags_still_replace_the_presets(shop):
    assert _skipped(shop, "--link", "preset=node-dev&apps=-brave", "--skip-apps", "zed") == {"zed"}
    assert _skipped(shop, "--preset", "node-dev", "--skip-apps", "zed") == {"zed"}


BOARD = ("Desktop or server?", "Personas:", "App bundles:", "Install Docker?", "heavy apps", "tiling window")


@pytest.mark.parametrize("query", ["preset=node-dev", "bundles=none", "docker=0", "apps=-zed"])
def test_after_a_link_with_choices_the_boards_questions_are_not_asked(shop, monkeypatch, capsys, query):
    monkeypatch.setattr(onboard, "terminal", lambda: io.StringIO("\n" * 20))
    run_cli(shop, "plan", "--link", query)
    out = capsys.readouterr().out
    assert [q for q in BOARD if q in out] == [] and "Name" in out


def test_a_link_with_only_a_system_asks_everything(shop, monkeypatch, capsys):
    monkeypatch.setattr(onboard, "terminal", lambda: io.StringIO("\n" * 20))
    run_cli(shop, "plan", "--link", "os=fedora")
    out = capsys.readouterr().out
    assert "Desktop or server?" in out and "Personas:" in out
