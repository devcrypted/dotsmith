"""Spec 0027: which version runs, and what happens when a newer one is out."""

from __future__ import annotations

import io
import json
import subprocess

import pytest

from dotsmith.cli import launcher
from dotsmith.cli import main as cli
from dotsmith.core import release
from dotsmith.host import layout, sparse, system


def _version(folder, version):
    (folder / "pyproject.toml").write_text(f'[project]\nname = "dotsmith"\nversion = "{version}"\n')


class Site:
    """The website: what it answers, and what it was asked."""

    def __init__(self) -> None:
        self.answer: bytes | Exception = b"0.4.0\n"
        self.asked: list[str] = []

    def fetch(self, url, timeout):
        self.asked.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def site(monkeypatch):
    fake = Site()
    monkeypatch.setattr(system, "fetch", fake.fetch)
    return fake


def test_it_asks_once_a_day_and_remembers(tmp_path, site, monkeypatch):
    _version(tmp_path, "0.3.9")
    cache = tmp_path / "state" / "release.json"
    for _ in range(3):
        assert release.newer(tmp_path, "https://x.test/", cache) == "0.4.0"
    assert site.asked == ["https://x.test/version"]
    later = release.time.time() + release.DAY + 1
    monkeypatch.setattr(release.time, "time", lambda: later)
    site.answer = OSError("offline")
    assert release.newer(tmp_path, "https://x.test", cache) == "0.4.0"  # still true without a network
    assert len(site.asked) == 2


@pytest.mark.parametrize("mine", ["0.4.0", "0.10.0", "1.0.0"])
def test_the_same_or_an_older_release_is_no_news(tmp_path, site, mine):
    _version(tmp_path, mine)
    assert release.newer(tmp_path, "https://x.test", tmp_path / "c") == ""


@pytest.mark.parametrize(
    "answer", [OSError("offline"), LookupError("odd"), b"preview", b"<html>", b"\xff\xfe", b""]
)
def test_no_or_a_strange_answer_is_silence_for_a_day(tmp_path, site, answer):
    _version(tmp_path, "0.3.9")
    site.answer = answer
    for _ in range(2):
        assert release.newer(tmp_path, "https://x.test", tmp_path / "c") == ""
    assert len(site.asked) == 1


@pytest.mark.parametrize("text", ["[1", "[]", '{"version": 1}', '{"version": "9.9.9", "checked": "x"}'])
def test_a_damaged_cache_is_asked_again(tmp_path, site, text):
    _version(tmp_path, "0.3.9")
    (tmp_path / "c").write_text(text)
    assert release.newer(tmp_path, "https://x.test", tmp_path / "c") == "0.4.0"
    assert json.loads((tmp_path / "c").read_text())["version"] == "0.4.0"


def test_a_pinned_version_is_seen(tmp_path):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "one"], check=True)
    assert not sparse.is_pinned(tmp_path)
    subprocess.run([*git, "checkout", "-q", "--detach"], check=True)
    assert sparse.is_pinned(tmp_path)


# --- the command line ------------------------------------------------------------------------


@pytest.fixture
def old(repo, site, monkeypatch):
    """An installed dotsmith 0.3.9, applied before, while 0.4.0 is out. Collects what it does."""
    _version(repo, "0.3.9")
    _config(repo, "site: https://x.test")
    cli.State(cli.paths.state_file()).save()
    (repo / "profile.yaml").write_text("profile: {role: server}\n")
    did = []

    def again(args, env):
        did.append((args, env))
        raise SystemExit(0)  # as exec: nothing after it runs

    monkeypatch.setattr(cli.sparse, "is_sparse", lambda r: True)
    monkeypatch.setattr(cli.sparse, "is_pinned", lambda r: False)
    monkeypatch.setattr(cli, "run", lambda ctx, args, tasks: did.append("run") or 0)
    monkeypatch.setattr(cli.repo, "update", lambda r: did.append("update") or _version(r, "0.4.0"))
    monkeypatch.setattr(cli.python, "usable", lambda: True)
    monkeypatch.setattr(cli.python, "start_again", again)
    return did


def _config(repo, line):
    with layout.config_file(repo).open("a") as config:
        config.write(line + "\n")


