"""Spec 0035: dotsmith's settings beside Omarchy's files, whatever an update does to them."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import replace

import pytest

from dotsmith.core.config import Config, Omarchy, Overlay, Shells
from dotsmith.core.render import generated_files
from dotsmith.host import layout
from dotsmith.host.fsops import remove_block, upsert_block
from dotsmith.pkg.pacman import Pacman
from dotsmith.tasks.links import Links, desired_links
from dotsmith.tasks.overlays import Overlays
from tests.conftest import FACTS, apply, write

OMARCHY = replace(FACTS, distro="omarchy", distro_id="omarchy", family="omarchy", codename="", version="4")
TERM = Overlay(
    files={".config/term/config": ".config/dotsmith/overlay/term"},
    into=".config/term/config",
    block="include ~/.config/dotsmith/overlay/term",
)
WM = Overlay(needs=".config/wm/dotsmith.lua", into=".config/wm/main.lua", block='require("x")', comment="--")


@pytest.fixture
def box(make_ctx, tmp_path):
    """A home with Omarchy's default files, a repo with modules for them, and Omarchy's own tree."""
    skel = tmp_path / "skel"
    omarchy = Omarchy(overlays={"term": TERM, "wm": WM}, shipped={str(skel): ""}, modules=("wm",))
    shells = Shells(default="bash", install=("bash",))
    ctx = make_ctx(Config(shells=shells, modules=("term",), omarchy=omarchy))
    ctx.facts, ctx.pm = OMARCHY, Pacman(OMARCHY)
    for root in (skel, ctx.home):
        write(root / ".config/term/config", "omarchy = 1\n")
        write(root / ".config/wm/main.lua", "-- omarchy\n")
    write(layout.modules_dir(ctx.repo) / "term/.config/term/config", "ours = 1\n")
    write(layout.family_modules(ctx.repo, "omarchy") / "wm/.config/wm/dotsmith.lua", "-- ours\n")
    ctx.skel = skel
    return ctx


def _run(ctx):
    for task in (Links(), Overlays()):
        apply(task.plan(ctx))
        task.commit(ctx)


def _pending(ctx):
    return [c.summary for task in (Links(), Overlays()) for c in task.plan(ctx)]


# -- links --------------------------------------------------------------------------------


def test_a_mapped_file_is_linked_beside_omarchys(box):
    _run(box)
    theirs = box.home / ".config/term/config"
    assert not theirs.is_symlink()
    assert theirs.read_text().startswith("omarchy = 1\n")
    assert (box.home / ".config/dotsmith/overlay/term").read_text() == "ours = 1\n"
    assert _pending(box) == []


def test_the_omarchy_variant_replaces_the_shared_file_and_the_users_wins(box):
    rel = "term/.config/term/config"
    overlay = box.home / ".config/dotsmith/overlay/term"
    for text, root in (
        ("variant\n", layout.family_modules(box.repo, "omarchy")),
        ("mine\n", layout.user_modules(box.repo)),
        ("mine on omarchy\n", layout.user_family_modules(box.repo, "omarchy")),
    ):
        write(root / rel, text)
        _run(box)
        assert overlay.read_text() == text


def test_other_systems_never_see_the_map_or_the_variants(box):
    box.facts = FACTS
    links = desired_links(box)
    assert set(links) == {box.home / ".config/term/config"}


def test_a_file_omarchy_ships_is_never_linked_even_when_unknown_to_the_map(box):
    write(layout.user_modules(box.repo) / "btop/.config/btop/btop.conf", "mine\n")
    write(box.skel / ".config/btop/btop.conf", "theirs\n")
    write(box.home / ".config/btop/btop.conf", "theirs\n")
    _run(box)
    assert (box.home / ".config/btop/btop.conf").read_text() == "theirs\n"
    assert any("btop.conf" in n and "Omarchy ships" in n for n in box.notes)


def test_a_file_omarchy_starts_to_ship_is_given_back(box):
    """An update adds a default for a file dotsmith had linked: `cp` would write into the repo."""
    mine = write(layout.user_modules(box.repo) / "new/.config/new/conf", "mine\n")
    _run(box)
    target = box.home / ".config/new/conf"
    assert target.is_symlink()
    write(box.skel / ".config/new/conf", "theirs\n")
    _run(box)
    assert not target.is_symlink()
    assert target.read_text() == "theirs\n"
    assert mine.read_text() == "mine\n"
    assert _pending(box) == []


def test_the_shipped_map_can_name_a_folder_below_home(box, tmp_path):
    write(tmp_path / "share/new.conf", "theirs\n")
    write(layout.user_modules(box.repo) / "new/.config/new.conf", "mine\n")
    omarchy = replace(box.config.omarchy, shipped={str(tmp_path / "share"): ".config"})
    box.config = replace(box.config, omarchy=omarchy)
    assert box.home / ".config/new.conf" not in desired_links(box)


# -- blocks -------------------------------------------------------------------------------


def test_only_the_block_is_added(box):
    _run(box)
    text = (box.home / ".config/wm/main.lua").read_text()
    assert text == '-- omarchy\n\n-- >>> dotfiles >>>\nrequire("x")\n-- <<< dotfiles <<<\n'


def test_reset_to_omarchys_defaults_then_apply_brings_everything_back(box):
    """`omarchy reinstall configs` is `cp -af /etc/skel/. ~/`."""
    _run(box)
    before = {p: p.read_text() for p in (box.home / ".config").rglob("*") if p.is_file()}
    sources = {p: p.read_text() for p in layout.modules_dir(box.repo).rglob("*") if p.is_file()}
    subprocess.run(["cp", "-af", f"{box.skel}/.", str(box.home)], check=True)
    assert len(_pending(box)) == 2
    _run(box)
    assert {p: p.read_text() for p in before} == before
    assert {p: p.read_text() for p in sources} == sources  # nothing was written into the repo


def test_a_file_omarchy_dropped_is_not_created(box):
    (box.home / ".config/wm/main.lua").unlink()
    _run(box)
    assert not (box.home / ".config/wm/main.lua").exists()
    assert any("main.lua is gone or renamed" in n for n in box.notes)


def test_a_file_that_is_a_link_is_left_alone(box, tmp_path):
    target = box.home / ".config/wm/main.lua"
    target.unlink()
    real = write(tmp_path / "usr/main.lua", "theirs\n")
    target.symlink_to(real)
    _run(box)
    assert target.is_symlink() and real.read_text() == "theirs\n"


def test_without_our_file_there_is_no_block_and_an_old_one_goes(box):
    _run(box)
    shutil.rmtree(layout.family_modules(box.repo, "omarchy") / "wm")
    (layout.family_modules(box.repo, "omarchy") / "wm").mkdir()
    _run(box)
    assert (box.home / ".config/wm/main.lua").read_text() == "-- omarchy\n"


def test_git_gets_its_block_first_so_the_machines_own_lines_win(box):
    git = Overlay(
        files={".config/git/config": ".config/dotsmith/overlay/git"},
        into=".gitconfig",
        block="[include]\n\tpath = ~/.config/dotsmith/overlay/git",
        create=True,
        first=True,
    )
    write(layout.modules_dir(box.repo) / "term/.config/git/config", "[init]\n\tdefaultBranch = main\n")
    box.config = replace(box.config, omarchy=replace(box.config.omarchy, overlays={"git": git}))
    write(box.home / ".gitconfig", "[user]\n\tname = Ada Lovelace\n")
    _run(box)
    text = (box.home / ".gitconfig").read_text()
    assert text.index("[include]") < text.index("[user]")
    assert _pending(box) == []
    (box.home / ".gitconfig").unlink()
    _run(box)
    assert "[include]" in (box.home / ".gitconfig").read_text()


def test_blocks_survive_being_written_again_and_can_be_taken_out():
    text = upsert_block("a\n", "one", comment="--")
    assert upsert_block(upsert_block(text, "two", comment="--"), "one", comment="--") == text
    assert remove_block(text, comment="--") == "a\n"
    first = upsert_block("a\n", "one", first=True)
    assert first.startswith("# >>>") and remove_block(first) == "a\n"
    assert remove_block("a\n") == "a\n"


# -- settings that are environment variables ----------------------------------------------


@pytest.mark.parametrize("shell", ["bash", "sh"])
def test_a_variable_lists_only_files_that_exist(tmp_path, shell, monkeypatch):
    """lazygit stops with an error when a file in LG_CONFIG_FILE is missing."""
    monkeypatch.delenv("LG_CONFIG_FILE", raising=False)  # set on a machine that dotsmith manages
    overlay = Overlay(env={"LG_CONFIG_FILE": ("~/theirs.yml", "~/ours.yml")})
    config = Config(omarchy=Omarchy(overlays={"lazygit": overlay}))
    env = write(tmp_path / "env.sh", generated_files(config, tmp_path)["env.sh"])

    def value() -> str:
        script = f'. {env}; printf "%s" "${{LG_CONFIG_FILE-unset}}"'
        return subprocess.run([shell, "-c", script], capture_output=True, text=True, check=True).stdout

    assert value() == "unset"
    write(tmp_path / "ours.yml")
    assert value() == f"{tmp_path}/ours.yml"
    write(tmp_path / "theirs.yml")
    assert value() == f"{tmp_path}/theirs.yml,{tmp_path}/ours.yml"
