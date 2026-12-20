"""Spec 0020: what the agents are told, and that the hooks and CI that back it up are wired."""

from __future__ import annotations

import json
import re

import yaml


def test_claude_md_only_imports_agents_md(repo):
    assert (repo / "CLAUDE.md").read_text().split() == ["#", "CLAUDE.md", "@AGENTS.md"]


def test_agents_md_sets_the_order_of_work(repo):
    text = (repo / "AGENTS.md").read_text()
    for needle in (
        "docs/architecture.md",
        ".github/scopes.toml",
        ".claude/active-spec",
        "Docs-Impact",
        "DOTSMITH_GUARD",
    ):
        assert needle in text, needle
    steps = re.findall(r"^\d\. \*\*(\w+)", text, re.M)
    assert steps == ["Orient", "Route", "Check", "Spec", "Docs", "Tests", "Code", "Verify"], steps


def test_the_hooks_are_registered(repo):
    settings = json.loads((repo / ".claude" / "settings.json").read_text())
    pre = settings["hooks"]["PreToolUse"]
    assert any(
        {"Write", "Edit", "MultiEdit", "NotebookEdit"} <= set(e["matcher"].split("|"))
        and any("hooks/guard.py" in h["command"] for h in e["hooks"])
        for e in pre
    )
    start = settings["hooks"]["SessionStart"]
    assert any("hooks/session.py" in h["command"] for e in start for h in e["hooks"])
    for event in settings["hooks"].values():
        for entry in event:
            for hook in entry["hooks"]:
                assert "$CLAUDE_PROJECT_DIR" in hook["command"], (
                    "hooks must not depend on the working directory"
                )


def test_the_active_spec_marker_is_never_committed(repo):
    assert ".claude/active-spec" in (repo / ".gitignore").read_text().split()


def test_the_commit_message_check_is_a_commit_msg_hook(repo):
    config = yaml.safe_load((repo / ".pre-commit-config.yaml").read_text())
    hooks = [h for r in config["repos"] for h in r["hooks"] if "tools.check_commit_msg" in h.get("entry", "")]
    assert hooks and hooks[0]["stages"] == ["commit-msg"]


def test_ci_runs_the_docs_first_check_and_the_tests_where_they_now_live(repo):
    ci = yaml.safe_load((repo / ".github" / "workflows" / "ci.yml").read_text())
    runs = "\n".join(str(s.get("run", "")) for job in ci["jobs"].values() for s in job["steps"])
    assert "tools.docs_first" in runs and "tests/web" in runs
    assert "web/public/*.test.mjs" not in runs


def test_the_skills_follow_the_work_order(repo):
    spec = (repo / ".claude" / "skills" / "spec" / "SKILL.md").read_text()
    assert ".claude/active-spec" in spec and "docs/specs/" in spec and "Docs to update" in spec
