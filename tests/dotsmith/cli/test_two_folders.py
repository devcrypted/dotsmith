"""Spec 0024: dotsmith in its own folder, and a repo with only the user's files."""

# ruff: noqa: F811 - the fixtures come from test_launcher

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

from dotsmith.cli import launcher
from dotsmith.commands import repo, split
from dotsmith.core import checks, paths
from dotsmith.core.config import load
from dotsmith.host import layout, sparse

from .test_launcher import _git, _terminal_says, _write, fake_gh, machine, upstream  # noqa: F401

FILES = {".gitignore", "README.md", "config.yaml"}
PROJECT = "https://github.com/devcrypted/dotsmith"


@pytest.fixture(autouse=True)
def identity(monkeypatch):
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Ada Lovelace")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "ada@example.com")


def _tracked(folder: Path, ref: str = "HEAD") -> set[str]:
    return set(_git(folder, "ls-tree", "-r", "--name-only", ref).splitlines())


def _own(machine) -> Path:
    return machine.home / ".dotfiles"


def _engine(machine) -> Path:
    return machine.home / ".local/share/dotsmith"


# --- the first run ------------------------------------------------------------------------------------


def test_a_new_repo_on_github_holds_only_the_users_files(machine, upstream, fake_gh, monkeypatch):
    _terminal_says(monkeypatch, "2", "")
    assert launcher.main(["plan"]) == 0
    assert _tracked(fake_gh, "main") == FILES and _tracked(_own(machine)) == FILES
    assert not (_own(machine) / "dotsmith").exists() and (_own(machine) / "modules").is_dir()
    engine = _engine(machine)
    assert layout.user_dir(engine) == _own(machine).resolve() and layout.is_split(engine)
    assert not (engine / "web").exists() and _git(engine, "status", "--porcelain") == ""
    argv, env = machine.calls[-1]
    assert env["PYTHONPATH"].startswith(str(engine)) and argv[-1] == "plan"
    assert paths.read_source() == {"url": f"file://{fake_gh}"}


def test_yes_without_a_repo_starts_one_on_this_machine(machine, upstream):
    assert launcher.main(["plan", "--yes"]) == 0
    assert _tracked(_own(machine)) == FILES and _git(_own(machine), "remote") == ""
    assert launcher.main(["status"]) == 0 and len(machine.calls) == 2  # found again, nothing asked


def test_a_first_commit_needs_no_git_identity(machine, upstream, monkeypatch):
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    assert launcher.main(["plan", "--yes"]) == 0 and _tracked(_own(machine)) == FILES


def test_nobody_to_ask_changes_nothing(machine, upstream, capsys):
    assert launcher.main(["plan"]) == 2
    assert "--repo" in capsys.readouterr().err and list(machine.home.iterdir()) == []


def test_the_next_machine_gets_every_file_of_the_repo(machine, upstream, tmp_path):
    mine = tmp_path / "mine"
    _write(mine / "config.yaml", "aliases: {gs: git status}\n")
    _write(mine / "modules/vim/.vimrc", "set nu\n")
    _git(tmp_path, "init", "-q", "-b", "main", str(mine))
    _git(mine, "add", "-A")
    _git(mine, "commit", "-q", "-m", "mine")
    assert launcher.main(["plan", "--yes", "--repo", f"file://{mine}"]) == 0
    assert (layout.user_modules(_engine(machine)) / "vim/.vimrc").read_text() == "set nu\n"
    assert layout.user_config(_engine(machine)).read_text() == "aliases: {gs: git status}\n"


def test_an_empty_repo_is_fine_and_a_strangers_is_refused(machine, upstream, tmp_path, capsys):
    other = tmp_path / "other"
    _write(other / "main.c", "x\n")
    _git(tmp_path, "init", "-q", "-b", "main", str(other))
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "x")
    assert launcher.main(["plan", "--yes", "--repo", f"file://{other}"]) == 2
    assert "does not look like" in capsys.readouterr().err and not _own(machine).exists()
    _git(tmp_path, "init", "-q", "--bare", str(tmp_path / "empty.git"))
    assert launcher.main(["plan", "--yes", "--repo", f"file://{tmp_path / 'empty.git'}"]) == 0
    assert _tracked(_own(machine)) == FILES


