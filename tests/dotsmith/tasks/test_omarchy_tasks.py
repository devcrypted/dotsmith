"""Spec 0034: debloat, keep and defaults, and how the shared tasks behave on Omarchy."""

from __future__ import annotations

from dataclasses import replace

import pytest

from dotsmith.core.config import App, Config, Docker, Omarchy, Remove, Shells
from dotsmith.pkg.pacman import Pacman
from dotsmith.tasks import TASKS, active, apps, debloat, defaults, docker, keep
from dotsmith.tasks.packages import Packages
from tests.conftest import FACTS, apply, write

OMARCHY = replace(FACTS, distro="omarchy", distro_id="omarchy", family="omarchy", codename="", version="4")
REMOVE = Remove(packages=("aether", "obsidian"), web_apps=("HEY", "Google Photos"), kept="~/google-apps")


class Fake(Pacman):
    def __init__(self, have=(), dependencies=()):
        super().__init__(OMARCHY)
        self.have, self.dependencies, self.log = set(have), set(dependencies), []

    def missing(self, packages):
        return [p for p in dict.fromkeys(packages) if p not in self.have]

    def installed(self, packages):
        return set(packages) & self.have

    def install(self, packages, reinstall=False):
        self.log.append(("install", *packages))
        self.have |= set(packages)

    def remove(self, packages):
        self.log.append(("remove", *packages))
        self.have -= set(packages)

    def leftovers(self, packages):
        return [p for p in packages if p in self.dependencies]

    def mark_wanted(self, packages):
        self.log.append(("wanted", *packages))
        self.dependencies -= set(packages)


@pytest.fixture
def omarchy(make_ctx):
    def make(pm=None, **config):
        ctx = make_ctx(Config(shells=Shells(default="bash", install=("bash",)), **config))
        ctx.facts, ctx.pm = OMARCHY, pm or Fake()
        return ctx

    return make


@pytest.fixture
def ran(monkeypatch):
    calls = []
    for module in (debloat, defaults, docker, apps):
        monkeypatch.setattr(module, "run", lambda argv, **kw: calls.append(list(argv)))
    return calls


def test_the_new_tasks_stay_off_everywhere_else(make_ctx):
    ctx = make_ctx(Config(omarchy=Omarchy(remove=REMOVE, keep=("fzf",), defaults={"browser": "brave"})))
    assert not any(active(t, ctx) for t in TASKS if t.name in ("debloat", "keep", "defaults"))


def test_skip_tasks_turns_a_task_off_and_its_packages_too(omarchy):
    ctx = omarchy(skip_tasks=("git", "shells"))
    assert not any(active(t, ctx) for t in TASKS if t.name in ("git", "shells"))
    assert Packages().plan(ctx) == []


# -- debloat ------------------------------------------------------------------------------


def _launcher(ctx, *names):
    for name in names:
        write(ctx.home / f".local/share/applications/{name}.desktop", "[Desktop Entry]\n")


def test_debloat_removes_each_thing_once(omarchy, ran):
    ctx = omarchy(Fake(have=["aether"]), omarchy=Omarchy(remove=REMOVE))
    _launcher(ctx, "HEY", "Mine")
    task = debloat.Debloat()
    changes = task.plan(ctx)
    assert [c.summary for c in changes] == [
        "remove 1 preinstalled package(s): aether",
        "remove 1 preinstalled web app(s): HEY",
    ]
    apply(changes)
    task.commit(ctx)
    assert ctx.pm.log == [("remove", "aether")]
    assert [argv[-4:] for argv in ran] == [["omarchy", "webapp", "remove", "HEY"]]  # never the user's own
    _launcher(ctx, "HEY", "Google Photos")  # added by the user, later
    assert task.plan(ctx) == []


def test_web_apps_of_omarchys_google_service_stay(omarchy):
    ctx = omarchy(omarchy=Omarchy(remove=REMOVE))
    _launcher(ctx, "HEY", "Google Photos")
    write(ctx.home / "google-apps", "Gmail\nGoogle Photos\n")
    (change,) = debloat.Debloat().plan(ctx)
    assert change.summary.endswith(": HEY")


def test_what_the_user_installs_later_stays(omarchy, ran):
    ctx = omarchy(Fake(have=["obsidian"]), omarchy=Omarchy(remove=REMOVE))
    apply(debloat.Debloat().plan(ctx))
    debloat.Debloat().commit(ctx)
    ctx.pm.have.add("obsidian")
    assert debloat.Debloat().plan(ctx) == []


def test_a_package_the_config_also_installs_is_not_removed(omarchy):
    ctx = omarchy(Fake(have=["aether", "obsidian"]), packages=("obsidian",), omarchy=Omarchy(remove=REMOVE))
    (change,) = debloat.Debloat().plan(ctx)
    assert change.summary.endswith(": aether")


def test_a_failed_removal_is_tried_again(omarchy, monkeypatch):
    """Progress is saved per item, so a run that stops half way repeats only what is left."""
    ctx = omarchy(Fake(have=["aether"]), omarchy=Omarchy(remove=REMOVE))
    _launcher(ctx, "HEY")
    changes = debloat.Debloat().plan(ctx)
    changes[0].apply()
    assert [c.summary for c in debloat.Debloat().plan(ctx)] == ["remove 1 preinstalled web app(s): HEY"]


def test_omarchy_is_told_the_preinstalls_are_gone(omarchy, ran):
    """Omarchy's own marker: without it the keys for the removed apps keep pointing at them."""
    remove = replace(REMOVE, mark="~/.local/state/omarchy/preinstalls-removed")
    ctx = omarchy(Fake(have=["aether"]), omarchy=Omarchy(remove=remove))
    apply(debloat.Debloat().plan(ctx))
    assert (ctx.home / ".local/state/omarchy/preinstalls-removed").exists()
    debloat.Debloat().commit(ctx)
    assert debloat.Debloat().plan(ctx) == []


