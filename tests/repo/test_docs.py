"""Spec 0020: docs are part of the structure. Links resolve, named paths exist, the map matches the tree."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

CAPS = {"AGENTS.md": 120, "docs/architecture.md": 200}
ROOTS = ("dotsmith", "windows", "web", "tools", "config", "tests", "docs", ".github", ".claude")
LOCAL = {".claude/active-spec"}  # per-checkout state: named in docs, never committed
SKIP = ("docs/specs/0", "config/modules/", "config/desktop/", "user/", "node_modules/")
LINK = re.compile(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)\)")
TICKED = re.compile(r"`([^`\n]+)`")
PATHISH = re.compile(rf"^(?:{'|'.join(re.escape(r) for r in ROOTS)})/[\w.<>*{{}}/\[\]-]*$")


def _markdown(files: list[str]) -> list[str]:
    return [f for f in files if f.endswith(".md") and not f.startswith(SKIP)]


def _slug(heading: str) -> str:
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text))


def _anchors(path: Path) -> set[str]:
    return {_slug(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", path.read_text(), re.M)}


def test_every_relative_link_resolves(repo, files):
    bad = []
    for rel in _markdown(files):
        here = repo / rel
        for target in LINK.findall(here.read_text()):
            if re.match(r"[a-z][a-z0-9+.-]*:", target):
                continue
            name, _, anchor = target.partition("#")
            path = (here.parent / name).resolve() if name else here
            if not path.exists():
                bad.append(f"{rel}: {target} does not exist")
            elif anchor and path.suffix == ".md" and anchor not in _anchors(path):
                bad.append(f"{rel}: {target} has no such heading")
    assert not bad, "\n".join(bad)


def test_every_repo_path_a_doc_names_exists(repo, files):
    bad = []
    for rel in _markdown(files):
        for token in TICKED.findall((repo / rel).read_text()):
            token = token.strip()
            if not PATHISH.match(token) or "..." in token:
                continue
            solid = re.split(r"[<*{\[]", token)[0]
            if solid != token:  # a placeholder: only the folder before it has to exist
                solid = solid.rpartition("/")[0]
            if solid.startswith("user/") or token in LOCAL or not solid.rstrip("/"):
                continue
            if not (repo / solid.rstrip("/")).exists() and not (repo / solid).exists():
                bad.append(f"{rel}: `{token}`")
    assert not bad, "\n".join(bad)


def test_docs_index_lists_every_doc(repo, files):
    index = (repo / "docs" / "README.md").read_text()
    docs = [f for f in files if f.startswith("docs/") and f.endswith(".md") and f.count("/") == 1]
    missing = [Path(d).name for d in docs if Path(d).name != "README.md" and f"]({Path(d).name}" not in index]
    assert not missing, f"docs/README.md does not link: {missing}"


def test_architecture_names_every_scope_and_nothing_else(repo, scopes_data):
    text = (repo / "docs" / "architecture.md").read_text()
    section = text.split("## Scopes")[1].split("\n## ")[0]
    rows = [r for r in section.splitlines() if re.match(r"\| `[a-z]+` \|", r)]
    ids = {re.match(r"\| `([a-z]+)`", r).group(1) for r in rows}
    assert ids == {s["id"] for s in scopes_data["scope"]}
    for scope in scopes_data["scope"]:
        row = next(r for r in rows if r.startswith(f"| `{scope['id']}` |"))
        for path in scope["paths"]:
            assert f"`{path}`" in row or path in row, f"architecture.md: the {scope['id']} row lacks {path}"
        assert f"`{scope['commit_prefix']}:`" in row
        assert scope["test_dir"].rstrip("/") in row.replace("`", "")


@pytest.mark.parametrize("name", sorted(CAPS))
def test_the_always_loaded_docs_stay_short(repo, name):
    assert len((repo / name).read_text().splitlines()) <= CAPS[name], f"{name} is over {CAPS[name]} lines"


def test_every_spec_has_a_valid_status(repo, files):
    for rel in files:
        if re.fullmatch(r"docs/specs/\d{4}-[a-z0-9-]+\.md", rel):
            status = re.search(r"^Status: (\w+)", (repo / rel).read_text(), re.M)
            assert status and status.group(1) in {"draft", "approved", "done", "superseded"}, rel


def test_the_active_spec_if_any_exists(repo):
    marker = repo / ".claude" / "active-spec"
    if marker.exists():
        assert (repo / marker.read_text().strip()).is_file()
