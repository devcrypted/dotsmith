"""Spec 0020: the PreToolUse hook enforces the order of work: spec, then docs, then tests, then code.

Each case builds a throwaway git project with the real scope map and runs the real hook on a
payload shaped like Claude Code's (tool_name, tool_input.file_path)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GUARD = REPO / ".claude" / "hooks" / "guard.py"
SESSION = REPO / ".claude" / "hooks" / "session.py"
SPEC = "docs/specs/0001-example.md"


def _git(project: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)


def _write(project: Path, rel: str, text: str = "x\n") -> None:
    path = project / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _spec(status: str) -> str:
    docs = "`docs/a.md`, `docs/usage.md`."
    return f"# 0001: Example\n\nStatus: {status}\n\n## Docs to update\n\n{docs}\n\n## Out of scope\n\nx\n"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    shutil.copytree(REPO / "tools", tmp_path / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / ".github").mkdir()
    shutil.copy(REPO / ".github" / "scopes.toml", tmp_path / ".github" / "scopes.toml")
    for rel in (
        "docs/a.md",
        "docs/usage.md",
        "dotsmith/core/config.py",
        "tests/dotsmith/core/test_config.py",
    ):
        _write(tmp_path, rel)
    _write(tmp_path, SPEC, _spec("approved"))
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "docs: start")
    return tmp_path


def _activate(project: Path, spec: str = SPEC) -> None:
    _write(project, ".claude/active-spec", spec + "\n")


def _run(project: Path, rel: str, tool: str = "Edit", env: dict | None = None, script: Path = GUARD):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "cwd": str(project),
        "tool_input": {key: str(project / rel)},
    }
    full = {k: v for k, v in os.environ.items() if k != "DOTSMITH_GUARD"}
    full |= {"CLAUDE_PROJECT_DIR": str(project), **(env or {})}
    return subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=full,
        check=False,
    )


def _denied(done) -> bool:
    return done.returncode == 2


def test_a_root_entry_no_scope_lists_is_refused(project):
    done = _run(project, "stray.txt", "Write")
    assert _denied(done) and "scopes.toml" in done.stderr


def test_code_needs_an_active_spec(project):
    done = _run(project, "dotsmith/core/config.py")
    assert _denied(done) and "spec" in done.stderr.lower()


def test_the_spec_must_be_approved(project):
    _write(project, SPEC, _spec("draft"))
    _activate(project)
    done = _run(project, "dotsmith/core/config.py")
    assert _denied(done) and "approved" in done.stderr


def test_an_active_spec_that_does_not_exist_is_refused(project):
    _activate(project, "docs/specs/0099-gone.md")
    assert _denied(_run(project, "dotsmith/core/config.py"))


def test_docs_come_before_code(project):
    _activate(project)
    done = _run(project, "dotsmith/core/config.py")
    assert _denied(done) and "docs/a.md" in done.stderr and "docs first" in done.stderr.lower()


def test_tests_come_before_code(project):
    _activate(project)
    _write(project, "docs/a.md", "changed\n")
    _write(project, "docs/usage.md", "changed\n")
    done = _run(project, "dotsmith/core/config.py")
    assert _denied(done) and "tests/dotsmith/" in done.stderr


def test_code_is_allowed_once_spec_docs_and_a_test_are_in_place(project):
    _activate(project)
    for rel in ("docs/a.md", "docs/usage.md", "tests/dotsmith/core/test_config.py"):
        _write(project, rel, "changed\n")
    assert _run(project, "dotsmith/core/config.py").returncode == 0


def test_a_commit_that_already_holds_the_docs_counts(project):
    _git(project, "checkout", "-q", "-b", "work")
    _activate(project)
    for rel in ("docs/a.md", "docs/usage.md", "tests/dotsmith/core/test_config.py"):
        _write(project, rel, "changed\n")
    _git(project, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-am", "docs: x")
    assert _run(project, "dotsmith/core/config.py").returncode == 0


def test_data_and_docs_are_free(project):
    assert _run(project, "config/config.yaml").returncode == 0
    assert _run(project, "docs/usage.md").returncode == 0
    assert _run(project, "user/config.yaml").returncode == 0


def test_tests_need_a_spec_and_docs_but_no_earlier_test(project):
    assert _denied(_run(project, "tests/dotsmith/core/test_config.py"))
    _activate(project)
    assert _denied(_run(project, "tests/dotsmith/core/test_config.py"))
    _write(project, "docs/a.md", "changed\n")
    _write(project, "docs/usage.md", "changed\n")
    assert _run(project, "tests/dotsmith/core/test_config.py").returncode == 0


def test_agent_files_need_a_spec_and_docs_but_not_a_test(project):
    assert _denied(_run(project, ".claude/rules/dotsmith.md", "Write"))
    _activate(project)
    _write(project, "docs/a.md", "changed\n")
    _write(project, "docs/usage.md", "changed\n")
    assert _run(project, ".claude/rules/dotsmith.md", "Write").returncode == 0


@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_every_edit_tool_is_covered(project, tool):
    assert _denied(_run(project, "dotsmith/core/config.py", tool))


@pytest.mark.parametrize("tool", ["Read", "Bash", "Grep"])
def test_other_tools_are_not_the_guards_business(project, tool):
    assert _run(project, "dotsmith/core/config.py", tool).returncode == 0


def test_the_owner_can_switch_it_off(project):
    assert _run(project, "dotsmith/core/config.py", env={"DOTSMITH_GUARD": "off"}).returncode == 0


def test_files_outside_the_project_are_left_alone(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere")
    done = _run(project, os.path.relpath(outside / "x.py", project))
    assert done.returncode == 0


def test_a_payload_it_cannot_read_does_not_block_work(project):
    done = subprocess.run(
        [sys.executable, str(GUARD)],
        input="not json",
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
    )
    assert done.returncode == 0


def test_the_session_hook_orients(project):
    _activate(project)
    done = _run(project, "x", script=SESSION)
    assert done.returncode == 0
    out = done.stdout
    assert "main" in out and "docs/architecture.md" in out and SPEC in out and "docs/a.md" in out
