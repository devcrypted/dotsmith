"""Spec 0021: `apply` shows the plan and asks first; `--yes` skips the question."""

from __future__ import annotations

import io
from argparse import Namespace

import pytest

from dotsmith.cli import main as cli
from dotsmith.tasks.base import Change


class FakeTask:
    name = "demo"
    once = False

    def __init__(self, fail: bool = False) -> None:
        self.applied = 0
        self.fail = fail

    def enabled(self, ctx) -> bool:
        return True

    def fingerprint(self, ctx) -> str:
        return ""

    def plan(self, ctx):
        ctx.note("a note")
        return [] if self.applied else [Change("install demo", self._apply)]

    def upgrade(self, ctx):
        return []

    def commit(self, ctx) -> None:
        pass

    def _apply(self) -> None:
        if self.fail:
            raise OSError("no network")
        self.applied += 1


def _args(command="apply", **more) -> Namespace:
    return Namespace(**{"command": command, "rerun": [], "json": False, "yes": False, **more})


def _run(ctx, task, monkeypatch, answer: str | None, **more) -> int:
    tty = None if answer is None else io.StringIO(answer)
    monkeypatch.setattr(cli.onboard, "terminal", lambda: tty)
    return cli.run(ctx, _args(**more), [task])


@pytest.mark.parametrize("answer", ["n\n", "\n", ""])
def test_nothing_changes_without_a_yes(make_ctx, monkeypatch, capsys, answer):
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, answer) == 2
    out = capsys.readouterr().out
    assert task.applied == 0 and "install demo" in out and "Plan: 1 to add" in out
    assert "Nothing was changed" in out


def test_yes_at_the_question_applies(make_ctx, monkeypatch, capsys):
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, "y\n") == 0
    out = capsys.readouterr().out
    assert task.applied == 1 and out.index("Plan: 1 to add") < out.index("Apply complete!")
    assert "note: a note" in out[out.index("Apply complete!") :]  # reminders come last, where they are read


def test_the_yes_flag_shows_the_plan_and_never_asks(make_ctx, monkeypatch, capsys):
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, None, yes=True) == 0
    out = capsys.readouterr().out
    assert task.applied == 1 and "Plan: 1 to add" in out and "Apply these changes?" not in out


def test_no_terminal_and_no_yes_exits_2(make_ctx, monkeypatch, capsys):
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, None) == 2
    assert task.applied == 0 and "--yes" in capsys.readouterr().err


def test_nothing_to_change_asks_nothing(make_ctx, monkeypatch, capsys):
    task = FakeTask()
    task.applied = 1
    assert _run(make_ctx(), task, monkeypatch, None) == 0
    assert capsys.readouterr().out.count("No changes.") == 1


def test_upgrade_asks_too_and_plan_never_does(make_ctx, monkeypatch):
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, "n\n", command="upgrade") == 2 and task.applied == 0
    assert _run(make_ctx(), task, monkeypatch, None, command="plan") == 0 and task.applied == 0


def test_json_without_yes_needs_confirmation_and_with_it_prints_one_document(make_ctx, monkeypatch, capsys):
    import json

    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, "y\n", json=True) == 2 and task.applied == 0
    assert json.loads(capsys.readouterr().out)["summary"]["add"] == 1
    assert _run(make_ctx(), task, monkeypatch, None, json=True, yes=True) == 0
    assert json.loads(capsys.readouterr().out)["changes"][0]["status"] == "done"


def test_the_first_apply_ends_with_what_to_do_next(make_ctx, monkeypatch, capsys):
    ctx = make_ctx()
    assert _run(ctx, FakeTask(), monkeypatch, None, yes=True) == 0
    out = capsys.readouterr().out
    for command in ("dots status", "dots add", "dots edit", "dots save", "dots update"):
        assert command in out
    assert _run(ctx, FakeTask(), monkeypatch, None, yes=True) == 0
    assert "dots update" not in capsys.readouterr().out  # a greeting, not a lecture on every run


def test_a_failure_says_what_failed_how_to_retry_and_exits_1(make_ctx, monkeypatch, capsys):
    assert _run(make_ctx(), FakeTask(fail=True), monkeypatch, None, yes=True) == 1
    out = capsys.readouterr().out
    assert "no network" in out and "dotsmith apply" in out and "dots update" not in out
    assert "Apply complete!" not in out and "Stopped" in out


# --- Python replaced by the system upgrade while dotsmith runs on it ------------------------


@pytest.fixture
def upgraded(monkeypatch):
    """The first task replaces Python; what the program would start instead is collected."""
    started, stamps = [], iter([(1, 1), (1, 1), (2, 2)])  # the preview, the run, after its first task
    monkeypatch.setattr(cli.python, "stamp", lambda: next(stamps, (2, 2)))
    monkeypatch.setattr(cli.python, "usable", lambda: True)
    monkeypatch.setattr(cli.python, "start_again", lambda args, env: started.append((args, env)))
    return started


def _two(name="later"):
    later = FakeTask()
    later.name = name
    return [FakeTask(), later]


def test_a_replaced_python_does_the_rest_in_a_new_process(make_ctx, upgraded, capsys):
    tasks = _two("fonts")
    assert cli.run(make_ctx(), _args(yes=True), tasks) == 0
    assert (tasks[0].applied, tasks[1].applied) == (1, 0)
    assert upgraded == [(["apply", "--yes", "--only", "fonts"], {cli.RESUMED: "first"})]
    assert "Python itself was updated" in capsys.readouterr().out


def test_the_new_process_neither_previews_nor_asks_and_still_greets(make_ctx, monkeypatch, capsys):
    monkeypatch.setenv(cli.RESUMED, "first")
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, None, yes=True) == 0
    out = capsys.readouterr().out
    assert task.applied == 1 and "Plan: 1 to add" not in out and "dots update" in out


def test_that_variable_alone_never_skips_the_question(make_ctx, monkeypatch):
    monkeypatch.setenv(cli.RESUMED, "first")
    task = FakeTask()
    assert _run(make_ctx(), task, monkeypatch, "n\n") == 2 and task.applied == 0


def test_a_new_python_that_cannot_run_dotsmith_says_so(make_ctx, monkeypatch, upgraded, capsys):
    monkeypatch.setattr(cli.python, "usable", lambda: False)
    assert cli.run(make_ctx(), _args(yes=True), _two()) == 1
    assert not upgraded and "dotsmith apply" in capsys.readouterr().out


def test_an_unexpected_error_is_a_message_not_a_traceback(make_ctx, capsys):
    def broken():
        raise LookupError("unknown encoding: idna")

    task, ctx = FakeTask(), make_ctx()
    task._apply = broken
    assert cli.run(ctx, _args(yes=True), [task]) == 1
    out = capsys.readouterr().out
    assert "LookupError: unknown encoding: idna" in out and "Traceback" not in out and "Stopped" in out
    assert "Traceback" in ctx.state.path.with_name("last-error.txt").read_text()


def test_cloud_counts_as_yes(repo, monkeypatch):
    """Spec 0021: a cloud VM's setup script has nobody to ask."""
    monkeypatch.setattr(cli, "_use_cloud_overlay", lambda path: None)
    seen = []
    monkeypatch.setattr(cli, "run", lambda ctx, args, tasks: seen.append((args.command, args.yes)) or 0)
    assert cli.main(["--config", str(cli.layout.config_file(repo)), "cloud"]) == 0
    assert seen == [("apply", True)]
