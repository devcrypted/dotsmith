"""Spec 0018: the PyPI package is a thin launcher. It finds (or sparse-clones) the user's repo and
runs that repo's code. Real git runs against a local upstream repo; only exec and the terminal are
faked."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from dotkit import launcher, repo, sparse

REPO = Path(__file__).resolve().parent.parent
GIT = ["git", "-c", "user.name=Ada Lovelace", "-c", "user.email=ada@example.com"]


def _git(cwd: Path, *argv: str) -> str:
    done = subprocess.run([*GIT, *argv], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout


@pytest.fixture
def upstream(tmp_path) -> Path:
    """A local 'GitHub': what a user needs, what they don't, and two commits (tag v1, then more)."""
    up = tmp_path / "upstream"
    for name, text in {
        "dotkit/__init__.py": "",
        "config.yaml": "packages: []\n",
        "runtime-paths.txt": "# what a user needs\ndotkit\nhome\nuser\n",
        "home/git/.gitconfig": "[user]\n",
        "home/v1.txt": "one\n",
        "seed/s.txt": "seed\n",
        "web/index.html": "<html>\n",
        "tests/test_x.py": "x = 1\n",
        "specs/0001.md": "# spec\n",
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
    (up / "home/v2.txt").write_text("two\n")
    _git(up, "add", "-A")
    _git(up, "commit", "-q", "-m", "two")
    return up


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine with the wheel installed (no config.yaml beside the code) and no repo yet."""
    site = tmp_path / "site-packages"
    site.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(launcher, "REPO", site)
    monkeypatch.setenv("HOME", str(home))
    for name in ("DOTFILES_DIR", "DOTFILES_REPO", "_ARGCOMPLETE"):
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
    monkeypatch.setattr("dotkit.cli.main", lambda argv=None: seen.append(argv) or 7)
    assert not launcher.packaged()  # the real repo has a config.yaml beside dotkit/
    assert launcher.main(["plan", "-y"]) == 7 and seen == [["plan", "-y"]]


def test_a_wheel_install_is_detected_by_the_missing_config(machine, tmp_path):
    assert launcher.packaged()
    (launcher.REPO / "config.yaml").write_text("x: 1\n")
    assert not launcher.packaged()


# --- finding the repo -----------------------------------------------------------------------------


def _fake_repo(path: Path) -> Path:
    (path / "dotkit").mkdir(parents=True)
    (path / "dotkit" / "__init__.py").write_text("")
    (path / "config.yaml").write_text("x: 1\n")
    return path


def test_the_repo_is_dotfiles_dir_then_the_default_and_is_re_run_with_its_own_code(machine, monkeypatch):
    default = _fake_repo(machine.home / ".dotfiles")
    assert launcher.main(["plan", "-y"]) == 0
    argv, env = machine.calls[-1]
    assert argv[1:] == ["-m", "dotkit", "plan", "-y"]
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(default)
    other = _fake_repo(machine.home / "elsewhere")
    monkeypatch.setenv("DOTFILES_DIR", str(other))
    launcher.main(["status"])
    assert machine.calls[-1][1]["PYTHONPATH"].split(os.pathsep)[0] == str(other)


def test_a_repo_without_dotkit_is_an_error_not_a_wrong_run(machine, capsys):
    folder = machine.home / ".dotfiles"
    folder.mkdir()
    (folder / "config.yaml").write_text("x: 1\n")  # sparse checkout lost dotkit/
    assert launcher.main(["plan"]) == 2 and machine.calls == []
    assert "no dotkit/" in capsys.readouterr().err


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
    assert (clone / "config.yaml").exists()
    assert machine.calls[-1][0][1:] == ["-m", "dotkit", "plan", "--yes"]  # --yes still goes on to the CLI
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
    assert launcher.main(["plan"]) == 0 and (machine.home / ".dotfiles/config.yaml").exists()


def test_the_clone_is_partial_and_sparse_and_keeps_history(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    for wanted in ("dotkit", "home", "user", "config.yaml", "runtime-paths.txt"):
        assert (clone / wanted).exists(), wanted
    for unwanted in ("web", "tests", "specs", "windows", "seed"):
        assert not (clone / unwanted).exists(), unwanted
    assert _git(clone, "config", "core.sparseCheckout").strip() == "true"
    assert _git(clone, "config", "remote.origin.partialclonefilter").strip() == "blob:none"
    assert not (clone / ".git" / "shallow").exists()  # never --depth: update merges need the history
    assert int(_git(clone, "rev-list", "--count", "HEAD")) == 2


def test_ref_pins_a_tag_and_is_not_passed_on(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes", "--ref", "v1"])
    clone = machine.home / ".dotfiles"
    assert (clone / "home/v1.txt").exists() and not (clone / "home/v2.txt").exists()
    assert "--ref" not in machine.calls[-1][0] and "v1" not in machine.calls[-1][0]


def test_missing_git_is_a_clear_exit_2(machine, upstream, monkeypatch, capsys):
    _clone_from(monkeypatch, upstream)
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    assert launcher.main(["plan", "--yes"]) == 2
    assert "git" in capsys.readouterr().err


# --- the URL ----------------------------------------------------------------------------------------


def test_the_url_is_the_environment_then_the_package_metadata(machine, monkeypatch):
    assert launcher.clone_url() == "https://github.com/devcrypted/dotsmith"
    monkeypatch.setenv("DOTFILES_REPO", "git@github.com:me/mine.git")
    assert launcher.clone_url() == "git@github.com:me/mine.git"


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
    pyproject = (REPO / "pyproject.toml").read_text()
    source = re.search(r'^Source = "([^"]+)"', pyproject, re.M).group(1)
    shell = re.search(r'REPO_URL="\$\{DOTFILES_REPO:-([^}]+)\}"', (REPO / "install.sh").read_text()).group(1)
    assert shell.removesuffix(".git") == source.removesuffix(".git")


# --- which folders (runtime-paths.txt) -------------------------------------------------------------------


def test_the_list_is_read_with_comments_dropped_and_user_and_dotkit_always_in(tmp_path):
    (tmp_path / "runtime-paths.txt").write_text("# c\n\nhome\n  presets  \nhome\n")
    assert sparse.read(tmp_path) == ["home", "presets", "dotkit", "user"]


@pytest.mark.parametrize("bad", ["../etc", "/etc", "-x", "a/../b", "a b", ".git/hooks"])
def test_unsafe_entries_are_refused(tmp_path, bad):
    (tmp_path / "runtime-paths.txt").write_text(f"home\n{bad}\n")
    with pytest.raises(sparse.SparseError):
        sparse.read(tmp_path)


def test_a_missing_list_is_an_error(tmp_path):
    with pytest.raises(sparse.SparseError, match=r"runtime-paths\.txt"):
        sparse.read(tmp_path)


def test_the_shipped_list_has_what_the_code_reads_and_nothing_a_user_does_not_need():
    listed = set(sparse.read(REPO))
    assert {"dotkit", "user", "home", "presets", "seed", "skills", "desktop", "scripts", "data"} <= listed
    assert not {"web", "tests", "specs", "windows", ".github"} & listed
    # Every folder the code reads from the repo is listed: scan for `repo / "folder"` and friends.
    used = set()
    for source in (REPO / "dotkit").rglob("*.py"):
        text = source.read_text()
        used |= set(re.findall(r'(?:REPO|\brepo|ctx\.repo|home_dir\.parent)\s*/\s*"([A-Za-z0-9_-]+)"', text))
        used |= set(re.findall(r'__file__"?\)?\.resolve\(\)\.parent\.parent\s*/\s*"([A-Za-z0-9_-]+)', text))
    folders = {name for name in used if (REPO / name).is_dir()}
    assert folders - {"windows"} <= listed, (
        folders - listed
    )  # `windows` is only for `dotsmith catalog`, a maintainer's


def test_update_applies_a_folder_that_upstream_added_to_the_list(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    assert not (clone / "seed").exists()
    (upstream / "runtime-paths.txt").write_text("dotkit\nhome\nseed\nuser\n")
    _git(upstream, "commit", "-q", "-am", "a new folder")
    assert repo.update(clone)["merged"] == 1
    assert (clone / "seed/s.txt").exists() and not (clone / "web").exists()


def test_a_user_commit_and_an_upstream_merge_both_work_in_a_sparse_clone(machine, upstream, monkeypatch):
    _clone_from(monkeypatch, upstream)
    launcher.main(["plan", "--yes"])
    clone = machine.home / ".dotfiles"
    _git(clone, "config", "user.name", "Ada Lovelace")  # a merge commit needs an identity
    _git(clone, "config", "user.email", "ada@example.com")
    (clone / "user/config.yaml").write_text("aliases: {gs: git status}\n")
    _git(clone, "add", "user")
    _git(clone, "commit", "-q", "-m", "mine")
    (upstream / "home/v3.txt").write_text("three\n")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "-q", "-m", "three")
    assert repo.update(clone)["merged"] == 1
    assert (clone / "home/v3.txt").exists() and (clone / "user/config.yaml").read_text().startswith("aliases")


def test_a_full_clone_is_left_alone_by_update(tmp_path, upstream):
    full = tmp_path / "full"
    _git(tmp_path, "clone", "-q", str(upstream), str(full))
    (upstream / "runtime-paths.txt").write_text("dotkit\nuser\n")
    _git(upstream, "commit", "-q", "-am", "narrower")
    repo.update(full)
    assert (full / "web/index.html").exists()  # not sparse: nothing hidden
