"""`dotsmith` with a `dots` alias and tab completion (spec 0011)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib

import pytest

from dotsmith.cli import main as cli
from dotsmith.core.completion import ASKING, FUNCTION, script
from dotsmith.host import layout

REPO = layout.REPO


def test_the_package_and_command_are_dotsmith_with_completion_support():
    project = tomllib.loads((layout.pyproject(REPO)).read_text())["project"]
    assert project["name"] == "dotsmith"
    assert project["scripts"] == {"dotsmith": "dotsmith.cli.launcher:main"}
    assert any(d.startswith("click>=") for d in project["dependencies"])


def test_dots_is_an_alias_in_config():
    from dotsmith.core.config import load

    assert load(layout.config_file(REPO), repo=REPO).aliases["dots"] == "dotsmith"


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_each_shell_gets_completion_for_dotsmith(shell):
    made = script(shell)
    assert ASKING in made and FUNCTION in made and "%(" not in made


def test_unknown_shell_is_refused():
    with pytest.raises(ValueError, match="bash, zsh or fish"):
        script("tcsh")


@pytest.fixture
def command(tmp_path):
    """A `dotsmith` on PATH that runs this repo's code."""
    exe = tmp_path / "bin/dotsmith"
    exe.parent.mkdir()
    exe.write_text(f'#!/bin/sh\nPYTHONPATH="{REPO}" exec "{sys.executable}" -m dotsmith "$@"\n')
    exe.chmod(0o755)
    return {**os.environ, "PATH": f"{exe.parent}:{os.environ['PATH']}"}


def _ask(shell, probe, tmp_path, env):
    if shutil.which(shell) is None:
        pytest.skip(f"needs {shell}")
    file = tmp_path / f"completion.{shell}"
    file.write_text(script(shell))
    argv = [shell, *(["-f"] if shell == "zsh" else []), "-c", probe.replace("FILE", str(file))]
    out = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=60)
    assert not out.stderr, out.stderr
    return out.stdout.split()


@pytest.mark.parametrize(("name", "function"), [("dotsmith", FUNCTION), ("dots", "_dotsmith_dots")])
def test_real_bash_completes_the_command_and_its_alias(command, tmp_path, name, function):
    probe = (
        f"source FILE; COMP_WORDS=({name} pl); COMP_CWORD=1; {function} {name} pl {name}; "
        'printf "%s\\n" "${COMPREPLY[@]}"'
    )
    assert _ask("bash", probe, tmp_path, command) == ["plan"]


def test_real_fish_completes(command, tmp_path):
    words = _ask("fish", "source FILE; complete -C 'dotsmith plan --onc'", tmp_path, command)
    assert words[0].startswith("--once-only")


def test_real_zsh_loads_and_registers_it(command, tmp_path):
    probe = "autoload -Uz compinit && compinit -u -D; source FILE; print -r -- $_comps[dotsmith]"
    assert _ask("zsh", probe, tmp_path, command) == [FUNCTION]


@pytest.mark.parametrize(
    ("line", "found", "absent"),
    [
        ("dotsmith sa", ["save", "save-profile"], []),
        ("dotsmith save --p", ["--push"], ["--private", "--preset"]),  # only its own options
        ("dotsmith plan --role ", ["desktop", "server"], []),
        ("dotsmith ssh st", ["status"], []),
        ("dotsmith completion ", ["bash", "zsh", "fish"], []),
    ],
)
def test_what_is_offered(monkeypatch, capsys, line, found, absent):
    words = line.split(" ")
    monkeypatch.setenv(ASKING, "bash_complete")
    monkeypatch.setenv("COMP_WORDS", line)
    monkeypatch.setenv("COMP_CWORD", str(len(words) - 1))
    cli.main([])
    offered = [row.partition(",")[2] for row in capsys.readouterr().out.splitlines()]
    assert set(found) <= set(offered) and not set(absent) & set(offered)


def test_each_shell_loads_its_completion_file():
    bash = (layout.modules_dir(REPO) / "bash/.config/bash/init.bash").read_text()
    zsh = (layout.modules_dir(REPO) / "zsh/.config/zsh/init.zsh").read_text()
    fish = (layout.modules_dir(REPO) / "fish/.config/fish/conf.d/00-dotfiles.fish").read_text()
    assert "completion.bash" in bash and "completion.fish" in fish
    # zsh registers completion with compdef, which exists only after compinit.
    assert zsh.index("completion.zsh") > zsh.rindex("compinit")
