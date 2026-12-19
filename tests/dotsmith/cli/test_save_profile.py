"""Spec 0019: `dotsmith save-profile NAME` keeps this machine's answers in your fork, as a preset."""

from __future__ import annotations

from dataclasses import asdict

import pytest
import yaml
from conftest import FACTS

from dotsmith.cli import main as cli
from dotsmith.commands import onboard
from dotsmith.commands.onboard import Hardware
from dotsmith.core import presets
from dotsmith.core.config import ConfigError, Profile, User

HW = Hardware(ram_gb=16, cpus=8, desktop=True, gpu="")
CONFIG = """\
packages: [git]
personas:
  node: {about: Node.js, packages: [nodejs]}
apps:
  jan: {about: AI app, when: [desktop], apt: [jan]}
"""


@pytest.fixture
def fork(tmp_path, monkeypatch):
    fork = tmp_path / "fork"
    (fork / "home").mkdir(parents=True)
    (fork / "config.yaml").write_text(CONFIG)
    monkeypatch.setattr(cli, "REPO", fork)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DOTSMITH_HOME", str(tmp_path / "local"))
    monkeypatch.setattr(cli, "detect", lambda: FACTS)
    monkeypatch.setattr(onboard.Hardware, "probe", classmethod(lambda cls, facts: HW))
    monkeypatch.setattr(onboard, "git_identity", lambda: User(name="Ada Lovelace", email="ada@example.com"))
    monkeypatch.setattr(onboard, "terminal", lambda: None)
    return fork


def _save(fork, *argv):
    return cli.main(["--config", str(fork / "config.yaml"), *argv])


def test_it_writes_a_valid_preset_with_the_answers_and_nothing_personal(fork, tmp_path, capsys):
    assert _save(fork, "setup", "-y", "--persona", "node", "--no-docker", "--role", "desktop") == 0
    assert _save(fork, "save-profile", "laptop") == 0
    path = fork / "user/presets/laptop.yaml"
    preset = presets.read(path)  # the same checks a shared preset passes
    assert preset.profile["personas"] == ["node"] and preset.profile["docker"] is False
    text = path.read_text()
    for personal in ("Ada", "example.com", "ada@", "user:"):
        assert personal not in text
    assert set(preset.profile) <= set(asdict(Profile()))
    assert "user/presets/laptop.yaml" in capsys.readouterr().out


def test_it_will_not_overwrite_without_force(fork, capsys):
    _save(fork, "setup", "-y")
    assert _save(fork, "save-profile", "laptop") == 0
    before = (fork / "user/presets/laptop.yaml").read_text()
    assert _save(fork, "save-profile", "laptop", "--role", "server") == 2
    assert "--force" in capsys.readouterr().err
    assert (fork / "user/presets/laptop.yaml").read_text() == before
    assert _save(fork, "save-profile", "laptop", "--role", "server", "--force") == 0
    assert "role: server" in (fork / "user/presets/laptop.yaml").read_text()


@pytest.mark.parametrize("name", ["", "Bad Name", "../x", "UPPER", "a_b"])
def test_it_refuses_a_bad_name(fork, name, capsys):
    _save(fork, "setup", "-y")
    argv = ["save-profile", *([name] if name else [])]
    assert _save(fork, *argv) == 2
    assert not list((fork / "user/presets").glob("*")) if (fork / "user/presets").exists() else True


def test_a_clean_machine_reproduces_the_plan_from_the_saved_preset(fork, tmp_path, monkeypatch):
    _save(fork, "setup", "-y", "--persona", "node", "--no-docker")
    _save(fork, "save-profile", "laptop")
    first = cli._context(cli._parse(["--config", str(fork / "config.yaml"), "plan", "-y"])).config
    monkeypatch.setenv("DOTSMITH_HOME", str(tmp_path / "second-machine"))  # nothing saved here yet
    again = cli._context(
        cli._parse(["--config", str(fork / "config.yaml"), "plan", "-y", "--preset", "laptop"])
    ).config
    assert again.profile == first.profile and again.packages == first.packages and again.apps == first.apps
    saved = yaml.safe_load((tmp_path / "second-machine/profile.yaml").read_text())
    assert (
        saved["preset"] == "laptop" and saved["user"]["name"] == "Ada Lovelace"
    )  # only the identity is its own


def test_the_preset_writer_checks_what_it_wrote(tmp_path):
    with pytest.raises(ConfigError):
        presets.save(tmp_path, "Bad Name", Profile())
