"""Spec 0020: dotsmith/ has layers; a package imports only packages below it."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ORDER = ("host", "core", "pkg", "tasks", "commands", "cli")  # a package may import only the ones before it
BOOTSTRAP = (
    "dotsmith/cli/launcher.py",
    "dotsmith/core/paths.py",
    "dotsmith/core/layout.py",
    "dotsmith/host/sparse.py",
    "dotsmith/commands/repo.py",
)
REPO_NAMES = {"REPO", "repo", "root", "upstream", "clone", "checkout"}  # names that hold a repo root
PATH_NAMES = {"config.yaml", "cloud.yaml", "runtime-paths.txt", "pyproject.toml"}


def _sources(repo: Path) -> list[Path]:
    return sorted((repo / "dotsmith").rglob("*.py"))


def _module(repo: Path, path: Path) -> list[str]:
    parts = list(path.relative_to(repo).with_suffix("").parts)
    return parts[:-1] if parts[-1] == "__init__" else parts


def _imports(repo: Path, path: Path):
    """(imported dotted name, level, is_module_level, node) for every import in a file."""
    tree = ast.parse(path.read_text())
    top = {id(n) for n in tree.body}
    guarded = {
        id(n)
        for stmt in tree.body
        if isinstance(stmt, ast.If) and "TYPE_CHECKING" in ast.dump(stmt.test)
        for n in stmt.body
    }
    package = _module(repo, path)
    if path.name != "__init__.py":
        package = package[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, 0, id(node) in top, node
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)]
                name = ".".join([*base, *([node.module] if node.module else [])])
            else:
                name = node.module or ""
            if id(node) in guarded:
                continue
            yield name, node.level, id(node) in top, node


def _package_of(dotted: str) -> str | None:
    parts = dotted.split(".")
    return parts[1] if parts[0] == "dotsmith" and len(parts) > 1 and parts[1] in ORDER else None


def test_every_package_exists_and_nothing_else_sits_beside_them(repo):
    root = repo / "dotsmith"
    folders = {p.name for p in root.iterdir() if p.is_dir() and p.name != "__pycache__"}
    assert folders == {*ORDER, "scripts"}, folders
    assert {p.name for p in root.glob("*.py")} == {"__init__.py", "__main__.py"}
    for name in ORDER:
        assert (root / name / "__init__.py").is_file(), f"dotsmith/{name}/__init__.py"


def test_a_package_imports_only_packages_below_it(repo):
    bad = []
    for path in _sources(repo):
        here = _package_of(".".join(_module(repo, path)))
        if here is None:
            continue
        for name, _level, _top, node in _imports(repo, path):
            there = _package_of(name)
            if there and ORDER.index(there) > ORDER.index(here):
                bad.append(f"{path.relative_to(repo)}:{node.lineno} {here} imports {there} ({name})")
    assert not bad, "\n".join(bad)


def test_imports_across_packages_are_absolute(repo):
    bad = []
    for path in _sources(repo):
        for name, level, _top, node in _imports(repo, path):
            if level >= 2:
                bad.append(f"{path.relative_to(repo)}:{node.lineno} {'.' * level}{name}")
    assert not bad, "use `from dotsmith.<package>.<module> import …`, not `..`:\n" + "\n".join(bad)


def test_bootstrap_modules_import_only_the_standard_library_at_module_level(repo):
    allowed = {Path(p).with_suffix("").as_posix().replace("/", ".") for p in BOOTSTRAP}
    packages = {Path(p).parent.as_posix().replace("/", ".") for p in BOOTSTRAP} | {"dotsmith"}
    bad = []
    for rel in BOOTSTRAP:
        path = repo / rel
        assert path.is_file(), rel
        for name, _level, top, node in _imports(repo, path):
            if not top:
                continue  # a lazy import runs after the bootstrap has handed over
            root = name.split(".")[0]
            if root in sys.stdlib_module_names or root == "__future__" or name in allowed or name in packages:
                continue
            bad.append(f"{rel}:{node.lineno} imports {name}")
    assert not bad, "\n".join(bad)


def test_only_layout_knows_where_the_repo_is(repo):
    bad = []
    for path in _sources(repo):
        if path.relative_to(repo).as_posix() == "dotsmith/core/layout.py":
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "__file__":
                bad.append(f"{path.relative_to(repo)}:{node.lineno} uses __file__ (ask layout.REPO)")
    assert not bad, "\n".join(bad)


def _leftmost(node: ast.AST) -> ast.AST:
    while isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        node = node.left
    return node


def _holds_repo(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id in REPO_NAMES
    if isinstance(node, ast.Attribute):  # ctx.repo, self.repo, home_dir.parent
        return node.attr in REPO_NAMES or (node.attr == "parent" and _holds_repo(node.value))
    return False


def _is_literal_join(node: ast.AST) -> bool:
    """`<something holding the repo> / "literal"`, however long the chain."""
    return (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Div)
        and isinstance(node.right, ast.Constant)
        and isinstance(node.right.value, str)
        and _holds_repo(_leftmost(node))
    )


def test_no_module_but_layout_joins_a_repo_path_by_literal(repo):
    bad = []
    for path in _sources(repo):
        if path.relative_to(repo).as_posix() == "dotsmith/core/layout.py":
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if _is_literal_join(node):
                bad.append(f"{path.relative_to(repo)}:{node.lineno} repo / {node.right.value!r}")
            if isinstance(node, ast.Constant) and node.value in PATH_NAMES:
                bad.append(f"{path.relative_to(repo)}:{node.lineno} the file name {node.value!r}")
    assert not bad, "ask dotsmith.core.layout for the path:\n" + "\n".join(bad)


@pytest.mark.parametrize("name", ["host", "core", "pkg", "commands", "cli"])
def test_architecture_lists_every_module_of_a_package(repo, name):
    rows = [
        ln for ln in (repo / "docs/architecture.md").read_text().splitlines() if ln.startswith(f"| `{name}/`")
    ]
    assert len(rows) == 1, f"docs/architecture.md needs one row for {name}/"
    listed = {w for w in rows[0].split("|")[2].replace("`", "").replace(" ", "").split(",") if w}
    actual = {p.stem for p in (repo / "dotsmith" / name).glob("*.py") if p.name != "__init__.py"}
    assert listed == actual, f"{name}/: docs say {sorted(listed)}, code has {sorted(actual)}"
