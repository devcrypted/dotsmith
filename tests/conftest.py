from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from dotsmith.cli import main as cli
from dotsmith.commands import machine, onboard
from dotsmith.commands.onboard import Hardware
from dotsmith.core.config import Config, Shells, User
from dotsmith.core.state import State
from dotsmith.host import layout
from dotsmith.host.system import Facts
from dotsmith.pkg.apt import Apt
from dotsmith.tasks import Context

FIXTURES = Path(__file__).resolve().parent / "fixtures"  # shared test data

FACTS = Facts(
    distro="ubuntu",
    distro_id="ubuntu",
    codename="noble",
    version="",
    arch="amd64",
    user="tester",
    wsl=False,
    nvidia_gpu=False,
)


@pytest.fixture
def make_ctx(tmp_path: Path):
    """Build a Context with a throwaway HOME and repo under tmp_path."""
    home = tmp_path / "home"
    repo = tmp_path / "repo"
    home.mkdir()
    layout.modules_dir(repo).mkdir(parents=True)

    def _make(config: Config | None = None) -> Context:
        config = config or Config(shells=Shells(default="bash", install=("bash",)))
        return Context(
            config=config,
            facts=FACTS,
            repo=repo,
            home=home,
            state=State(home / ".local/state/dotfiles/state.json"),
            run_id="run1",
            pm=Apt(FACTS),
        )

    return _make


def write(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def apply(changes) -> None:
    for change in changes:
        change.apply()


@pytest.fixture(autouse=True)
def _own_machine_dir(tmp_path_factory, monkeypatch):
    """Every test gets its own machine dir (spec 0011), so none can touch ~/.config/dotfiles."""
    monkeypatch.setenv("DOTFILES_MACHINE_DIR", str(tmp_path_factory.mktemp("machine")))


@pytest.fixture(autouse=True)
def _no_search_of_this_disk(monkeypatch):
    """`doctor` looks for large folders with sudo: never on the machine that runs the tests."""
    monkeypatch.setattr(machine, "_folders", lambda ctx, ask_password: {})


# --- a throwaway repo and HOME for tests that drive the command line (no tty) ---------------------
HW = Hardware(ram_gb=16, cpus=8, desktop=True, gpu="")
CONFIG = """\
packages: [git]
personas:
  node: {about: Node.js, packages: [nodejs]}
  python: {about: Python, packages: [python3]}
apps:
  jan: {about: AI app, when: [desktop], apt: [jan]}
"""
NODE = """\
about: A Node.js developer machine
profile: {role: desktop, personas: [node], docker: true, skip_apps: [jan]}
"""
SERVER = "about: A small server\nprofile: {role: server, docker: false}\n"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    layout.modules_dir(repo).mkdir(parents=True)
    layout.presets_dir(repo).mkdir(parents=True)
    layout.config_file(repo).write_text(CONFIG)
    (layout.presets_dir(repo) / "node-dev.yaml").write_text(NODE)
    (layout.presets_dir(repo) / "small-server.yaml").write_text(SERVER)
    monkeypatch.setattr(cli, "REPO", repo)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DOTFILES_MACHINE_DIR", str(repo))  # profile.yaml beside the test config
    monkeypatch.setattr(cli, "detect", lambda: FACTS)
    monkeypatch.setattr(onboard.Hardware, "probe", classmethod(lambda cls, facts: HW))
    monkeypatch.setattr(onboard, "git_identity", lambda: User(name="Ada Lovelace", email="ada@example.com"))
    monkeypatch.setattr(onboard, "terminal", lambda: None)
    return repo


def run_cli(repo: Path, *argv: str):
    return cli._context(cli._parse(["--config", str(layout.config_file(repo)), *argv]))


def saved_profile(repo: Path) -> dict:
    return yaml.safe_load((repo / "profile.yaml").read_text())
