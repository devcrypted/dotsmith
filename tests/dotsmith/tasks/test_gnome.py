"""Spec 0028: good defaults for GNOME that never replace what the user chose."""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import replace

import pytest
from conftest import FACTS, apply, write

from dotsmith.commands import onboard
from dotsmith.commands.onboard import Hardware
from dotsmith.core.config import Config, Named, Profile, load, resolve
from dotsmith.core.config import Gnome as GnomeConfig
from dotsmith.host import layout
from dotsmith.tasks import TASKS, gnome
from dotsmith.tasks.gnome import Gnome

DOCK, UBUNTU_DOCK, USAGE = "dock@example.com", "ubuntu-dock@example.com", "usage@example.com"
GNOME_PC = Hardware(ram_gb=16, cpus=8, desktop=True, gpu="", gnome=True)
OTHER_PC = replace(GNOME_PC, gnome=False)
KEYS = "org/gnome/settings-daemon/plugins/media-keys"
INI = f"""[org/gnome/desktop/interface]
clock-show-weekday=true
icon-theme='Papirus'

[{KEYS}]
home=['<Super>e']

[{KEYS}/custom-keybindings/dotsmith-terminal]
binding='<Super>Return'
command='term'
name='Terminal'
"""


class Desktop:
    """A pretend GNOME: its dconf dump, effective lists, and what was written to it."""

    def __init__(self):
        self.dump, self.lists, self.loaded = "", {}, ""

    def output(self, argv, **_):
        if argv[0] == "gnome-shell":
            return "GNOME Shell 51.2\n"
        if argv[:2] == ["dconf", "dump"]:
            return self.dump
        return self.lists.get(argv[-1], "@as []") + "\n"

    def run(self, argv, **kw):
        if argv[:2] == ["dconf", "load"]:
            self.loaded += kw["input"]