def _main(repo, *argv):
    return cli.main([*argv, "--config", str(layout.config_file(repo))])


def _answer(monkeypatch, text):
    monkeypatch.setattr(cli.onboard, "terminal", lambda: io.StringIO(text))


@pytest.mark.parametrize("command", [["plan"], ["status"], ["apply", "--yes"]])
def test_one_line_at_the_end_and_nothing_updated(repo, old, capsys, command):
    assert _main(repo, *command) == 0
    out = capsys.readouterr().out
    assert old == ["run"] and out.count("0.4.0 is out, you have 0.3.9: run `dotsmith update`") == 1


@pytest.mark.parametrize("answer", ["\n", "y\n"])
def test_enter_updates_and_starts_again_on_the_new_version(repo, old, monkeypatch, capsys, answer):
    _answer(monkeypatch, answer)
    with pytest.raises(SystemExit):
        _main(repo, "apply")
    args = ["apply", "--config", str(layout.config_file(repo))]
    assert old == ["update", (args, {cli.UPDATED: "1"})]
    assert "Updated dotsmith from 0.3.9 to 0.4.0" in capsys.readouterr().out


def test_no_goes_on_with_the_old_version(repo, old, monkeypatch):
    _answer(monkeypatch, "n\n")
    assert _main(repo, "apply") == 0 and old == ["run"]


def test_auto_updates_without_asking_but_never_for_a_plan(repo, old):
    _config(repo, "updates: auto")
    assert _main(repo, "plan") == 0 and old == ["run"]
    with pytest.raises(SystemExit):
        _main(repo, "apply", "--yes")
    assert old[1] == "update"


def test_a_failed_update_is_told_and_the_command_goes_on(repo, old, monkeypatch, capsys):
    def fail(_):
        raise cli.repo.RepoError("no network")

    _config(repo, "updates: auto")
    monkeypatch.setattr(cli.repo, "update", fail)
    assert _main(repo, "apply", "--yes") == 0 and old == ["run"]
    assert "not updated: no network" in capsys.readouterr().err


@pytest.mark.parametrize("why", ["never", "json", "first", "full clone", "pinned", "updated", "resumed"])
def test_when_nothing_is_asked(repo, old, site, monkeypatch, why):
    argv = ["apply", "--yes"]
    if why == "never":
        _config(repo, "updates: never")
    elif why == "json":
        argv.append("--json")
    elif why == "first":
        cli.paths.state_file().unlink()
    elif why == "full clone":
        monkeypatch.setattr(cli.sparse, "is_sparse", lambda r: False)
    elif why == "pinned":
        monkeypatch.setattr(cli.sparse, "is_pinned", lambda r: True)
    else:
        monkeypatch.setenv(cli.UPDATED if why == "updated" else cli.RESUMED, "1")
    assert _main(repo, *argv) == 0
    assert old == ["run"] and site.asked == []


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_prints_the_version_that_runs(repo, monkeypatch, capsys, flag):
    _version(repo, "1.2.3")
    with pytest.raises(SystemExit) as stop:
        cli.main([flag])
    assert stop.value.code == 0 and capsys.readouterr().out == "dotsmith 1.2.3\n"


def test_version_before_anything_is_set_up(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DOTFILES_DIR", str(tmp_path / "own"))
    monkeypatch.setenv("DOTSMITH_ENGINE", str(tmp_path / "engine"))
    assert launcher._from_wheel(["--version"]) == 0
    assert capsys.readouterr().out.startswith("dotsmith ") and not (tmp_path / "engine").exists()


def test_update_shows_the_plan_with_the_new_code(repo, old, monkeypatch):
    """The process that updated is still the old code, which may refuse a key in the new config."""
    monkeypatch.setattr(
        cli.repo, "update", lambda r: {"merged": 1, "from": "origin/main", "older_copy": False}
    )
    with pytest.raises(SystemExit):
        _main(repo, "update")
    assert old == [(["plan", "--config", str(layout.config_file(repo))], {cli.UPDATED: "1"})]


def test_the_shipped_config_has_no_key_that_0_3_3_refuses():
    """0.3.3 and older read the new config with their old code right after `dotsmith update`."""
    import yaml

    assert "updates" not in yaml.safe_load(layout.config_file(layout.REPO).read_text())