def test_the_project_named_as_your_repo_is_not_copied(machine, upstream):
    assert launcher.main(["plan", "--yes", "--repo", os.environ["DOTSMITH_SOURCE"]]) == 0
    assert _tracked(_own(machine)) == FILES


def test_ref_pins_dotsmith_itself(machine, upstream):
    assert launcher.main(["plan", "--yes", "--ref", "v3"]) == 0
    assert _git(_engine(machine), "log", "-1", "--format=%s").strip() == "three"
    assert "--ref" not in machine.calls[-1][0]


def test_a_first_run_that_was_cut_short_goes_on(machine, upstream):
    engine = _engine(machine)
    engine.parent.mkdir(parents=True)
    _git(machine.home, "clone", "-q", "--sparse", os.environ["DOTSMITH_SOURCE"], str(engine))
    assert launcher.main(["plan", "--yes"]) == 0
    assert layout.config_file(engine).is_file() and _tracked(_own(machine)) == FILES


def test_the_config_loads_with_your_own_on_top(ready):
    engine, own, _ = ready
    (own / "config.yaml").write_text("aliases: {hi: echo hi}\n")
    config = load(layout.config_file(engine), repo=engine)
    assert config.aliases["hi"] == "echo hi"


# --- every day ----------------------------------------------------------------------------------------


@pytest.fixture
def ready(machine, upstream, fake_gh, monkeypatch):
    _terminal_says(monkeypatch, "2", "")
    assert launcher.main(["plan"]) == 0
    return _engine(machine), _own(machine), fake_gh


def test_update_moves_dotsmith_and_leaves_your_repo(ready, tmp_path):
    engine, own, _ = ready
    before = _git(own, "rev-parse", "HEAD")
    project = tmp_path / "project"
    _write(project / "config/new.txt", "x\n")
    _write(project / "web/new.html", "x\n")
    _git(project, "add", "-A")
    _git(project, "commit", "-q", "-m", "more")
    assert repo.update(engine)["merged"] == 1 and (engine / "config/new.txt").exists()
    assert not (engine / "web").exists() and _git(own, "rev-parse", "HEAD") == before
    assert layout.user_dir(engine) == own.resolve()


def test_update_stops_when_dotsmiths_folder_was_edited(ready):
    engine, _, _ = ready
    layout.config_file(engine).write_text("packages: [x]\n")
    with pytest.raises(repo.RepoError, match="dots edit"):
        repo.update(engine)
    assert layout.config_file(engine).read_text() == "packages: [x]\n"


def test_save_commits_and_pushes_your_repo_even_with_nothing_new(ready, monkeypatch):
    engine, own, bare = ready
    monkeypatch.setattr(repo, "check", lambda *_: {"ok": True, "findings": ""})
    _write(own / "modules/vim/.vimrc", "set nu\n")
    assert repo.save(engine, message="Update my dotfiles")["committed"] == ["modules/vim/.vimrc"]
    assert "modules/vim/.vimrc" not in _tracked(bare, "main")
    assert repo.save(engine, message="x", push=True) == {
        "committed": [],
        "outside_user": [],
        "pushed": True,
        "login": "git's own login",
    }
    assert "modules/vim/.vimrc" in _tracked(bare, "main")


def test_a_repo_only_on_this_machine_can_go_to_github_later(machine, upstream, fake_gh):
    launcher.main(["plan", "--yes"])
    engine = _engine(machine)
    with pytest.raises(repo.RepoError, match="init --private"):
        repo.save(engine, message="x", push=True)
    done = repo.init(engine, upstream=PROJECT, private=True, name="dotfiles")
    assert done["private_copy"] and _tracked(fake_gh, "main") == FILES
    assert all(c["ok"] for c in repo.doctor(engine)["checks"])


