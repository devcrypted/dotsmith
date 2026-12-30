"""Spec 0016: the sway tiling window manager is a per-machine choice (`wm`)."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
from dataclasses import replace
from itertools import pairwise

import pytest
from conftest import FACTS

from dotsmith.commands import onboard
from dotsmith.commands.onboard import Hardware
from dotsmith.core import catalog, link
from dotsmith.core.config import Config, ConfigError, Named, Profile, Sway, load, resolve
from dotsmith.host import layout
from dotsmith.tasks import TASKS
from dotsmith.tasks.links import desired_links
from dotsmith.tasks.sway import Sway as SwayTask

REPO = layout.REPO
DESKTOP = Hardware(ram_gb=16, cpus=8, desktop=True, gpu="")
SERVER = Hardware(ram_gb=2, cpus=2, desktop=False, gpu="")
SWAY = Sway(enabled=True, packages=("sway", Named(apt="foot", dnf="foot-terminfo")))


def _config(wm: str = "sway", role: str = "desktop", sway: Sway = SWAY) -> Config:
    config = Config(profile=Profile(role=role, wm=wm), sway=sway)  # type: ignore[arg-type]
    return resolve(config, nvidia_gpu=False)


# --- the answer ---------------------------------------------------------------------


def test_wm_defaults_to_none():
    assert Profile().wm == "none"
    assert onboard.onboard(Config(), FACTS, given={}, tty=None, hw=DESKTOP).wm == "none"


def test_wm_is_taken_from_a_flag_and_an_unknown_one_is_refused(tmp_path):
    given = {"wm": "sway"}
    assert onboard.onboard(Config(), FACTS, given=given, tty=None, hw=DESKTOP).wm == "sway"
    (tmp_path / "config.yaml").write_text("profile: {wm: i3}\n")
    with pytest.raises(ConfigError, match="wm"):
        load(tmp_path / "config.yaml")


def test_wm_is_asked_on_a_desktop_only(capsys):
    # role, docker, then the window manager (no heavy apps in this config).
    profile = onboard.onboard(Config(), FACTS, given={}, tty=io.StringIO("d\ny\ns\n"), hw=DESKTOP)
    assert profile.wm == "sway"
    assert "Set up a tiling window manager" in capsys.readouterr().out
    assert (
        onboard.onboard(Config(), FACTS, given={"wm": "sway", "role": "server"}, tty=None, hw=SERVER).wm
        == "none"
    )


def test_a_link_carries_wm_and_refuses_other_values():
    assert link.parse("wm=sway").answers["wm"] == "sway"
    with pytest.raises(link.LinkError):
        link.parse("wm=i3")


def test_the_catalog_lists_the_window_managers():
    assert catalog.build(REPO)["linux"]["wm"] == ["none", "sway"]


# --- resolve and the task -----------------------------------------------------------


def test_sway_is_on_for_a_desktop_that_chose_it_and_config_allows_it():
    assert _config().sway.enabled
    assert "sway" in _config().modules


@pytest.mark.parametrize(
    "kwargs",
    [{"wm": "none"}, {"role": "server"}, {"sway": Sway(enabled=False, packages=("sway",))}],
)
def test_sway_stays_off_otherwise(kwargs):
    cfg = _config(**kwargs)
    assert not cfg.sway.enabled and "sway" not in cfg.modules


def test_the_task_runs_on_enabled_desktops_only(make_ctx):
    ctx = make_ctx(_config())
    assert SwayTask().enabled(ctx)
    ctx.facts = replace(FACTS, wsl=True)
    assert not SwayTask().enabled(ctx)
    assert not SwayTask().enabled(make_ctx(_config(wm="none")))


def test_the_task_asks_the_packages_step_for_this_families_names(make_ctx):
    from dotsmith.core.config import names_for

    ctx = make_ctx(_config())
    assert names_for(SwayTask().packages(ctx), "debian") == ["sway", "foot"]
    assert names_for(SwayTask().packages(ctx), "fedora") == ["sway", "foot-terminfo"]
    assert SwayTask().plan(ctx) == []  # nothing of its own: packages and links are other tasks'
    assert any(isinstance(t, SwayTask) for t in TASKS)


def test_nothing_is_planned_twice_once_the_packages_are_there(make_ctx):
    ctx = make_ctx(_config())
    ctx.pm.missing = lambda names: []  # type: ignore[method-assign]
    from dotsmith.tasks.packages import Packages

    assert Packages().plan(ctx) == []


# --- data and files -----------------------------------------------------------------


def test_the_shipped_config_defines_sway_packages_and_logic_names_none():
    config = load(layout.config_file(REPO), repo=REPO)
    assert config.sway.enabled and {"sway", "waybar", "wofi", "swaylock", "swayidle", "mako-notifier"} & {
        p if isinstance(p, str) else p.apt for p in config.sway.packages
    }
    code = "\n".join(p.read_text() for p in (layout.code_dir(REPO)).rglob("*.py"))
    assert not re.search(r"waybar|swayidle|swaylock|\bwofi\b", code)


def test_the_sway_module_links_into_config(make_ctx):
    ctx = make_ctx(_config())
    shutil.copytree(layout.modules_dir(REPO) / "sway", layout.modules_dir(ctx.repo) / "sway")
    targets = {str(t.relative_to(ctx.home)) for t in desired_links(ctx)}
    for name in (
        ".config/sway/config",
        ".config/sway/keys.sh",
        ".config/waybar/config",
        ".config/waybar/style.css",
        ".config/wofi/config",
        ".config/mako/config",
        ".config/sway/wallpaper.jpg",
        ".config/swaylock/config",
        ".config/wofi/style.css",
        ".config/environment.d/50-sway.conf",
    ):
        assert name in targets, name


def test_the_sway_config_is_valid():
    path = layout.modules_dir(REPO) / "sway/.config/sway/config"
    text = path.read_text()
    assert re.search(r"^set \$mod Mod4$", text, re.M)  # Super is the modifier
    for needed in ("bindsym $mod+Return exec", "bindsym $mod+Shift+e", "bar {", "swayidle"):
        assert needed in text, needed
    if shutil.which("sway"):
        result = subprocess.run(["sway", "-C", "-c", str(path)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr


def test_the_session_reaches_portals_and_can_ask_for_a_password():
    text = (layout.modules_dir(REPO) / "sway/.config/sway/config").read_text()
    # The distribution's session files give portals (screen sharing, file picker) sway's environment;
    # the user's own files come last, so they win.
    system, own = "include /etc/sway/config.d/*", "include ~/.config/sway/config.d/*"
    assert system in text and text.index(system) < text.index(own)
    assert re.search(r"^exec \S*polkit\S*agent", text, re.M)
    assert re.search(r"^exec systemctl --user start oo7-daemon", text, re.M)  # as gnome-session does


def test_every_program_the_bar_opens_on_click_is_installed():
    bar = json.loads((layout.modules_dir(REPO) / "sway/.config/waybar/config").read_text())
    clicks = {v["on-click"].split()[0] for v in bar.values() if isinstance(v, dict) and "on-click" in v}
    names = {
        p if isinstance(p, str) else p.apt for p in load(layout.config_file(REPO), repo=REPO).sway.packages
    }
    assert clicks and clicks <= names


def test_no_personal_data_in_the_sway_files():
    for path in (layout.modules_dir(REPO) / "sway").rglob("*"):
        if path.is_file() and path.suffix != ".jpg":
            assert not re.search(r"[\w.]+@[\w-]+\.\w+", path.read_text()), path


def test_files_do_not_take_a_key_from_sways_own_defaults():
    text = (layout.modules_dir(REPO) / "sway/.config/sway/config").read_text()
    assert "bindsym $mod+e layout toggle split\n" in text
    assert "bindsym $mod+n exec xdg-open ~\n" in text
    assert "$mod+t " not in text


def _keys(home):
    """What Super+/ shows, for a home with the shipped config."""
    folder = home / ".config/sway"
    shutil.copytree(layout.modules_dir(REPO) / "sway/.config/sway", folder, dirs_exist_ok=True)
    result = subprocess.run(
        ["sh", str(folder / "keys.sh"), "--print"],
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0 and not result.stderr, result.stderr
    return dict(re.split(r"\s{2,}", line, maxsplit=1) for line in result.stdout.splitlines())


def test_the_shortcut_list_shows_the_keys_and_what_they_do(tmp_path):
    keys = _keys(tmp_path)
    assert keys["Super+Enter"] == "Terminal"
    assert keys["Super+/"] == "This list"
    assert keys["Super+Tab"] == "Back to the last workspace"
    assert {"Ctrl+Super+Left", "Ctrl+Super+Right", "Alt+F4", "Super+1"} <= set(keys)
    assert not any("$" in key or "bindsym" in key for key in keys)


def test_the_shortcut_list_has_your_own_keys(tmp_path):
    own = tmp_path / ".config/sway/config.d"
    own.mkdir(parents=True)
    (own / "mine.conf").write_text("#: Open my notes\nbindsym $mod+o exec notes\nbindsym Mod4+p exec plain")
    keys = _keys(tmp_path)
    assert keys["Super+O"] == "Open my notes"
    assert keys["Super+P"] == "exec plain"  # no description: the command itself


def test_every_kind_of_shortcut_is_described():
    """A new key without a description would be missing from the list."""
    lines = (layout.modules_dir(REPO) / "sway/.config/sway/config").read_text().splitlines()
    bare = [
        line
        for above, line in pairwise(lines)
        if line.startswith("bindsym ")
        and not above.startswith("#:")
        and not re.search(r"\+\$(left|down|up|right) |[2-9] |0 |(Down|Up|Right) (focus|move) |XF86", line)
    ]
    assert not bare


def test_moving_between_workspaces():
    text = (layout.modules_dir(REPO) / "sway/.config/sway/config").read_text()
    for line in (
        "$mod+Ctrl+Left workspace prev",
        "$mod+Ctrl+Right workspace next",
        "$mod+Tab workspace back_and_forth",
    ):
        assert f"bindsym {line}\n" in text
