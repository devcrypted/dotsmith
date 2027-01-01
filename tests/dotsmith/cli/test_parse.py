"""What the command line accepts, whatever library reads it: commands, flags, their order and errors."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotsmith.cli import main as cli

DEFAULTS = {
    "command": "apply",
    "names": [],
    "module": None,
    "upstream": False,
    "print": False,
    "config": None,
    "json": False,
    "link": None,
    "private": False,
    "name": "dotfiles",
    "message": "Update my dotfiles",
    "push": False,
    "only": [],
    "skip": [],
    "no_once": False,
    "once_only": False,
    "rerun": [],
    "verbose": False,
    "existing": False,
    "generate": False,
    "paste": False,
    "from_file": None,
    "from_stdin": False,
    "from_bitwarden": None,
    "force": False,
    "dry_run": False,
    "allow_master": False,
    "side": None,
    "role": None,
    "personas": None,
    "gpu": None,
    "docker": None,
    "heavy": None,
    "ai_skill": None,
    "bundles": None,
    "add_apps": None,
    "skip_apps": None,
    "harden": None,
    "cinnamon": None,
    "gnome": None,
    "wm": None,
    "preset": None,
    "yes": False,
}


@pytest.mark.parametrize("command", cli.COMMANDS)
def test_every_command_starts_from_the_same_defaults(command):
    assert vars(cli._parse([command])) == {**DEFAULTS, "command": command}


def test_no_command_means_apply():
    assert vars(cli._parse([])) == DEFAULTS
    assert cli._parse(["--yes"]).command == "apply"


@pytest.mark.parametrize(
    ("argv", "changed"),
    [
        (["adopt", "--module", "x", "--upstream"], {"module": "x", "upstream": True}),
        (["edit", "--print"], {"print": True}),
        (["plan", "--config", "a.yaml"], {"config": Path("a.yaml")}),
        (["plan", "--config=a.yaml"], {"config": Path("a.yaml")}),
        (["plan", "--link", "preset=x&bundles=y"], {"link": "preset=x&bundles=y"}),
        (["init", "--private", "--name", "mine"], {"private": True, "name": "mine"}),
        (["save", "-m", "a message", "--push"], {"message": "a message", "push": True}),
        (["save", "--message", "-v is a flag"], None),
        (["save", "--message=-v is a flag"], {"message": "-v is a flag"}),
        (["plan", "--only", "apps, mise,"], {"only": ["apps", "mise"]}),
        (["plan", "--skip", "git", "--rerun", "harden"], {"skip": ["git"], "rerun": ["harden"]}),
        (["plan", "--no-once"], {"no_once": True}),
        (["plan", "--once-only"], {"once_only": True}),
        (["plan", "-v", "-y"], {"verbose": True, "yes": True}),
        (["plan", "-vy"], {"verbose": True, "yes": True}),
        (["ssh", "--existing", "--force", "--dry-run"], {"existing": True, "force": True, "dry_run": True}),
        (["ssh", "--generate", "--allow-master"], {"generate": True, "allow_master": True}),
        (["ssh", "--paste", "--from-stdin"], {"paste": True, "from_stdin": True}),
        (["ssh", "--from-file", "k"], {"from_file": Path("k")}),
        (["ssh", "--from-bitwarden", "my key"], {"from_bitwarden": "my key"}),
        (["look", "--dark"], {"side": "dark"}),
        (["look", "--light"], {"side": "light"}),
        (["plan", "--role", "server", "--wm", "sway"], {"role": "server", "wm": "sway"}),
        (["plan", "--persona", "node, k8s"], {"personas": ["node", "k8s"]}),
        (["plan", "--bundles", "none", "--add-apps", "vlc"], {"bundles": [], "add_apps": ["vlc"]}),
        (["plan", "--skip-apps", "none"], {"skip_apps": []}),
        (["plan", "--gpu", "--no-docker", "--heavy"], {"gpu": True, "docker": False, "heavy": True}),
        (["plan", "--no-ai-skill", "--no-gnome"], {"ai_skill": False, "gnome": False}),
        (["plan", "--cinnamon", "--harden", "standard"], {"cinnamon": True, "harden": "standard"}),
        (["plan", "--preset", "none"], {"preset": "none"}),
        (["plan", "--gpu", "--no-gpu"], {"gpu": False}),  # the last one counts
        (["plan", "--pre", "x"], {"preset": "x"}),  # a long flag may be shortened
    ],
)
def test_each_flag(argv, changed, capsys):
    if changed is None:  # a value that looks like a flag needs `=`
        with pytest.raises(SystemExit) as stop:
            cli._parse(argv)
        assert stop.value.code == 2
        return
    assert vars(cli._parse(argv)) == {**DEFAULTS, "command": argv[0], **changed}


@pytest.mark.parametrize(
    "argv",
    [
        ["adopt", "--json", "a", "b"],
        ["adopt", "a", "--json", "b"],
        ["adopt", "a", "b", "--json"],
        ["--json", "adopt", "a", "b"],
    ],
)
def test_options_go_anywhere(argv):
    assert vars(cli._parse(argv)) == {**DEFAULTS, "command": "adopt", "names": ["a", "b"], "json": True}


@pytest.mark.parametrize(
    "argv",
    [
        ["nonsense"],
        ["plan", "--nonsense"],
        ["plan", "--no-once", "--once-only"],
        ["look", "--dark", "--light"],
        ["plan", "--role", "laptop"],
        ["plan", "--harden", "much"],
        ["plan", "--wm", "i3"],
        ["plan", "--config"],
    ],
)
def test_a_mistake_exits_2_and_says_so_on_stderr(argv, capsys):
    with pytest.raises(SystemExit) as stop:
        cli._parse(argv)
    out = capsys.readouterr()
    assert stop.value.code == 2 and not out.out and out.err.strip()


@pytest.mark.parametrize("argv", [["--help"], ["-h"], ["plan", "--help"], ["--version"], ["-V"]])
def test_help_and_version_exit_0_on_stdout(argv, capsys):
    with pytest.raises(SystemExit) as stop:
        cli._parse(argv)
    assert stop.value.code == 0 and capsys.readouterr().out.strip()


def _help(capsys, *argv):
    with pytest.raises(SystemExit):
        cli._parse([*argv, "--help"])
    return capsys.readouterr().out


def test_a_commands_help_shows_only_its_own_options(capsys):
    plan, save = _help(capsys, "plan"), _help(capsys, "save")
    assert "--only" in plan and "--push" not in plan
    assert "--push" in save and "--only" not in save and "--json" in save


def test_the_main_help_names_every_command(capsys):
    out = _help(capsys)
    assert all(f"  {command} " in out for command in cli.COMMANDS)


@pytest.mark.parametrize("command", cli.COMMANDS)
def test_every_command_says_what_it_does(command, capsys):
    assert f"dotsmith {command} [OPTIONS]" in _help(capsys, command)


@pytest.mark.parametrize(("argv", "hint"), [(["aply"], "apply"), (["plan", "--jsno"], "--json")])
def test_a_typo_gets_a_suggestion(argv, hint, capsys):
    with pytest.raises(SystemExit):
        cli._parse(argv)
    assert f"Did you mean {hint}?" in capsys.readouterr().err
