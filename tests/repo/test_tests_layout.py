"""Spec 0020: tests mirror the source tree, scope by scope."""

from __future__ import annotations

import ast
from pathlib import Path

ALLOWED = {"conftest.py", "dotsmith", "windows", "web", "config", "repo", "e2e", "fixtures"}
PACKAGES = ("host", "core", "pkg", "tasks", "commands", "cli")


def _dotsmith_imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("dotsmith."):
            out.add(node.module.split(".")[1])
        elif isinstance(node, ast.ImportFrom) and node.module == "dotsmith":
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.Import):
            out |= {a.name.split(".")[1] for a in node.names if a.name.startswith("dotsmith.")}
    return out


def test_tests_has_only_the_listed_folders(repo):
    names = {
        p.name for p in (repo / "tests").iterdir() if p.name != "__pycache__" and not p.name.startswith(".")
    }
    assert names == ALLOWED, names


def test_no_python_test_sits_loose_in_tests(repo):
    assert not list((repo / "tests").glob("test_*.py"))


def test_a_dotsmith_test_lives_in_the_package_it_tests(repo):
    root = repo / "tests" / "dotsmith"
    assert {p.name for p in root.iterdir() if p.is_dir() and p.name != "__pycache__"} <= set(PACKAGES)
    bad = []
    for path in sorted(root.rglob("test_*.py")):
        package = path.relative_to(root).parts[0]
        if package not in _dotsmith_imports(path):
            bad.append(f"{path.relative_to(repo)} imports nothing from dotsmith.{package}")
    assert not bad, "\n".join(bad)


def test_every_scope_test_dir_has_tests(repo, scopes_data):
    for scope in scopes_data["scope"]:
        folder = repo / scope["test_dir"]
        found = [*folder.rglob("test_*.py"), *folder.rglob("*.test.mjs"), *folder.rglob("*.Tests.ps1")]
        assert found or scope["id"] in {"user", "tests", "docs", "agents", "repo", "tools"}, scope["id"]
