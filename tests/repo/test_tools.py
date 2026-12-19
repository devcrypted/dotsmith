"""Spec 0020: the commit-message check and the docs-first check (CI repeats what the hooks do)."""

from __future__ import annotations

import pytest

from tools import check_commit_msg as msg
from tools import docs_first


@pytest.fixture
def data(scopes_data):
    return scopes_data


# -- commit message and scope -------------------------------------------------------------------


@pytest.mark.parametrize(
    "subject",
    ["dotsmith: add the swap task", "docs: fix a link", "config: add ghostty", "agents: tighten the guard"],
)
def test_a_known_scope_prefix_passes(data, subject):
    assert msg.problems(subject, [], data) == []


@pytest.mark.parametrize(
    "subject", ["add the swap task", "feat: add swap", "Dotsmith: x", "dotsmith:x", "docs: "]
)
def test_a_missing_or_unknown_prefix_is_refused(data, subject):
    assert msg.problems(subject, [], data)


@pytest.mark.parametrize(
    "subject", ['Merge branch "x"', 'Revert "dotsmith: x"', "fixup! dotsmith: x", "squash! docs: y"]
)
def test_merges_reverts_and_fixups_are_left_alone(data, subject):
    assert msg.problems(subject, ["dotsmith/a.py", "docs/b.md"], data) == []


def test_a_commit_touches_one_scope_and_its_tests(data):
    ok = ["dotsmith/core/config.py", "tests/dotsmith/core/test_config.py"]
    assert msg.problems("dotsmith: change config", ok, data) == []
    mixed = [*ok, "docs/usage.md"]
    assert any("docs/usage.md" in p for p in msg.problems("dotsmith: change config", mixed, data))


def test_a_scope_exemption_needs_a_reason(data):
    files = ["dotsmith/a.py", "docs/b.md", "config/c.yaml"]
    body = "repo: move the folders\n\nScopes: all - a pure git mv, no content changes\n"
    assert msg.problems(body, files, data) == []
    assert msg.problems("repo: move\n\nScopes: all\n", files, data)


def test_the_trailers_the_harness_adds_do_not_matter(data):
    text = "docs: x\n\nCo-Authored-By: Someone <a@example.com>\nClaude-Session: https://example.com/s\n"
    assert msg.problems(text, ["docs/a.md"], data) == []


def test_main_reads_the_message_file(tmp_path, data, monkeypatch):
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text("nonsense\n")
    monkeypatch.setattr(msg, "staged_files", lambda: [])
    assert msg.main([str(path)]) == 1
    path.write_text("docs: fine\n")
    assert msg.main([str(path)]) == 0


# -- docs first, tests first, in CI --------------------------------------------------------------


def test_code_without_docs_or_tests_is_refused(data):
    problems = docs_first.problems(["dotsmith/core/config.py"], [], data)
    assert len(problems) == 2 and any("docs" in p for p in problems) and any("test" in p for p in problems)


def test_code_with_its_docs_and_tests_passes(data):
    files = ["dotsmith/core/config.py", "docs/features.md", "tests/dotsmith/core/test_config.py"]
    assert docs_first.problems(files, [], data) == []


def test_data_and_docs_alone_need_nothing(data):
    assert docs_first.problems(["config/config.yaml", "docs/usage.md"], [], data) == []


def test_a_trailer_with_a_reason_waives_the_check(data):
    messages = [
        "dotsmith: rename\n\nDocs-Impact: none - internal rename\nTests-Impact: none - covered by the suite\n"
    ]
    assert docs_first.problems(["dotsmith/a.py"], messages, data) == []
    assert docs_first.problems(["dotsmith/a.py"], ["dotsmith: x\n\nDocs-Impact: none\n"], data)


def test_each_code_scope_is_checked_against_its_own_tests(data):
    files = ["web/worker.js", "docs/usage.md", "tests/dotsmith/core/test_config.py"]
    assert any("tests/web/" in p for p in docs_first.problems(files, [], data))
