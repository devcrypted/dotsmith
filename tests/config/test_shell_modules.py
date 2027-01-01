"""The shared shell setup (config/modules/shell/), run for real in bash, and in zsh where it is installed."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import pytest

from dotsmith.host import layout

SHARED = layout.modules_dir(layout.REPO) / "shell/.config/shell"
SHELLS = [s for s in ("bash", "zsh") if shutil.which(s)]


def _tool(folder, name, body):
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    (home / ".config").mkdir(parents=True)
    (home / ".config/shell").symlink_to(SHARED)
    (tmp_path / "bin").mkdir()
    return home


def _run(shell, home, script):
    env = {"HOME": str(home), "PATH": f"{home.parent / 'bin'}:/usr/bin:/bin", "TERM": "dumb", "NO_COLOR": "1"}
    flags = ["--norc", "--noprofile"] if shell == "bash" else ["-f"]
    done = subprocess.run([shell, *flags, "-c", script], env=env, capture_output=True, text=True, check=False)
    return done.stdout, done.stderr, done.returncode


LOAD = '. "$HOME/.config/shell/common.sh"; '


@pytest.mark.parametrize("shell", SHELLS)
def test_tools_are_started_once(home, shell):
    """Spec 0035: Omarchy starts these itself; a second start is slow and doubles their hooks."""
    marks = {"mise": "mise() { :; }", "zoxide": "__zoxide_z() { :; }", "starship": "starship_precmd() { :; }"}
    for name, started in marks.items():
        _tool(home.parent / "bin", name, f"echo '{started}; echo started {name}'")
    _tool(home.parent / "bin", "fzf", "echo '__fzf_history__() { :; }; echo started fzf'")
    _tool(home.parent / "bin", "atuin", "true")
    out, err, _ = _run(shell, home, LOAD)
    assert sorted(out.split("\n")) == [
        "",
        *(f"started {n}" for n in ("fzf", "mise", "starship", "zoxide")),
    ], err
    again, _, _ = _run(shell, home, LOAD + "echo ---; " + LOAD)
    assert again.split("---\n")[1] == ""


@pytest.mark.parametrize("shell", SHELLS)
def test_cprof_switches_remembers_and_refuses(home, shell):
    _tool(home.parent / "bin", "claude", 'echo "{}" > "$CLAUDE_CONFIG_DIR/.credentials.json"')
    out, err, code = _run(shell, home, LOAD + 'cprof 2; echo "dir=$CLAUDE_CONFIG_DIR"')
    two = home / ".claude-profiles/profile-2"
    assert code == 0 and f"dir={two}" in out, err
    assert "Starting Claude login" in out
    assert (home / ".claude-profiles/current").read_text() == "2\n"
    out, _, _ = _run(shell, home, LOAD + 'echo "dir=$CLAUDE_CONFIG_DIR"; cprof use 2')
    assert f"dir={two}" in out and "Starting" not in out
    out, _, _ = _run(shell, home, LOAD + "cprof")
    assert f"1  not logged in  {home}/.claude-profiles/profile-1" in out and "3  not logged in" in out
    for bad in ("cprof 9", "cprof x", "cprof use", "cprof login 0"):
        assert _run(shell, home, LOAD + bad)[2] == 1, bad


@pytest.mark.parametrize("shell", SHELLS)
def test_cprof_shows_who_is_logged_in(home, shell):
    profile = home / ".claude-profiles/profile-1"
    profile.mkdir(parents=True)
    (profile / ".credentials.json").write_text("{}")
    (profile / ".claude.json").write_text('{"oauthAccount": {"emailAddress": "ada@example.com"}}')
    _tool(home.parent / "bin", "claude", "true")
    out, err, _ = _run(shell, home, LOAD + "cprof list")
    assert "1  ada@example.com" in out, err


@pytest.mark.skipif(not shutil.which("fish"), reason="fish not installed")
def test_fish_reads_the_same_usage_helper(home):
    profile = home / ".claude-profiles/profile-1"
    profile.mkdir(parents=True)
    (profile / ".credentials.json").write_text("{}")
    (profile / ".claude.json").write_text('{"oauthAccount": {"emailAddress": "ada@example.com"}}')
    _tool(home.parent / "bin", "claude", "true")
    script = layout.modules_dir(layout.REPO) / "fish/.config/fish/conf.d/claude-profile.fish"
    env = {**os.environ, "HOME": str(home), "PATH": f"{home.parent / 'bin'}:/usr/bin:/bin", "TERM": "xterm"}
    env.pop("CLAUDE_CONFIG_DIR", None)
    out = subprocess.run(
        ["fish", "--no-config", "-c", f"source {script}; cprof"], env=env, capture_output=True, text=True
    ).stdout
    assert "ada@example.com" in out


def test_the_usage_bars_come_from_what_claude_code_cached(tmp_path):
    """No login here, so nothing is asked over the network."""
    usage = {"five_hour": {"utilization": 90, "resets_at": "2100-01-01T00:00:00+00:00"}}
    cached = {"utilization": usage, "fetchedAtMs": 0}
    account = {"oauthAccount": {"emailAddress": "ada@example.com"}, "cachedUsageUtilization": cached}
    (tmp_path / ".claude.json").write_text(json.dumps(account))
    script = [sys.executable, "-I", str(SHARED / "claude-usage"), str(tmp_path / ".claude.json")]
    out = subprocess.run(script, env={"NO_COLOR": "1"}, capture_output=True, text=True, check=True).stdout
    email, bars = out.rstrip("\n").split("\t")
    assert email == "ada@example.com"
    assert " 90% resets " in bars and bars.startswith("5h █████████░") and "offline" in bars
