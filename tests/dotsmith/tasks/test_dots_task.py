"""The `dots` command, installed from this repo with uv (spec 0011)."""

from __future__ import annotations

import tomllib

import pytest

from dotsmith.core.config import Config
from dotsmith.host import layout
from dotsmith.tasks import TASKS, dots
from dotsmith.tasks.dots import Dots

RECEIPT = """[tool]
requirements = [{{ name = "dotsmith", editable = "{repo}" }}]
entrypoints = [{{ name = "dotsmith", install-path = "{bin}/dotsmith", from = "dotsmith" }}]
"""


def test_packaging_installs_the_dotsmith_command_with_current_dependencies():
    project = tomllib.loads(layout.pyproject(layout.REPO).read_text())
    assert project["project"]["scripts"] == {"dotsmith": "dotsmith.cli.launcher:main"}
    assert project["project"]["dependencies"] == ["pyyaml>=6.0.5", "argcomplete>=3.9.1"]
    assert project["build-system"]["build-backend"] == "uv_build"


def test_runs_after_mise_which_installs_uv():
    names = [t.name for t in TASKS]
    assert names.index("dots") > names.index("mise")


@pytest.fixture
def ctx(make_ctx, monkeypatch, tmp_path):
    calls = []
    tool_dir, bin_dir = tmp_path / "tools", tmp_path / "bin"
    monkeypatch.setattr(dots, "_uv", lambda: ["uv"])
    monkeypatch.setattr(dots, "_tool_dir", lambda uv: tool_dir)
    monkeypatch.setattr(dots, "run", lambda argv, **kw: calls.append(list(argv)))
    monkeypatch.setattr(dots, "output", lambda argv, **kw: f"{argv[-1]} completion\n")
    c = make_ctx(Config(dots_command=True))
    c.calls, c.tool_dir, c.bin_dir = calls, tool_dir, bin_dir
    return c


def _installed(ctx, repo):
    receipt = ctx.tool_dir / "dotsmith" / "uv-receipt.toml"
    receipt.parent.mkdir(parents=True)
    receipt.write_text(RECEIPT.format(repo=repo, bin=ctx.bin_dir))
    ctx.bin_dir.mkdir()
    (ctx.bin_dir / "dotsmith").write_text("")


def test_installs_dotsmith_editable_from_this_repo(ctx):
    install, completion = Dots().plan(ctx)
    assert install.summary == f"install the dotsmith command (uv tool install --editable {ctx.repo})"
    assert completion.summary == "write tab completion for dotsmith and dots (bash)"
    install.apply()
    assert ctx.calls == [["uv", "tool", "install", "--force", "--editable", str(ctx.repo)]]


def test_nothing_to_do_when_installed_from_this_repo_with_completion(ctx):
    _installed(ctx, ctx.repo)
    (ctx.home / ".config/dotsmith/shell").mkdir(parents=True)
    (ctx.home / ".config/dotsmith/shell/completion.bash").write_text("bash completion\n")
    assert Dots().plan(ctx) == []


def test_missing_or_stale_completion_is_written_for_each_installed_shell(ctx):
    _installed(ctx, ctx.repo)
    [change] = Dots().plan(ctx)
    assert change.summary == "write tab completion for dotsmith and dots (bash)"
    change.apply()
    assert (ctx.home / ".config/dotsmith/shell/completion.bash").read_text() == "bash completion\n"


def test_reinstalls_when_installed_from_another_clone(ctx):
    _installed(ctx, "/somewhere/else")
    assert "install the dotsmith command" in Dots().plan(ctx)[0].summary


def test_without_uv_it_says_so(ctx, monkeypatch):
    monkeypatch.setattr(dots, "_uv", lambda: None)
    assert Dots().plan(ctx) == []
    assert any("uv" in n for n in ctx.notes)


def test_can_be_switched_off(make_ctx):
    assert not Dots().enabled(make_ctx(Config(dots_command=False)))


def _project(ctx, target="dotsmith.cli.launcher:main"):
    layout.pyproject(ctx.repo).write_text(f'[project.scripts]\ndotsmith = "{target}"\n')


def _script(ctx, module):
    (ctx.bin_dir / "dotsmith").write_text(f"#!/x/python\nfrom {module} import main\nmain()\n")


def test_reinstalls_when_the_command_runs_an_entry_point_the_repo_no_longer_has(ctx):
    """After a layout change the editable install still points at the old module (spec 0020)."""
    _installed(ctx, ctx.repo)
    _project(ctx)
    _script(ctx, "dotsmith.launcher")
    install = Dots().plan(ctx)[0]
    assert "install the dotsmith command" in install.summary


def test_keeps_the_install_when_the_entry_point_is_current(ctx):
    _installed(ctx, ctx.repo)
    _project(ctx)
    _script(ctx, "dotsmith.cli.launcher")
    (ctx.home / ".config/dotsmith/shell").mkdir(parents=True)
    (ctx.home / ".config/dotsmith/shell/completion.bash").write_text("bash completion\n")
    assert Dots().plan(ctx) == []
