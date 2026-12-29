"""Spec 0018: the PyPI package is a thin launcher. It finds (or sparse-clones) the user's repo and
runs that repo's code. Real git runs against a local upstream repo; only exec and the terminal are
faked."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from dotsmith.cli import launcher
from dotsmith.commands import repo
from dotsmith.core import paths
from dotsmith.host import layout, sparse

REPO = layout.REPO
GIT = ["git", "-c", "user.name=Ada Lovelace", "-c", "user.email=ada@example.com"]


def _git(cwd: Path, *argv: str) -> str:
    done = subprocess.run([*GIT, *argv], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout


@pytest.fixture
def upstream(tmp_path) -> Path:
    """A local 'GitHub': what a user needs, what they don't, and two commits (tag v1, then more)."""
    up = tmp_path / "upstream"
    for name, text in {
        "dotsmith/__init__.py": "",
        "dotsmith/__main__.py": "",
        "config/config.yaml": "packages: []\n",
        "config/modules/git/.gitconfig": "[user]\n",
        "config/modules/v1.txt": "one\n",
        "config/seed/s.txt": "seed\n",
        "web/index.html": "<html>\n",
        "tests/example.py": "x = 1\n",
        "docs/specs/0001.md": "# spec\n",
        "windows/install.ps1": "x\n",
        "user/.gitkeep": "",
    }.items():
        path = up / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(up.parent, "init", "-q", "-b", "main", str(up))
    _git(up, "config", "uploadpack.allowFilter", "true")  # what GitHub does
    _git(up, "add", "-A")
    _git(up, "commit", "-q", "-m", "one")
    _git(up, "tag", "v1")
    (up / "config/modules/v2.txt").write_text("two\n")
    _git(up, "add", "-A")
    _git(up, "commit", "-q", "-m", "two")
    return up


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine with the wheel installed (no config/ beside the code) and no repo yet."""
    site = tmp_path / "site-packages"
    site.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(launcher, "REPO", site)
    monkeypatch.setenv("HOME", str(home))
    for name in ("DOTFILES_DIR", "DOTFILES_REPO", "_ARGCOMPLETE", "DOTSMITH_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    calls: list = []
    monkeypatch.setattr(launcher, "_exec", lambda argv, env: calls.append((argv, env)))
    monkeypatch.setattr(launcher, "_terminal", lambda: False)
    monkeypatch.setattr(launcher, "_project_urls", lambda: ["Source, https://github.com/devcrypted/dotsmith"])
    machine = type("Machine", (), {})()
    machine.home, machine.calls = home, calls
    return machine


def _clone_from(monkeypatch, upstream: Path) -> None:
    monkeypatch.setenv("DOTFILES_REPO", f"file://{upstream}")


# --- when the launcher acts --------------------------------------------------------------------


def test_a_checkout_runs_the_cli_directly(monkeypatch):
    seen = []
    monkeypatch.setattr("dotsmith.cli.main.main", lambda argv=None: seen.append(argv) or 7)
    assert not launcher.packaged()  # the real repo has config/ beside dotsmith/
    assert launcher.main(["plan", "-y"]) == 7 and seen == [["plan", "-y"]]


def test_a_wheel_install_is_detected_by_the_missing_config(machine, tmp_path):
    assert launcher.packaged()
    _write(layout.config_file(launcher.REPO), "x: 1\n")
    assert not launcher.packaged()


# --- finding the repo -----------------------------------------------------------------------------


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _fake_repo(path: Path) -> Path:
    _write(layout.entry_point(path), "")
    _write(layout.config_file(path), "x: 1\n")
    return path


def test_the_repo_is_dotfiles_dir_then_the_default_and_is_re_run_with_its_own_code(machine, monkeypatch):
    default = _fake_repo(machine.home / ".dotfiles")
    assert launcher.main(["plan", "-y"]) == 0
    argv, env = machine.calls[-1]
    assert argv[1:] == ["-P", "-m", "dotsmith", "plan", "-y"]
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(default)
    other = _fake_repo(machine.home / "elsewhere")
    monkeypatch.setenv("DOTFILES_DIR", str(other))
    launcher.main(["status"])
    assert machine.calls[-1][1]["PYTHONPATH"].split(os.pathsep)[0] == str(other)


def test_the_current_folder_is_never_searched_for_dotsmith(machine):
    _fake_repo(machine.home / ".dotfiles")
    launcher.main(["plan"])
    assert "-P" in machine.calls[-1][0]  # python -P: a ./dotsmith/ in the folder you stand in is not imported


def test_a_repo_without_the_code_is_an_error_not_a_wrong_run(machine, capsys):
    folder = machine.home / ".dotfiles"
    _write(layout.config_file(folder), "x: 1\n")  # sparse checkout lost dotsmith/
    assert launcher.main(["plan"]) == 2 and machine.calls == []
    assert "no dotsmith/" in capsys.readouterr().err


def test_an_existing_folder_that_is_not_a_checkout_is_not_cloned_into(machine, capsys):
    (machine.home / ".dotfiles").mkdir()
    (machine.home / ".dotfiles" / "mine.txt").write_text("x")
    assert launcher.main(["plan", "--yes"]) == 2
    assert "not a dotsmith checkout" in capsys.readouterr().err and machine.calls == []


def test_help_and_completion_never_clone(machine, monkeypatch, capsys):
    assert launcher.main(["--help"]) == 0 and "launcher" in capsys.readouterr().out
    monkeypatch.setenv("_ARGCOMPLETE", "1")
    assert launcher.main(["pl"]) == 0
    assert not (machine.home / ".dotfiles").exists() and machine.calls == []


# --- no repo yet: ask, then a sparse clone ----------------------------------------------------------


def test_without_a_terminal_it_exits_2_and_names_the_flag(machine, upstream, monkeypatch, capsys):
    _clone_from(monkeypatch, upstream)
    assert launcher.main(["plan"]) == 2
    assert "--yes" in capsys.readouterr().err and not (machine.home / ".dotfiles").exists()


def test_yes_clones_without_asking_and_re_runs(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    assert launcher.main(["plan", "--yes"]) == 0
    clone = machine.home / ".dotfiles"
    assert layout.config_file(clone).exists()
    assert machine.calls[-1][0][1:] == [
        "-P",
        "-m",
        "dotsmith",
        "plan",
        "--yes",
    ]  # --yes still goes on to the CLI
    assert machine.calls[-1][1]["PYTHONPATH"].split(os.pathsep)[0] == str(clone)


def test_on_a_terminal_it_asks_and_a_no_clones_nothing(machine, upstream, monkeypatch, capsys):
    _clone_from(monkeypatch, upstream)
    monkeypatch.setattr(launcher, "_terminal", lambda: True)
    asked = []
    monkeypatch.setattr(launcher, "_ask", lambda q: asked.append(q) or "n")
    assert launcher.main(["plan"]) == 2
    assert f"file://{upstream}" in asked[0] and "~/.dotfiles" in asked[0]
    assert not (machine.home / ".dotfiles").exists()
    monkeypatch.setattr(launcher, "_ask", lambda q: "")  # Enter = yes
    assert launcher.main(["plan"]) == 0 and layout.config_file(machine.home / ".dotfiles").exists()


def test_the_clone_is_partial_and_sparse_and_keeps_history(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    for wanted in (layout.CODE, layout.CONFIG, layout.USER):
        assert (clone / wanted).exists(), wanted
    for unwanted in ("web", "tests", "docs", "windows"):
        assert not (clone / unwanted).exists(), unwanted
    assert _git(clone, "config", "core.sparseCheckout").strip() == "true"
    assert _git(clone, "config", "remote.origin.partialclonefilter").strip() == "blob:none"
    assert not (clone / ".git" / "shallow").exists()  # never --depth: update merges need the history
    assert int(_git(clone, "rev-list", "--count", "HEAD")) == 2


def test_ref_pins_a_tag_and_is_not_passed_on(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes", "--ref", "v1"])
    clone = machine.home / ".dotfiles"
    assert (layout.modules_dir(clone) / "v1.txt").exists() and not (
        layout.modules_dir(clone) / "v2.txt"
    ).exists()
    assert "--ref" not in machine.calls[-1][0] and "v1" not in machine.calls[-1][0]


def test_missing_git_is_a_clear_exit_2(machine, upstream, monkeypatch, capsys):
    _clone_from(monkeypatch, upstream)
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    assert launcher.main(["plan", "--yes"]) == 2
    assert "git" in capsys.readouterr().err


# --- the URL ----------------------------------------------------------------------------------------


def test_the_known_url_is_the_environment_then_source_yaml_and_the_project_url_is_the_metadata(
    machine, monkeypatch
):
    assert launcher.known_url() == ""  # nothing chosen yet: the project's repo is never assumed
    assert launcher.project_url() == "https://github.com/devcrypted/dotsmith"
    paths.write_source("https://example.com/me/dots.git")
    assert launcher.known_url() == "https://example.com/me/dots.git"
    monkeypatch.setenv("DOTFILES_REPO", "git@github.com:me/mine.git")
    assert launcher.known_url() == "git@github.com:me/mine.git"


@pytest.mark.parametrize(
    "bad",
    [
        "http://example.com/x.git",
        "ext::sh -c id",
        "--upload-pack=id",
        "/tmp/local",
        "ssh://h/x",
        "https://",
        "",
    ],
)
def test_other_urls_are_refused(machine, monkeypatch, bad, capsys):
    monkeypatch.setenv("DOTFILES_REPO", bad)
    assert launcher.main(["plan", "--yes"]) == 2
    assert not (machine.home / ".dotfiles").exists() and machine.calls == []


def test_the_default_url_matches_install_sh():
    pyproject = layout.pyproject(REPO).read_text()
    source = re.search(r'^Source = "([^"]+)"', pyproject, re.M).group(1)
    shell = re.search(r'REPO_URL="\$\{DOTFILES_REPO:-([^}]+)\}"', layout.installer(REPO).read_text()).group(1)
    assert shell.removesuffix(".git") == source.removesuffix(".git")


# --- which folders ------------------------------------------------------------------------------------


def test_update_checks_out_what_upstream_added_inside_the_runtime_folders_and_nothing_else(
    machine, upstream, monkeypatch
):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    _write(upstream / "config/seed/s2.txt", "again\n")
    _write(upstream / "web/new.html", "<html>\n")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "-q", "-m", "more")
    assert repo.update(clone)["merged"] == 1
    assert (layout.seeds_dir(clone) / "s2.txt").exists() and not (clone / "web").exists()


def test_a_user_commit_and_an_upstream_merge_both_work_in_a_sparse_clone(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    _git(clone, "config", "user.name", "Ada Lovelace")  # a merge commit needs an identity
    _git(clone, "config", "user.email", "ada@example.com")
    layout.user_config(clone).write_text("aliases: {gs: git status}\n")
    _git(clone, "add", "user")
    _git(clone, "commit", "-q", "-m", "mine")
    (layout.modules_dir(upstream) / "v3.txt").write_text("three\n")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "-q", "-m", "three")
    assert repo.update(clone)["merged"] == 1
    assert (layout.modules_dir(clone) / "v3.txt").exists()
    assert layout.user_config(clone).read_text().startswith("aliases")


def test_a_full_clone_keeps_every_folder_after_update(tmp_path, upstream):
    full = tmp_path / "full"
    _git(tmp_path, "clone", "-q", str(upstream), str(full))
    _write(upstream / "config/new.txt", "x\n")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "-q", "-m", "more")
    repo.update(full)
    assert (full / "web/index.html").exists()  # not sparse: nothing hidden


# --- which repo this machine uses (spec 0019) -------------------------------------------------------


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """A `gh` that makes the 'new GitHub repo' as a local bare repo and pushes to it."""
    bare = tmp_path / "mine.git"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "gh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        '[[ -z "${FAKE_GH_FAIL:-}" ]] || { echo "not logged in" >&2; exit 1; }\n'
        'if [[ "$2" == view ]]; then exit 1; fi\n'
        'for ((i = 1; i <= $#; i++)); do [[ "${!i}" == --source ]] && src="${@:i+1:1}"; done\n'
        f'git init -q --bare "{bare}" && git -C "$src" remote add origin "file://{bare}" \\\n'
        '  && git -C "$src" push -q origin HEAD\n'
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bare


def _terminal_says(monkeypatch, *answers: str) -> list[str]:
    monkeypatch.setattr(launcher, "_terminal", lambda: True)
    given = list(answers)
    asked: list[str] = []
    monkeypatch.setattr(launcher, "_ask", lambda q: asked.append(q) or given.pop(0))
    return asked


def test_no_repo_chosen_and_no_terminal_exits_2_naming_repo_and_never_clones_upstream(machine, capsys):
    assert launcher.main(["plan", "--yes"]) == 2
    assert "--repo" in capsys.readouterr().err
    assert not (machine.home / ".dotfiles").exists() and not paths.source_file().exists()


def test_repo_flag_clones_it_remembers_it_and_is_not_passed_to_the_cli(machine, upstream):
    assert launcher.main(["plan", "--yes", "--repo", f"file://{upstream}"]) == 0
    assert "--repo" not in machine.calls[-1][0] and f"file://{upstream}" not in machine.calls[-1][0]
    assert paths.read_source() == {"url": f"file://{upstream}"}
    import shutil

    shutil.rmtree(machine.home / ".dotfiles")  # a new clone on the same machine needs no flag now
    assert launcher.main(["plan", "--yes"]) == 0 and layout.config_file(machine.home / ".dotfiles").exists()


def test_two_machines_two_repos(machine, upstream, tmp_path, monkeypatch):
    other = tmp_path / "other"
    _git(upstream.parent, "clone", "-q", str(upstream), str(other))
    _git(other, "config", "uploadpack.allowFilter", "true")
    (other / "marker.txt").write_text("b")
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "b")
    launcher.main(["plan", "--yes", "--repo", f"file://{upstream}"])
    assert not (machine.home / ".dotfiles/marker.txt").exists()
    monkeypatch.setenv("DOTSMITH_HOME", str(tmp_path / "machine-b"))
    monkeypatch.setenv("DOTFILES_DIR", str(tmp_path / "b-dots"))
    launcher.main(["plan", "--yes", "--repo", f"file://{other}"])
    assert (tmp_path / "b-dots/marker.txt").exists()
    assert paths.read_source() == {"url": f"file://{other}", "path": str(tmp_path / "b-dots")}


def test_on_a_terminal_option_1_takes_a_pasted_url(machine, upstream, monkeypatch):
    asked = _terminal_says(monkeypatch, "1", f"file://{upstream}")
    assert launcher.main(["plan"]) == 0
    assert any("Repo URL" in q for q in asked)
    assert paths.read_source()["url"] == f"file://{upstream}"
    assert layout.config_file(machine.home / ".dotfiles").exists()


def test_option_3_uses_the_project_repo_read_only_and_says_so(machine, upstream, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "project_url", lambda: f"file://{upstream}")
    _terminal_says(monkeypatch, "3")
    assert launcher.main(["plan"]) == 0
    assert "read-only" in capsys.readouterr().out
    assert paths.read_source()["url"] == f"file://{upstream}"


def test_option_2_makes_your_own_private_copy_and_remembers_that_one(machine, upstream, fake_gh, monkeypatch):
    monkeypatch.setattr(launcher, "project_url", lambda: f"file://{upstream}")
    _terminal_says(monkeypatch, "2", "")
    assert launcher.main(["plan"]) == 0
    clone = machine.home / ".dotfiles"
    assert _git(clone, "remote", "get-url", "origin").strip() == f"file://{fake_gh}"
    assert _git(clone, "remote", "get-url", "upstream").strip() == f"file://{upstream}"
    assert paths.read_source()["url"] == f"file://{fake_gh}"
    assert layout.user_config(clone).exists()
    assert not (clone / "web").exists() and sparse.is_sparse(clone)
    assert _git(fake_gh, "rev-list", "--count", "--all").strip() == "2"  # the whole history arrived


def test_option_2_stops_clearly_without_gh_or_when_logged_out(
    machine, upstream, fake_gh, monkeypatch, capsys
):
    monkeypatch.setattr(launcher, "project_url", lambda: f"file://{upstream}")
    _terminal_says(monkeypatch, "2", "")
    monkeypatch.setenv("FAKE_GH_FAIL", "1")
    assert launcher.main(["plan"]) == 2
    assert "gh auth login" in capsys.readouterr().err and not paths.source_file().exists()
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # no gh at all
    monkeypatch.setattr(launcher.shutil, "which", lambda name: "/usr/bin/git" if name == "git" else None)
    _terminal_says(monkeypatch, "2", "")
    assert launcher.main(["plan"]) == 2
    assert "gh" in capsys.readouterr().err


def test_a_clone_the_user_cannot_read_points_at_gh_login_and_dotsmith_ssh(machine, tmp_path, capsys):
    assert launcher.main(["plan", "--yes", "--repo", f"file://{tmp_path}/no-such-repo"]) == 2
    err = capsys.readouterr().err
    assert "gh auth login" in err and "dotsmith ssh" in err and not paths.source_file().exists()


def test_an_unknown_choice_clones_nothing(machine, monkeypatch):
    _terminal_says(monkeypatch, "")
    assert launcher.main(["plan"]) == 2 and not (machine.home / ".dotfiles").exists()


# --- clones that are not usable as they are (spec 0021) ----------------------------------------------


def _old_clone(tmp_path: Path, target: Path) -> Path:
    """A clone of a repo from before the current layout: config.yaml at its root."""
    old = tmp_path / "old-dotfiles"
    _write(old / "config.yaml", "packages: []\n")
    _write(old / "install.sh", "")
    _git(tmp_path, "init", "-q", "-b", "main", str(old))
    _git(old, "add", "-A")
    _git(old, "commit", "-q", "-m", "old")
    _git(tmp_path, "clone", "-q", f"file://{old}", str(target))
    return target


def _backups(home: Path) -> list[Path]:
    return sorted(home.glob(".dotfiles.old-*"))


@pytest.mark.parametrize("where", [".dotfiles", "dotfiles"])
def test_an_older_clone_is_set_aside_and_never_deleted(machine, upstream, tmp_path, where, capsys):
    _old_clone(tmp_path, machine.home / where)
    assert launcher.main(["plan", "--yes", "--repo", f"file://{upstream}"]) == 0
    (backup,) = _backups(machine.home)
    assert (backup / "install.sh").exists() and not (machine.home / "dotfiles").exists()
    assert layout.config_file(machine.home / ".dotfiles").exists()
    assert str(backup.name) in capsys.readouterr().out


def test_an_older_clone_is_kept_when_you_say_no(machine, upstream, tmp_path, monkeypatch):
    clone = _old_clone(tmp_path, machine.home / ".dotfiles")
    _terminal_says(monkeypatch, "n")
    assert launcher.main(["plan", "--repo", f"file://{upstream}"]) == 2
    assert (clone / "install.sh").exists() and not _backups(machine.home) and machine.calls == []


def test_an_older_clone_without_a_terminal_or_yes_is_left_alone(machine, upstream, tmp_path, capsys):
    clone = _old_clone(tmp_path, machine.home / ".dotfiles")
    assert launcher.main(["plan", "--repo", f"file://{upstream}"]) == 2
    assert (clone / "install.sh").exists() and "--yes" in capsys.readouterr().err


@pytest.mark.parametrize("work", ["edited", "new", "commit", "stash"])
def test_an_older_clone_with_unsaved_work_stops_even_with_yes(machine, upstream, tmp_path, work, capsys):
    clone = _old_clone(tmp_path, machine.home / ".dotfiles")
    (clone / ("mine.txt" if work == "new" else "config.yaml")).write_text("mine\n")
    if work == "commit":
        _git(clone, "commit", "-q", "-a", "-m", "my change")
    if work == "stash":
        _git(clone, "stash")
    assert launcher.main(["plan", "--yes", "--repo", f"file://{upstream}"]) == 2
    err = capsys.readouterr().err
    assert {"edited": "config.yaml", "new": "mine.txt", "commit": "my change", "stash": "stash"}[work] in err
    assert clone.is_dir() and not _backups(machine.home) and machine.calls == []


def test_a_dotfiles_folder_that_is_not_ours_is_never_touched(machine, upstream):
    _write(machine.home / "dotfiles/notes.txt", "mine\n")
    assert launcher.main(["plan", "--yes", "--repo", f"file://{upstream}"]) == 0
    assert (machine.home / "dotfiles/notes.txt").exists() and not _backups(machine.home)


def test_the_older_repos_url_is_not_used_again(machine, upstream, tmp_path, monkeypatch):
    clone = _old_clone(tmp_path, machine.home / ".dotfiles")
    paths.write_source(_git(clone, "remote", "get-url", "origin").strip())
    monkeypatch.setattr(launcher, "project_url", lambda: f"file://{upstream}")
    _terminal_says(monkeypatch, "y", "3")
    assert launcher.main(["plan"]) == 0
    assert paths.read_source()["url"] == f"file://{upstream}"


def test_a_clone_that_stopped_halfway_is_finished(machine, upstream):
    clone = machine.home / ".dotfiles"
    _git(machine.home, "clone", "-q", "--filter=blob:none", "--sparse", f"file://{upstream}", str(clone))
    assert not layout.config_file(clone).exists()  # what 0.1.0 left behind
    assert launcher.main(["plan", "--yes"]) == 0
    assert layout.config_file(clone).exists() and not _backups(machine.home)
    assert paths.read_source()["url"] == f"file://{upstream}"


def test_a_repo_in_the_older_layout_is_refused_and_leaves_nothing(machine, tmp_path, capsys):
    _old_clone(tmp_path, tmp_path / "x")
    assert launcher.main(["plan", "--yes", "--repo", f"file://{tmp_path / 'old-dotfiles'}"]) == 2
    assert "layout" in capsys.readouterr().err
    assert not (machine.home / ".dotfiles").exists() and not paths.source_file().exists()


def test_the_private_copy_asks_for_a_name_and_again_when_it_is_taken(
    machine, upstream, fake_gh, monkeypatch, capsys
):
    monkeypatch.setattr(launcher, "project_url", lambda: f"file://{upstream}")
    gh = Path(os.environ["PATH"].split(os.pathsep)[0]) / "gh"
    gh.write_text(
        gh.read_text().replace(
            "== view ]]; then exit 1; fi", '== view ]]; then [[ "$3" == dotfiles ]]; exit; fi'
        )
    )
    asked = _terminal_says(monkeypatch, "2", "dotfiles", "my-dotfiles")
    assert launcher.main(["plan"]) == 0
    assert sum("name" in q.lower() for q in asked) == 2 and "already" in capsys.readouterr().out
    assert paths.read_source()["url"] == f"file://{fake_gh}"
