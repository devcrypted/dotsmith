"""Spec 0018, 0020: a machine's checkout holds only the code, the data and the user's layer."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from dotsmith.host import layout, sparse

GIT = ["git", "-c", "user.name=Ada Lovelace", "-c", "user.email=ada@example.com"]
TREE = {
    "dotsmith/__main__.py": "",
    "config/config.yaml": "x: 1\n",
    "user/.gitkeep": "",
    "web/index.html": "<html>\n",
    "tests/example.py": "x = 1\n",
    "docs/usage.md": "# usage\n",
    "windows/install.ps1": "x\n",
    "tools/gen.py": "x = 1\n",
}


def _git(cwd: Path, *argv: str) -> str:
    return subprocess.run([*GIT, *argv], cwd=cwd, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def upstream(tmp_path) -> Path:
    up = tmp_path / "upstream"
    for name, text in TREE.items():
        path = up / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(tmp_path, "init", "-q", "-b", "main", str(up))
    _git(up, "add", "-A")
    _git(up, "commit", "-q", "-m", "one")
    return up


def test_the_runtime_folders_are_the_code_the_data_and_the_users_layer():
    assert sparse.RUNTIME == (layout.CODE, layout.CONFIG, layout.USER)


def test_apply_checks_out_exactly_those_folders(tmp_path, upstream):
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--sparse", f"file://{upstream}", str(clone))
    assert sparse.is_sparse(clone)
    sparse.apply(clone)
    present = {p.name for p in clone.iterdir() if p.name != ".git"}
    assert present == {"dotsmith", "config", "user"}


def test_apply_repairs_a_clone_whose_list_is_out_of_date(tmp_path, upstream):
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--sparse", f"file://{upstream}", str(clone))
    _git(clone, "sparse-checkout", "set", "web", "docs")  # what an older layout would have left
    sparse.apply(clone)
    assert (clone / "dotsmith/__main__.py").exists() and not (clone / "web").exists()


def test_a_full_clone_is_not_sparse(tmp_path, upstream):
    full = tmp_path / "full"
    _git(tmp_path, "clone", "-q", f"file://{upstream}", str(full))
    assert not sparse.is_sparse(full)


def test_a_failure_is_an_error_not_a_traceback(tmp_path):
    with pytest.raises(sparse.SparseError, match="sparse-checkout"):
        sparse.apply(tmp_path)  # not a git repository


def test_it_runs_as_a_module_so_install_sh_can_use_it_before_anything_is_installed(tmp_path, upstream):
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--sparse", f"file://{upstream}", str(clone))
    _git(clone, "sparse-checkout", "set", layout.CODE)  # all install.sh can rely on being there
    done = subprocess.run(
        [sys.executable, "-P", "-m", "dotsmith.host.sparse", str(clone)],
        env={"PYTHONPATH": str(layout.REPO), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert (clone / "config/config.yaml").exists() and not (clone / "tools").exists()


def test_the_module_says_what_is_wrong_and_exits_nonzero(tmp_path):
    done = subprocess.run(
        [sys.executable, "-P", "-m", "dotsmith.host.sparse", str(tmp_path)],
        env={"PYTHONPATH": str(layout.REPO), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 1 and "sparse-checkout" in done.stderr
