"""The link is the config (spec 0014): parsing, refusing, and what a run keeps."""

# ruff: noqa: F811  (`repo` is the preset-flow fixture, imported below so pytest shares it)

from __future__ import annotations

import argparse

import pytest

from dotkit import link
from dotkit.link import LinkError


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

    from dotkit.hardware import Hardware

    facts = replace(FACTS, distro_id="linuxmint", hardware=Hardware(gpu="nvidia", laptop=False))
    notes = link.mismatches(link.parse("os=fedora&gpu=amd&machine=desktop").declared, facts)
    assert notes == [
        "link said os=fedora; this machine is mint: using what is here",
        "link said gpu=amd; this machine has nvidia: using what is here",
    ]


# A run with a link, end to end through the CLI (the preset-flow test setup: a temp repo, no tty).
from test_preset_flow import _run, _saved, repo  # noqa: E402,F401  (repo is a fixture)


def test_a_link_sets_the_answers_and_keeps_its_settings_for_later_runs(repo):
    ctx = _run(repo, "plan", "-y", "--link", "role=server&personas=node&set.prompt=builtin")
    assert ctx.config.profile.role == "server" and ctx.config.profile.personas == ("node",)
    assert ctx.config.prompt == "builtin"  # the advanced setting applies now...
    later = _run(repo, "plan", "-y")  # ...and on the next run without the link
    assert later.config.prompt == "builtin" and later.config.profile.personas == ("node",)
    assert _saved(repo)["prompt"] == "builtin"


def test_saving_the_profile_again_keeps_the_links_settings(repo):
    _run(repo, "plan", "-y", "--link", "set.prompt=builtin")
    _run(repo, "setup", "-y", "--role", "desktop")  # rewrites profile.yaml
    assert _saved(repo)["prompt"] == "builtin" and _saved(repo)["profile"]["role"] == "desktop"


def test_a_bad_link_stops_before_anything(repo, capsys):
    from dotkit import cli

    assert cli.main(["--config", str(repo / "config.yaml"), "plan", "-y", "--link", "preset=$(id)"]) == 2
    assert "characters a setup link never has" in capsys.readouterr().err
    assert not (repo / "profile.yaml").exists()


def test_ram_is_declared_hardware_and_the_hardware_link_parses_back():
    from dotkit.hardware import Hardware, link_query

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
    from dotkit.config import Config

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

    from dotkit import catalog

    settings = catalog.build(Path())["settings"]
    assert set(settings) == set(link.SETTINGS)
    assert settings["prompt"]["default"] == "starship"
