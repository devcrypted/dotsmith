"""`dots init`, `update`, `check`, `save`, `doctor` (spec 0011), on real git repos."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dotsmith.commands import repo as dotrepo
from dotsmith.host import layout


def git(cwd: Path, *argv: str) -> str:
    return subprocess.run(["git", *argv], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repos(tmp_path, monkeypatch):
    """`upstream` (our repo) and `mine` (the user's copy, cloned from it)."""
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Ada Lovelace")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "ada@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Ada Lovelace")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "ada@example.com")
    up = tmp_path / "upstream"
    up.mkdir()
    git(up, "init", "-q", "-b", "main")
    layout.modules_dir(up).mkdir(parents=True)
    layout.config_file(up).write_text("upgrade: true\n")
    (layout.modules_dir(up) / "README").write_text("generic\n")
    git(up, "add", ".")
    git(up, "commit", "-qm", "upstream: first")
    mine = tmp_path / "mine"
    git(tmp_path, "clone", "-q", str(up), str(mine))
    return up, mine


def test_init_creates_the_user_layer_and_names_the_upstream(repos):
    up, mine = repos
    result = dotrepo.init(mine, upstream=str(up))
    assert (layout.user_config(mine)).exists() and (layout.user_modules(mine)).is_dir()
    assert git(mine, "remote", "get-url", "upstream").strip() == str(up)
    assert result["private_copy"] is False  # origin is still the shared repo


def test_update_merges_upstream_into_a_copy_with_user_changes(repos):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    (layout.user_config(mine)).write_text("aliases: {hi: echo hi}\n")
    git(mine, "add", "user")
    git(mine, "commit", "-qm", "mine: my alias")
    (layout.config_file(up)).write_text("upgrade: false\n")
    git(up, "commit", "-qam", "upstream: a fix")
    result = dotrepo.update(mine)
    assert result["merged"] == 1
    assert (layout.config_file(mine)).read_text() == "upgrade: false\n"
    assert (layout.user_config(mine)).read_text() == "aliases: {hi: echo hi}\n"


def test_update_stops_on_local_edits_outside_user_and_loses_nothing(repos):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    (layout.modules_dir(mine) / "README").write_text("edited in place\n")
    with pytest.raises(dotrepo.RepoError, match=r"config/modules/README.*dots edit"):
        dotrepo.update(mine)
    assert (layout.modules_dir(mine) / "README").read_text() == "edited in place\n"


def test_update_backs_out_of_a_conflict(repos):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    (layout.config_file(mine)).write_text("upgrade: mine\n")
    git(mine, "commit", "-qam", "mine: edited upstream's file")
    (layout.config_file(up)).write_text("upgrade: theirs\n")
    git(up, "commit", "-qam", "upstream: same line")
    with pytest.raises(dotrepo.RepoError, match=r"conflict.*config\.yaml"):
        dotrepo.update(mine)
    assert git(mine, "status", "--porcelain", "--untracked-files=no").strip() == ""  # merge fully backed out


def test_save_commits_only_the_user_layer_after_the_check(repos, monkeypatch):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    monkeypatch.setattr(dotrepo, "check", lambda repo, paths=None: {"ok": True, "findings": ""})
    (layout.user_config(mine)).write_text("aliases: {hi: echo hi}\n")
    (layout.modules_dir(mine) / "README").write_text("edited in place\n")
    result = dotrepo.save(mine, message="My alias")
    assert result["committed"] == ["user/config.yaml"]
    assert result["outside_user"] == ["config/modules/README"]
    assert git(mine, "log", "-1", "--format=%s").strip() == "My alias"
    assert "config/modules/README" in git(mine, "status", "--porcelain")  # left for the user to decide


def test_save_refuses_when_the_check_finds_secrets(repos, monkeypatch):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    monkeypatch.setattr(
        dotrepo, "check", lambda repo, paths=None: {"ok": False, "findings": "token in user/x"}
    )
    (layout.user_dir(mine) / "x").write_text("x\n")
    with pytest.raises(dotrepo.RepoError, match="token in user/x"):
        dotrepo.save(mine, message="x")
    assert "x" not in git(mine, "log", "--format=%s")


def test_save_never_pushes_to_the_shared_upstream(repos, monkeypatch):
    _up, mine = repos
    monkeypatch.setattr(dotrepo, "check", lambda repo, paths=None: {"ok": True, "findings": ""})
    (layout.user_dir(mine)).mkdir()
    (layout.user_dir(mine) / "x").write_text("x\n")
    with pytest.raises(dotrepo.RepoError, match="dots init --private"):
        dotrepo.save(mine, message="x", push=True)


def test_check_runs_the_secret_and_pii_hooks_on_the_user_files(repos, monkeypatch):
    _up, mine = repos
    (layout.user_dir(mine)).mkdir()
    (layout.user_config(mine)).write_text("x: 1\n")
    seen = []

    def fake(argv, cwd):
        seen.append(argv)
        return (1, "gitleaks: token found") if "gitleaks-user" in argv else (0, "")

    monkeypatch.setattr(dotrepo, "_run_hooks", fake)
    result = dotrepo.check(mine)
    assert result == {"ok": False, "findings": "gitleaks: token found"}
    assert seen[0] == ["pre-commit", "run", "--hook-stage", "manual", "gitleaks-user"]  # scans user/
    assert any("user/config.yaml" in argv and "blocked-words" in argv for argv in seen)


def test_the_gitleaks_user_hook_scans_the_user_folder():
    import yaml

    hooks = [
        h
        for r in yaml.safe_load((layout.REPO / ".pre-commit-config.yaml").read_text())["repos"]
        for h in r["hooks"]
    ]
    [user] = [h for h in hooks if h.get("alias") == "gitleaks-user"]
    assert (
        user["stages"] == ["manual"] and "gitleaks dir" in user["entry"] and user["entry"].endswith(" user")
    )


def test_doctor_reports_each_check(repos):
    up, mine = repos
    dotrepo.init(mine, upstream=str(up))
    report = dotrepo.doctor(mine)
    names = {c["name"]: c["ok"] for c in report["checks"]}
    assert names["user layer"] is True
    assert names["private copy"] is False  # origin is still the shared repo


def test_doctor_says_how_to_move_a_repo_outside_dot_dotfiles(repos, monkeypatch, tmp_path):
    _up, mine = repos
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    report = {c["name"]: c for c in dotrepo.doctor(mine)["checks"]}
    assert report["location"]["ok"] is False
    assert f"mv {mine} ~/.dotfiles" in report["location"]["fix"]


def test_the_checks_find_pre_commit_in_local_bin_without_it_on_path(tmp_path, monkeypatch):
    # uv puts tools in ~/.local/bin, which a plain script's PATH may lack.
    home = tmp_path / "home"
    tool = home / ".local" / "bin" / "pre-commit"
    tool.parent.mkdir(parents=True)
    tool.write_text("#!/bin/sh\necho found-it\n")
    tool.chmod(0o755)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert dotrepo._run_hooks(["pre-commit", "run"], tmp_path) == (0, "found-it")


# --- pushing with whichever login works (spec 0033) -------------------------------------

NO_LOGIN = "fatal: could not read Username for 'https://github.com': terminal prompts disabled"
NO_KEY = "git@github.com: Permission denied (publickey)."


@pytest.fixture
def remote(monkeypatch, tmp_path):
    """A pretend GitHub: ``answers`` holds what each way says, "" for success."""

    class Remote:
        url, answers, tried = "https://github.com/ada/dots.git", {}, []

    def fake(repo, *argv, env=None, **_):
        text = " ".join(argv)
        way = "ssh" if "git@github.com:ada/dots.git" in text else "https" if env else "gh"
        Remote.tried.append(way)
        if message := Remote.answers.get(way, ""):
            raise dotrepo.RepoError(message)
        return ""

    Remote.tried = []
    monkeypatch.setattr(dotrepo, "_git", fake)
    monkeypatch.setattr(dotrepo, "_remote", lambda repo, name: Remote.url)
    monkeypatch.setattr(dotrepo.shutil, "which", lambda name: name)
    return Remote


@pytest.mark.parametrize(
    ("answers", "tried", "used"),
    [
        ({}, ["gh"], "the GitHub CLI"),
        ({"gh": NO_LOGIN}, ["gh", "ssh"], "your SSH key"),
        ({"gh": NO_LOGIN, "ssh": NO_KEY}, ["gh", "ssh", "https"], "git's own login"),
    ],
)
def test_push_uses_the_first_login_that_works(remote, tmp_path, answers, tried, used):
    remote.answers = answers
    assert dotrepo.push_out(tmp_path, "HEAD") == used
    assert remote.tried == tried


def test_push_without_the_github_cli_starts_with_the_key(remote, tmp_path, monkeypatch):
    monkeypatch.setattr(dotrepo.shutil, "which", lambda name: None)
    dotrepo.push_out(tmp_path, "HEAD")
    assert remote.tried == ["ssh"]


def test_an_origin_with_an_ssh_address_starts_with_the_key(remote, tmp_path):
    remote.url, remote.answers = "git@github.com:ada/dots.git", {"ssh": NO_KEY}
    assert dotrepo.push_out(tmp_path, "HEAD") == "the GitHub CLI"
    assert remote.tried == ["ssh", "gh"]


def test_another_host_is_used_as_it_is(remote, tmp_path):
    remote.url, remote.answers = "https://git.example.com/ada/dots.git", {"gh": NO_LOGIN}
    with pytest.raises(dotrepo.RepoError):
        dotrepo.push_out(tmp_path, "HEAD")
    assert remote.tried == ["gh"]


def test_a_rejected_push_is_not_tried_another_way(remote, tmp_path):
    remote.answers = {"gh": "! [rejected] HEAD -> main (non-fast-forward)"}
    with pytest.raises(dotrepo.RepoError, match="rejected"):
        dotrepo.push_out(tmp_path, "HEAD")
    assert remote.tried == ["gh"]


def test_when_no_login_works_every_reason_and_the_fix_are_shown(remote, tmp_path):
    remote.answers = {"gh": NO_LOGIN, "ssh": NO_KEY, "https": NO_LOGIN}
    with pytest.raises(dotrepo.RepoError) as failed:
        dotrepo.push_out(tmp_path, "HEAD")
    for part in (
        "no login for GitHub works",
        "could not read Username",
        "publickey",
        "gh auth login",
        "dotsmith ssh",
    ):
        assert part in str(failed.value)


def test_a_real_push_through_another_address_leaves_origin_alone(tmp_path, monkeypatch):
    bare, mine = tmp_path / "bare.git", tmp_path / "mine"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(mine)], check=True)
    git(mine, "remote", "add", "origin", "https://github.com/ada/dots.git")
    git(
        mine,
        "-c",
        "user.name=Ada",
        "-c",
        "user.email=ada@example.com",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "x",
    )
    monkeypatch.setattr(dotrepo.shutil, "which", lambda name: None)
    monkeypatch.setattr(dotrepo, "GITHUB_SSH", str(bare))
    dotrepo.push_out(mine, "HEAD")
    assert git(bare, "log", "--format=%s", "main").strip() == "x"
    assert git(mine, "remote", "get-url", "origin").strip() == "https://github.com/ada/dots.git"
    assert git(mine, "rev-parse", "origin/main") == git(mine, "rev-parse", "HEAD")