def test_the_checks_are_the_projects_own_without_the_ones_for_working_on_it(tmp_path):
    real = Path(__file__).resolve().parents[3]
    data = yaml.safe_load(checks.text(real))
    hooks = [h for r in data["repos"] for h in r["hooks"]]
    assert {h["id"] for h in hooks} == {"gitleaks", "forbidden-files", "blocked-words"}
    assert {h.get("alias") for h in hooks} >= {"gitleaks-user", "gitleaks-message", "gitleaks-push"}
    for hook in hooks:
        if hook["id"] == "gitleaks":
            assert str(real / ".gitleaks.toml") in f"{hook.get('entry', '')} {hook.get('args', '')}"
        assert "tools." not in hook.get("entry", "")
    by = {h.get("alias"): h for h in hooks}
    assert by["gitleaks-user"]["entry"].endswith(" .") and by["gitleaks-user"]["always_run"]  # staged or not


def test_the_checks_file_is_kept_inside_git(ready):
    engine, own, _ = ready
    for name in (".pre-commit-config.yaml", ".gitleaks.toml"):
        (engine / name).write_text((Path(__file__).resolve().parents[3] / name).read_text())
    assert not checks.current(engine)
    assert checks.write(engine) == ["--config", ".git/dotsmith-checks.yaml"] and checks.current(engine)
    assert _git(own, "status", "--porcelain") == ""


# --- from an older copy ---------------------------------------------------------------------------------


@pytest.fixture
def older(machine, upstream, tmp_path):
    """A machine set up by 0.3.1: one private repo with the whole project, and the user's files in user/."""
    bare = tmp_path / "copy.git"
    _git(tmp_path, "clone", "-q", "--bare", str(tmp_path / "project"), str(bare))
    own = _own(machine)
    _git(tmp_path, "clone", "-q", "--sparse", f"file://{bare}", str(own))
    sparse.apply(own)
    _git(own, "remote", "add", "upstream", os.environ["DOTSMITH_SOURCE"])
    _write(own / "user/config.yaml", "aliases: {a: b}\n")
    _write(own / "user/modules/vim/.vimrc", "set nu\n")
    _git(own, "add", "user")
    _git(own, "commit", "-q", "-m", "mine: vim")
    _git(own, "push", "-q", "origin", "HEAD")
    return own, bare


def test_an_older_copy_still_runs_its_own_code(older, machine):
    assert launcher.main(["plan"]) == 0
    assert machine.calls[-1][1]["PYTHONPATH"].startswith(str(older[0])) and not _engine(machine).exists()


def test_split_keeps_files_history_and_unsaved_work(older, machine):
    own, bare = older
    _write(own / "user/config.yaml", "aliases: {a: changed}\n")  # edited, not saved
    preset = Path("presets") / "laptop.yaml"
    _write(own / "user" / preset, "about: x\n")  # new, not saved
    _write(own / "user/secret.pem", "ignored but mine\n")
    (own / "user/modules/vim/link").symlink_to("/nowhere")
    done = split.split(own, PROJECT, _engine(machine))
    assert done["push_failed"] == "" and _tracked(bare, "main") == FILES | {"modules/vim/.vimrc"}
    assert (own / "config.yaml").read_text() == "aliases: {a: changed}\n"
    assert (own / preset).exists() and (own / "secret.pem").exists()
    assert (own / "modules/vim/link").is_symlink()
    left = _git(own, "status", "--porcelain", "-uall").split()  # as it was: nothing of it was committed
    assert left == ["M", "config.yaml", "??", "modules/vim/link", "??", str(preset)]
    assert "mine: vim" in _git(own, "log", "--format=%s") and _git(own, "remote").split() == ["origin"]
    backup = Path(done["backup"])
    assert (backup / "user/config.yaml").read_text() == "aliases: {a: changed}\n" and (
        backup / "dotsmith"
    ).exists()
    assert layout.user_dir(_engine(machine)) == own.resolve()
    assert launcher.main(["plan"]) == 0
    assert machine.calls[-1][1]["PYTHONPATH"].startswith(str(_engine(machine)))


