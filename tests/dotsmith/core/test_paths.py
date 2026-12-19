"""Spec 0019: one small local folder (~/.config/dotsmith), never mixed with the fork."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotsmith.core import paths
from dotsmith.host import layout


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("XDG_CONFIG_HOME", "DOTSMITH_HOME", "DOTFILES_MACHINE_DIR", "DOTFILES_DIR"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_the_local_folder_is_config_dotsmith_and_can_be_moved(home, monkeypatch):
    assert paths.machine_dir() == home / ".config/dotsmith"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    assert paths.machine_dir() == home / "xdg/dotsmith"
    monkeypatch.setenv("DOTSMITH_HOME", str(home / "elsewhere"))
    assert paths.machine_dir() == home / "elsewhere"


def test_state_and_generated_shell_files_live_inside_it(home):
    assert paths.state_file() == home / ".config/dotsmith/state/state.json"
    assert paths.shell_dir() == home / ".config/dotsmith/shell"


def test_only_known_things_may_be_written_there_and_never_the_clone():
    assert {
        "profile.yaml",
        "config.local.yaml",
        "source.yaml",
        "presets",
        "state",
        "backups",
        "shell",
    } == set(paths.ALLOWED)
    assert "repo" not in paths.ALLOWED and ".git" not in paths.ALLOWED


def _old(home: Path) -> Path:
    old = home / ".config/dotfiles"
    old.mkdir(parents=True)
    (old / "profile.yaml").write_text("profile: {}\n")
    (old / "config.local.yaml").write_text("x: 1\n")
    (old / "presets").mkdir()
    (old / "presets" / "mine.yaml").write_text("about: x\n")
    (old / "aliases.sh").write_text("# generated\n")
    (old / "completion.bash").write_text("# generated\n")
    state = home / ".local/state/dotfiles"
    state.mkdir(parents=True)
    (state / "state.json").write_text("{}")
    return old


def test_migration_moves_the_known_files_and_drops_the_generated_ones(home):
    old = _old(home)
    moved = paths.migrate()
    new = home / ".config/dotsmith"
    assert (new / "profile.yaml").read_text() == "profile: {}\n"
    assert (new / "config.local.yaml").read_text() == "x: 1\n"
    assert (new / "presets" / "mine.yaml").exists()
    assert (new / "state/state.json").read_text() == "{}"
    assert not old.exists() and not (home / ".local/state/dotfiles").exists()
    assert not (new / "aliases.sh").exists()  # regenerated into shell/ by the next apply
    assert moved and all(isinstance(line, str) for line in moved)


def test_migration_is_idempotent_and_never_overwrites(home):
    _old(home)
    paths.migrate()
    assert paths.migrate() == []
    new = home / ".config/dotsmith"
    (new / "profile.yaml").write_text("mine: new\n")
    _old(home)  # an old folder shows up again (e.g. restored from a backup)
    moved = paths.migrate()
    assert (new / "profile.yaml").read_text() == "mine: new\n"  # untouched
    assert any("profile.yaml" in line and "left" in line for line in moved)
    assert (home / ".config/dotfiles/profile.yaml").exists()  # the conflict stays where it was


def test_a_fresh_machine_migrates_nothing(home):
    assert paths.migrate() == []
    assert not (home / ".config/dotsmith").exists()


def test_source_file_round_trip_and_validation(home):
    assert paths.read_source() == {}
    paths.write_source("https://github.com/ada/dotfiles.git")
    assert paths.read_source() == {"url": "https://github.com/ada/dotfiles.git"}
    assert (home / ".config/dotsmith/source.yaml").read_text().startswith("# ")
    paths.write_source("git@github.com:ada/dotfiles.git", path="/srv/dots")
    assert paths.read_source() == {"url": "git@github.com:ada/dotfiles.git", "path": "/srv/dots"}


def test_two_machines_two_sources(tmp_path):
    for name, url in (("a", "https://example.com/a.git"), ("b", "https://example.com/b.git")):
        import os

        os.environ["DOTSMITH_HOME"] = str(tmp_path / name)
        paths.write_source(url)
    assert paths.read_source() == {"url": "https://example.com/b.git"}
    os.environ["DOTSMITH_HOME"] = str(tmp_path / "a")
    assert paths.read_source() == {"url": "https://example.com/a.git"}
    del os.environ["DOTSMITH_HOME"]


@pytest.mark.parametrize("url", ["http://x/y", "ext::sh -c id", "--upload-pack=x", "/tmp/x", "", "ssh://h/x"])
def test_a_bad_url_is_never_saved(home, url):
    with pytest.raises(ValueError):
        paths.write_source(url)
    assert not (home / ".config/dotsmith/source.yaml").exists()


def test_the_repo_is_found_in_the_documented_order(home, monkeypatch, tmp_path):
    fork = home / ".dotfiles"
    assert paths.repo_dir() == fork  # default, even before it exists
    elsewhere = tmp_path / "x"
    paths.write_source("https://example.com/a.git", path=str(elsewhere))
    assert paths.repo_dir() == elsewhere
    monkeypatch.setenv("DOTFILES_DIR", str(tmp_path / "env"))
    assert paths.repo_dir() == tmp_path / "env"


def test_nothing_in_the_code_or_docs_names_the_old_folder_except_the_migration():
    import re

    repo = layout.REPO
    allowed = {str(layout.code_dir(repo).relative_to(repo) / "core/paths.py")}
    bad = []
    for path in [
        *layout.code_dir(repo).glob("**/*.py"),
        *layout.modules_dir(repo).glob("**/*"),
        *repo.glob("*.md"),
        *(repo / "docs").glob("*.md"),
        layout.installer(repo),
    ]:
        rel = str(path.relative_to(repo))
        if not path.is_file() or rel in allowed:
            continue
        if re.search(
            r"\.config/dotfiles|ProgramData[\\\\/]+dotfiles|local/state/dotfiles",
            path.read_text(errors="ignore"),
        ):
            bad.append(rel)
    assert not bad, bad