@pytest.fixture
def pc(monkeypatch, tmp_path):
    desktop = Desktop()
    monkeypatch.setattr(gnome.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(gnome, "output", desktop.output)
    monkeypatch.setattr(gnome, "run", desktop.run)
    monkeypatch.setattr(gnome, "SYSTEM_DATA", tmp_path / "share")
    (tmp_path / "share/icons/Papirus").mkdir(parents=True)
    return desktop


@pytest.fixture
def ctx(make_ctx, pc):
    ctx = make_ctx(Config(gnome=GnomeConfig(enabled=True, extensions={DOCK: (UBUNTU_DOCK,)})))
    write(layout.gnome_dir(ctx.repo) / "dconf.ini", INI)
    return ctx


def _zip(uuid=DOCK, versions=("50", "51"), extra=None):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("metadata.json", json.dumps({"uuid": uuid, "shell-version": list(versions)}))
        if extra:
            z.writestr(extra, "x")
    return data.getvalue()


def _serve(monkeypatch, archive, path="/download-extension/x.zip"):
    info = json.dumps({"download_url": path}).encode()
    monkeypatch.setattr(gnome, "fetch", lambda url, **_: info if "extension-info" in url else archive)


# --- who gets it --------------------------------------------------------------------


def test_the_question_is_for_gnome_desktops_and_defaults_to_yes(capsys):
    def ask(hw, tty=None, facts=FACTS, **given):
        return onboard.onboard(Config(), facts, given=given, tty=tty, hw=hw).gnome

    assert ask(GNOME_PC)
    assert not ask(GNOME_PC, gnome=False)
    assert not ask(OTHER_PC) and not ask(OTHER_PC, gnome=True)
    assert not ask(GNOME_PC, role="server")
    assert not ask(GNOME_PC, facts=replace(FACTS, wsl=True), role="desktop")
    assert not ask(GNOME_PC, tty=io.StringIO("d\ny\nn\nn\n"))
    assert "Set up GNOME" in capsys.readouterr().out


def test_the_profile_the_role_and_config_can_each_turn_it_off():
    on = Config(gnome=GnomeConfig(enabled=True), profile=Profile(gnome=True))
    assert resolve(on, nvidia_gpu=False).gnome.enabled
    for off in (
        replace(on, profile=Profile(gnome=False)),
        replace(on, profile=Profile(role="server", gnome=True)),
        replace(on, gnome=GnomeConfig(enabled=False)),
    ):
        assert not resolve(off, nvidia_gpu=False).gnome.enabled


def test_the_task_needs_gnome_shell_and_no_wsl(ctx, monkeypatch):
    assert Gnome().enabled(ctx) and any(isinstance(t, Gnome) for t in TASKS)
    ctx.facts = replace(FACTS, wsl=True)
    assert not Gnome().enabled(ctx)
    ctx.facts = FACTS
    monkeypatch.setattr(gnome.shutil, "which", lambda name: None)
    assert not Gnome().enabled(ctx)


def test_only_themes_the_distribution_has_are_asked_for(ctx, monkeypatch):
    cfg = GnomeConfig(enabled=True, packages=("tweaks",), themes=("arc", "absent", Named(apt="", dnf="x")))
    ctx.config = replace(ctx.config, gnome=cfg)
    monkeypatch.setattr(ctx.pm, "missing", lambda names: list(names), raising=False)
    monkeypatch.setattr(ctx.pm, "available", lambda name: name == "arc", raising=False)
    assert list(Gnome().packages(ctx)) == ["tweaks", "arc"]


# --- settings -----------------------------------------------------------------------


def _settings(ctx):
    ctx.config = replace(ctx.config, gnome=replace(ctx.config.gnome, extensions={}))
    apply(Gnome().plan(ctx))


def test_untouched_settings_are_set_and_custom_shortcuts_are_added(ctx, pc):
    pc.lists["custom-keybindings"] = f"['/{KEYS}/custom-keybindings/mine/']"
    _settings(ctx)
    assert "clock-show-weekday=true" in pc.loaded and "home=['<Super>e']" in pc.loaded
    assert "binding='<Super>Return'" in pc.loaded
    paths = f"['/{KEYS}/custom-keybindings/mine/', '/{KEYS}/custom-keybindings/dotsmith-terminal/']"
    assert f"custom-keybindings={paths}" in pc.loaded


def test_what_the_user_chose_stays(ctx, pc):
    pc.dump = "[org/gnome/desktop/interface]\nicon-theme='Mine'\nclock-show-weekday=false\n"
    _settings(ctx)
    assert "icon-theme" not in pc.loaded and "weekday" not in pc.loaded
    assert "home=" in pc.loaded


def test_a_shortcut_the_user_already_uses_is_left_alone(ctx, pc):
    pc.dump = f"[{KEYS}/custom-keybindings/mine]\nbinding='<super>RETURN'\n\n[x]\nkey=['<Super>e']\n"
    _settings(ctx)
    assert "dotsmith-terminal" not in pc.loaded and "home=" not in pc.loaded


def test_no_shortcut_to_a_missing_program_and_no_missing_icon_theme(ctx, pc, monkeypatch):
    monkeypatch.setattr(gnome.shutil, "which", lambda name: None if name == "term" else name)
    (gnome.SYSTEM_DATA / "icons/Papirus").rmdir()
    _settings(ctx)
    assert "dotsmith-terminal" not in pc.loaded and "icon-theme" not in pc.loaded


def test_a_second_run_plans_nothing(ctx, pc):
    ctx.config = replace(ctx.config, gnome=replace(ctx.config.gnome, extensions={}))
    pc.dump = INI
    assert Gnome().plan(ctx) == []


# --- extensions ---------------------------------------------------------------------


def test_an_extension_is_installed_and_added_to_the_enabled_ones(ctx, pc, monkeypatch):
    calls = []
    monkeypatch.setattr(gnome, "run", lambda argv, **kw: (calls.append(argv), Desktop.run(pc, argv, **kw)))
    pc.lists["enabled-extensions"] = "['mine@example.com']"
    _serve(monkeypatch, _zip())
    apply(Gnome().plan(ctx))
    assert any(c[:2] == ["gnome-extensions", "install"] for c in calls)
    assert f"enabled-extensions=['mine@example.com', '{DOCK}']" in pc.loaded


def test_one_without_a_version_for_this_gnome_is_skipped_with_a_note(ctx, pc, monkeypatch):
    _serve(monkeypatch, _zip(versions=("45", "46")))  # the site offers its newest for any version
    apply(Gnome().plan(ctx))
    assert "enabled-extensions" not in pc.loaded and "clock-show-weekday" in pc.loaded
    assert any(DOCK in n and "51" in n for n in ctx.notes)


def _bundle(ctx, versions=("50", "51"), code="one"):
    data, folder = layout.gnome_extension(ctx.repo, DOCK)
    write(data / "metadata.json", json.dumps({"uuid": DOCK, "shell-version": list(versions)}))
    write(folder / "extension.js", code)
    return ctx.home / ".local/share/gnome-shell/extensions" / DOCK / "extension.js"


def test_a_bundled_extension_is_copied_and_replaced_when_it_changes(ctx, pc, monkeypatch):
    monkeypatch.setattr(gnome, "fetch", lambda url, **_: pytest.fail("no download needed"))
    installed = _bundle(ctx)
    apply(Gnome().plan(ctx))
    assert installed.read_text() == "one"
    assert f"enabled-extensions=['{DOCK}']" in pc.loaded
    before = Gnome().fingerprint(ctx)
    pc.lists["enabled-extensions"], pc.dump = f"['{DOCK}']", INI
    assert Gnome().plan(ctx) == []
    _bundle(ctx, code="two")
    assert Gnome().fingerprint(ctx) != before
    apply(Gnome().plan(ctx))
    assert installed.read_text() == "two" and Gnome().plan(ctx) == []


def test_a_bundled_extension_for_another_gnome_or_turned_off_is_not_copied(ctx, pc):
    installed = _bundle(ctx, versions=("50",))
    apply(Gnome().plan(ctx))
    assert not installed.exists() and any(DOCK in n for n in ctx.notes)
    installed = _bundle(ctx)
    pc.lists["disabled-extensions"] = f"['{DOCK}']"
    apply(Gnome().plan(ctx))
    assert not installed.exists()


def test_our_own_extensions_name_themselves_right():
    shipped = load(layout.config_file(layout.REPO), repo=layout.REPO).gnome.extensions
    folders = list((layout.gnome_dir(layout.REPO) / "extensions").iterdir())
    assert folders
    for folder in folders:
        data, code = layout.gnome_extension(layout.REPO, folder.name)
        assert json.loads((data / "metadata.json").read_text())["uuid"] == folder.name in shipped
        assert (code / "extension.js").is_file()


@pytest.mark.parametrize(
    "archive", [_zip(uuid="other@example.com"), _zip(extra="../evil"), _zip(extra="/etc/evil")]
)
def test_an_unexpected_download_is_refused(ctx, monkeypatch, archive):
    _serve(monkeypatch, archive)
    with pytest.raises(OSError, match=re.escape(DOCK)):
        apply(Gnome().plan(ctx))


def test_a_download_from_elsewhere_is_refused(ctx, monkeypatch):
    _serve(monkeypatch, _zip(), path="@evil.example.com/x.zip")
    with pytest.raises(OSError, match="unexpected"):
        apply(Gnome().plan(ctx))


def test_the_distributions_own_dock_counts_and_a_disabled_one_stays_off(ctx, pc):
    def planned():
        return [c.summary for c in Gnome().plan(ctx) if "extension" in c.summary]

    assert planned()
    pc.lists["disabled-extensions"] = f"['{DOCK}']"
    assert not planned()
    pc.lists.clear()
    (gnome.SYSTEM_DATA / "gnome-shell/extensions" / UBUNTU_DOCK).mkdir(parents=True)
    assert not planned()


def test_an_installed_extension_is_only_switched_on(ctx, pc):
    (gnome.SYSTEM_DATA / "gnome-shell/extensions" / DOCK).mkdir(parents=True)
    assert any(c.summary == f"turn on GNOME extension {DOCK}" for c in Gnome().plan(ctx))
    pc.lists["enabled-extensions"] = f"['{DOCK}']"
    assert not any("extension" in c.summary for c in Gnome().plan(ctx))


def test_optional_extensions_are_installed_only_when_listed(ctx):
    assert not any(USAGE in c.summary for c in Gnome().plan(ctx))
    ctx.config = replace(ctx.config, gnome=replace(ctx.config.gnome, optional_extensions=(USAGE,)))
    assert any(USAGE in c.summary for c in Gnome().plan(ctx))


# --- the shipped data ---------------------------------------------------------------


def test_the_shipped_data_is_complete_and_logic_names_none_of_it():
    cfg = load(layout.config_file(layout.REPO), repo=layout.REPO).gnome
    assert cfg.enabled and len(cfg.extensions) == 10 and len(cfg.themes) >= 8
    assert cfg.optional_extensions == ()
    ini = (layout.gnome_dir(layout.REPO) / "dconf.ini").read_text()
    for key in (
        "'<Super>e'",
        "'<Super>Return'",
        "'<Primary><Alt>t'",
        "'<Super>v'",
        "'BOTTOM'",
        "'<Super>w'",
        "'<Super>i'",
        "<Shift>Escape'",
    ):
        assert key in ini, key
    code = "\n".join(p.read_text() for p in layout.code_dir(layout.REPO).rglob("*.py"))
    names = [*cfg.extensions, *(t if isinstance(t, str) else t.dnf or t.apt for t in cfg.themes)]
    assert not [n for n in names if n in code]
