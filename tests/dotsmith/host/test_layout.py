"""Spec 0020: host/layout.py is the one place that says where the repo's files are."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from dotsmith.host import layout

HERE = Path("/somewhere/clone")

# function -> where it points, relative to a repo root. The one table in the repo that spells these out.
PATHS = {
    "code_dir": "dotsmith",
    "entry_point": "dotsmith/__main__.py",
    "installer": "install.sh",
    "scripts_dir": "dotsmith/scripts",
    "harden_script": "dotsmith/scripts/mint/harden.sh",
    "config_dir": "config",
    "config_file": "config/config.yaml",
    "cloud_file": "config/cloud.yaml",
    "presets_dir": "config/presets",
    "modules_dir": "config/modules",
    "seeds_dir": "config/seed",
    "skills_dir": "config/skills",
    "etc_dir": "config/etc",
    "cinnamon_dir": "config/desktop/cinnamon",
    "gnome_dir": "config/desktop/gnome",
    "data_dir": "config/data",
    "windows_data_dir": "config/windows",
    "user_dir": "user",
    "user_config": "user/config.yaml",
    "user_modules": "user/modules",
    "user_presets": "user/presets",
    "user_skills": "user/skills",
    "pyproject": "pyproject.toml",
    "git_dir": ".git",
    "git_hooks_dir": ".git/hooks",
}


@pytest.mark.parametrize(("name", "relative"), sorted(PATHS.items()))
def test_each_helper_points_where_the_layout_says(name, relative):
    assert getattr(layout, name)(HERE) == HERE / relative


def test_repo_is_the_folder_that_holds_the_code():
    assert (layout.REPO / "dotsmith" / "__main__.py").is_file()
    assert layout.entry_point(layout.REPO).is_file()


SHIPPED = sorted(
    n for n in PATHS if not n.startswith(("user_", "git_")) and n != "user_dir"
)  # a clone has .git, a wheel does not


@pytest.mark.parametrize("name", SHIPPED)
def test_what_the_repo_ships_exists(name):
    assert getattr(layout, name)(layout.REPO).exists(), name


def test_init_creates_these_folders_in_the_users_layer():
    assert layout.USER_FOLDERS == ("modules", "presets")


def test_the_folder_names_are_what_the_sparse_checkout_uses():
    assert (layout.CODE, layout.CONFIG, layout.USER) == ("dotsmith", "config", "user")


def test_the_windows_data_file_is_named_not_guessed():
    assert layout.windows_data(HERE, "personas.json") == HERE / "config/windows/personas.json"


def test_data_file_joins_under_data():
    assert layout.data_file(HERE, "nvidia-gpus.json") == HERE / "config/data/nvidia-gpus.json"


def test_install_sh_looks_for_the_same_entry_point():
    script = layout.installer(layout.REPO).read_text()
    relative = layout.entry_point(layout.REPO).relative_to(layout.REPO).as_posix()
    assert relative in script


def test_every_layout_function_the_architecture_doc_names_exists():
    text = (layout.REPO / "docs" / "architecture.md").read_text()
    named = set(re.findall(r"`layout\.(\w+)`", text))
    assert named, "architecture.md should name the layout helpers"
    assert all(callable(getattr(layout, n, None)) for n in named), sorted(
        n for n in named if not hasattr(layout, n)
    )
