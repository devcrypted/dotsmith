"""Spec 0020: .github/scopes.toml is the one map of what lives where, and the tree obeys it."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tools import scopes

KINDS = {"code", "data", "quality", "knowledge", "agents", "repo", "ops"}
GATES = {"free", "spec", "tdd"}
KEYS = {"id", "title", "kind", "gate", "owner", "paths", "test_dir", "docs", "commit_prefix", "forbid_ext"}


def test_every_scope_is_complete_and_valid(scopes_data):
    assert scopes_data["version"] == 1
    for scope in scopes_data["scope"]:
        assert set(scope) >= KEYS, f"{scope.get('id')}: missing {KEYS - set(scope)}"
        assert scope["kind"] in KINDS and scope["gate"] in GATES, scope["id"]
        assert scope["owner"].startswith("@"), scope["id"]
        assert scope["paths"] and all(isinstance(p, str) for p in scope["paths"]), scope["id"]


def test_ids_and_commit_prefixes_are_unique(scopes_data):
    ids = [s["id"] for s in scopes_data["scope"]]
    prefixes = [s["commit_prefix"] for s in scopes_data["scope"]]
    assert len(ids) == len(set(ids)) and len(prefixes) == len(set(prefixes))


def test_a_path_belongs_to_one_scope(scopes_data):
    seen: dict[str, str] = {}
    for scope in scopes_data["scope"]:
        for path in scope["paths"]:
            assert path not in seen, f"{path} is in {seen[path]} and {scope['id']}"
            seen[path] = scope["id"]


def test_root_holds_only_what_a_scope_lists(files, scopes_data):
    allowed = {p.split("/")[0] for s in scopes_data["scope"] for p in s["paths"]}
    extra = sorted({f.split("/")[0] for f in files} - allowed)
    assert not extra, f"root entries no scope lists (add them to .github/scopes.toml): {extra}"


def test_every_listed_path_exists(repo, scopes_data):
    for scope in scopes_data["scope"]:
        if scope.get("optional"):
            continue
        for path in scope["paths"]:
            assert (repo / path).exists(), f"{scope['id']}: {path} does not exist"


def test_test_dirs_and_docs_exist(repo, scopes_data):
    for scope in scopes_data["scope"]:
        assert (repo / scope["test_dir"]).is_dir(), f"{scope['id']}: {scope['test_dir']}"
        for doc in scope["docs"]:
            assert (repo / doc).is_file(), f"{scope['id']} lists {doc}"


def test_files_have_the_types_their_scope_allows(files, scopes_data):
    for rel in files:
        scope = scopes.scope_of(rel, scopes_data)
        if scope is None:
            continue
        assert Path(rel).suffix.lower() not in scope["forbid_ext"], (
            f"{rel}: {Path(rel).suffix} does not belong in the {scope['id']} scope (data apart from logic)"
        )


def test_scope_of_picks_the_longest_match(scopes_data):
    assert scopes.scope_of("dotsmith/core/config.py", scopes_data)["id"] == "dotsmith"
    assert scopes.scope_of("install.sh", scopes_data)["id"] == "dotsmith"
    assert scopes.scope_of("config/config.yaml", scopes_data)["id"] == "config"
    assert scopes.scope_of("AGENTS.md", scopes_data)["id"] == "agents"
    assert scopes.scope_of("nope.txt", scopes_data) is None


def test_codeowners_is_what_scopes_toml_generates(repo, scopes_data):
    assert (repo / ".github" / "CODEOWNERS").read_text() == scopes.codeowners(scopes_data)


def test_the_sparse_checkout_is_the_runtime_scopes(scopes_data):
    from dotsmith.host import sparse

    runtime = {
        p.rstrip("/") for s in scopes_data["scope"] if s.get("runtime") for p in s["paths"] if p.endswith("/")
    }
    assert set(sparse.RUNTIME) == runtime


def test_every_scope_has_agent_rules_that_load_on_its_files(repo, scopes_data):
    for scope in scopes_data["scope"]:
        rule = repo / ".claude" / "rules" / f"{scope['id']}.md"
        assert rule.is_file(), f"{rule.relative_to(repo)} is missing"
        text = rule.read_text()
        assert text.startswith("---\n"), f"{rule.name}: no frontmatter"
        front = yaml.safe_load(text.split("---\n")[1])
        globs = set(front["paths"])
        for path in scope["paths"]:
            want = f"{path}**" if path.endswith("/") else path
            assert want in globs, f"{rule.name}: paths must include {want!r}"
        assert len(text.splitlines()) <= 60, f"{rule.name} is too long: agents read it on every touch"


@pytest.mark.parametrize(
    "prefix", ["dotsmith", "windows", "web", "tools", "config", "tests", "docs", "agents", "repo"]
)
def test_the_documented_commit_prefixes_exist(scopes_data, prefix):
    assert prefix in {s["commit_prefix"] for s in scopes_data["scope"]}