# -- keep ---------------------------------------------------------------------------------


def test_keep_marks_only_what_the_config_wants(omarchy):
    ctx = omarchy(Fake(have=["fzf", "jq"], dependencies=["fzf", "other"]), packages=("fzf", "jq"))
    (change,) = keep.Keep().plan(ctx)
    assert "fzf" in change.summary and "jq" not in change.summary
    change.apply()
    assert ctx.pm.log == [("wanted", "fzf")]
    assert keep.Keep().plan(ctx) == []


def test_aur_packages_are_kept_too(omarchy):
    ctx = omarchy(Fake(have=["todo"], dependencies=["todo"]), apps={"todo": App(aur=("todo",))})
    assert len(keep.Keep().plan(ctx)) == 1


# -- defaults -----------------------------------------------------------------------------


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.setattr(defaults, "_current", lambda kind: "other")
    monkeypatch.setattr(defaults.shutil, "which", lambda name: f"/usr/bin/{name}")


def test_defaults_are_set_once(omarchy, ran, desktop):
    ctx = omarchy(omarchy=Omarchy(defaults={"agent": "claude", "browser": "brave"}))
    apply(defaults.Defaults().plan(ctx))
    assert ran == [
        ["omarchy", "default", "agent", "--select", "claude"],
        ["omarchy", "default", "browser", "brave"],
    ]
    assert defaults.Defaults().plan(ctx) == []  # also when the menu now says something else


def test_a_new_value_in_the_config_is_set(omarchy, ran, desktop):
    ctx = omarchy(omarchy=Omarchy(defaults={"browser": "brave"}))
    apply(defaults.Defaults().plan(ctx))
    ctx.config = replace(ctx.config, omarchy=Omarchy(defaults={"browser": "chromium"}))
    assert [c.summary for c in defaults.Defaults().plan(ctx)] == ["set the default browser to chromium"]


def test_a_default_that_is_already_right_is_only_remembered(omarchy, ran, desktop, monkeypatch):
    monkeypatch.setattr(defaults, "_current", lambda kind: "brave")
    ctx = omarchy(omarchy=Omarchy(defaults={"browser": "brave"}))
    assert defaults.Defaults().plan(ctx) == []
    defaults.Defaults().commit(ctx)
    monkeypatch.setattr(defaults, "_current", lambda kind: "chromium")
    assert defaults.Defaults().plan(ctx) == []


def test_a_missing_program_is_never_set(omarchy, ran, desktop, monkeypatch):
    """Omarchy would open a terminal window to install it."""
    monkeypatch.setattr(defaults.shutil, "which", lambda name: None)
    ctx = omarchy(omarchy=Omarchy(defaults={"editor": "code"}))
    (change,) = defaults.Defaults().plan(ctx)  # the plan can't know yet: apps install first
    change.apply()
    assert ran == []
    assert "code" in ctx.notes[0]
    assert len(defaults.Defaults().plan(ctx)) == 1


def test_a_program_with_another_name_is_recognised(omarchy, ran, desktop, monkeypatch):
    monkeypatch.setattr(
        defaults.shutil, "which", lambda name: name if name == "google-chrome-stable" else None
    )
    programs = {"chrome": "google-chrome-stable"}
    ctx = omarchy(omarchy=Omarchy(defaults={"browser": "chrome"}, programs=programs))
    apply(defaults.Defaults().plan(ctx))
    assert ran == [["omarchy", "default", "browser", "chrome"]]


def test_without_a_desktop_session_defaults_wait(omarchy, monkeypatch):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    ctx = omarchy(omarchy=Omarchy(defaults={"browser": "brave"}))
    assert defaults.Defaults().plan(ctx) == []
    assert "desktop" in ctx.notes[0]


# -- shared tasks -------------------------------------------------------------------------


def test_docker_is_never_installed_and_the_group_is_a_choice(omarchy, ran, monkeypatch):
    monkeypatch.setattr(docker, "_in_docker_group", lambda user: False)
    monkeypatch.setattr(docker.shutil, "which", lambda name: None)
    assert docker.Docker().plan(omarchy(docker=Docker(enabled=True))) == []
    (change,) = docker.Docker().plan(omarchy(docker=Docker(enabled=True, sudoless=True)))
    assert change.summary == "add tester to the docker group"


def test_aur_apps_are_built_with_yay(omarchy, ran):
    ctx = omarchy(apps={"todo": App(aur=("todo-bin",))})
    assert active(apps.Apps(), ctx)
    (change,) = apps.Apps().plan(ctx)
    assert change.summary == "install todo (AUR todo-bin)"
    change.apply()
    assert ran == [["omarchy", "pkg", "aur", "add", "todo-bin"]]
    ctx.pm.have.add("todo-bin")
    assert apps.Apps().plan(ctx) == []


def test_an_apps_setup_command_runs_once_after_its_packages(omarchy, ran):
    ctx = omarchy(Fake(), apps={"zed": App(pacman=("zed",), omarchy=("omazed", "setup"))})
    (change,) = apps.Apps().plan(ctx)
    assert change.summary == "set up zed for Omarchy (omazed setup)"
    change.apply()
    assert ran == [["omazed", "setup"]]
    assert apps.Apps().plan(ctx) == []


def test_mise_is_not_installed_from_a_repo_there(omarchy, monkeypatch):
    from dotsmith.tasks import mise

    monkeypatch.setattr(mise.shutil, "which", lambda name: None)
    ctx = omarchy(tools={"hugo": "latest"})
    assert not any("install mise" in c.summary for c in mise.Mise().plan(ctx))