def test_links_are_renewed_before_the_push_which_needs_gits_own_settings(older, machine):
    own, bare = older
    before = _git(bare, "rev-parse", "main")
    seen = []

    def relink():
        seen.append(_git(bare, "rev-parse", "main") == before and layout.is_split(_engine(machine)))

    assert split.split(own, PROJECT, _engine(machine), relink)["push_failed"] == ""
    assert seen == [True] and _git(bare, "rev-parse", "main") != before


def test_git_never_asks_behind_captured_output_and_knows_ghs_login(monkeypatch):
    monkeypatch.setattr(repo.shutil, "which", lambda name: "/usr/bin/gh")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "2")
    env = repo._login(ask=False)
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_CONFIG_COUNT"] == "3"
    assert env["GIT_CONFIG_VALUE_2"] == "!gh auth git-credential"
    assert "GIT_TERMINAL_PROMPT" not in repo._login(ask=True)


def test_a_second_machine_ends_at_the_same_commit(older, machine, tmp_path):
    own, bare = older
    second = tmp_path / "second"
    subprocess.run(["cp", "-a", str(own), str(second)], check=True)
    split.split(own, PROJECT, _engine(machine))
    assert split.split(second, PROJECT, tmp_path / "engine2")["push_failed"] == ""
    assert (
        _git(second, "rev-parse", "HEAD") == _git(own, "rev-parse", "HEAD") == _git(bare, "rev-parse", "HEAD")
    )


def test_split_stops_on_files_changed_outside_user(older, machine):
    own, _ = older
    layout.config_file(own).write_text("packages: [mine]\n")
    with pytest.raises(repo.RepoError, match=r"config/config\.yaml"):
        split.split(own, PROJECT, _engine(machine))
    _git(own, "commit", "-qam", "edited in place")
    with pytest.raises(repo.RepoError, match=r"config/config\.yaml"):
        split.split(own, PROJECT, _engine(machine))
    assert layout.config_file(own).read_text() == "packages: [mine]\n" and not _engine(machine).exists()


def test_split_waits_for_newer_commits_on_github(older, machine, tmp_path):
    own, bare = older
    _git(tmp_path, "clone", "-q", str(bare), str(tmp_path / "third"))
    _write(tmp_path / "third/user/x", "x\n")
    _git(tmp_path / "third", "add", "-A")
    _git(tmp_path / "third", "commit", "-q", "-m", "newer")
    _git(tmp_path / "third", "push", "-q")
    with pytest.raises(repo.RepoError, match="newer commits"):
        split.split(own, PROJECT, _engine(machine))


def test_a_failed_push_is_said_and_nothing_is_lost(older, machine):
    own, bare = older
    hook = bare / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\necho 'without `workflow` scope' >&2\nexit 1\n")
    hook.chmod(0o755)
    done = split.split(own, PROJECT, _engine(machine))
    assert "gh auth refresh" in done["push_failed"] and (own / "modules/vim/.vimrc").exists()


def test_split_of_a_plain_clone_of_the_project_starts_a_repo_with_your_files(machine, upstream, tmp_path):
    own = _own(machine)
    _git(tmp_path, "clone", "-q", "--sparse", os.environ["DOTSMITH_SOURCE"], str(own))
    sparse.apply(own)
    _write(own / "user/config.yaml", "aliases: {a: b}\n")
    done = split.split(own, os.environ["DOTSMITH_SOURCE"], _engine(machine))
    assert done["origin"] == "" and _git(own, "remote") == ""
    assert (own / "config.yaml").read_text() == "aliases: {a: b}\n"


def test_a_contributors_full_clone_is_left_alone(upstream, tmp_path):
    with pytest.raises(repo.RepoError, match="full clone"):
        split.split(tmp_path / "project", PROJECT, tmp_path / "engine")


def test_the_whole_project_is_never_published_as_yours(tmp_path, upstream):
    source = os.environ.get("DOTSMITH_SOURCE", f"file://{tmp_path / 'project'}")
    _git(tmp_path, "clone", "-q", source, str(tmp_path / "c"))
    with pytest.raises(repo.RepoError, match="dotsmith split"):
        repo.init(tmp_path / "c", upstream=source, private=True)
