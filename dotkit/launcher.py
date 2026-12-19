"""The `dotsmith` command from PyPI (spec 0018): a thin launcher.

The wheel holds only the code. The data (config.yaml, home/, presets/, ...) lives in the user's
own repo, ~/.dotfiles, which is the single source of truth. So when this runs from a wheel it
finds that repo (cloning it, sparse, on the first run) and re-runs the command with the repo's own
code, which means code and data are always the same version. From a checkout, or the editable
install the `dots` task makes, it just runs the CLI. Standard library only until it hands over.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import sparse

REPO = Path(__file__).resolve().parent.parent
# https, git@host:path (ssh) or file:// (a local mirror, used by the tests); never ext:: or an option.
URL_OK = re.compile(r"^(https://[^\s/]+/\S+|git@[A-Za-z0-9.-]+:\S+|file:///\S+)$")
HELP = """\
dotsmith (PyPI launcher): sets up your machine from your own dotfiles repo, ~/.dotfiles.
There is none here yet. Run any command (for example `dotsmith plan`) and it offers to clone
{url} there; `--yes` clones without asking and `--ref NAME` pins a tag or branch.
"""


def packaged() -> bool:
    """True when this code was installed as a wheel: no config.yaml beside the package."""
    return not (REPO / "config.yaml").is_file()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not packaged():
        from . import cli

        return cli.main(args)
    return _from_wheel(args)


# --- the pieces the tests replace -------------------------------------------------------------------


def _exec(argv: list[str], env: dict[str, str]) -> None:
    os.execve(argv[0], argv, env)


def _terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask(question: str) -> str:
    return input(question + " ").strip().lower()


def _project_urls() -> list[str]:
    from importlib import metadata

    try:
        return metadata.metadata("dotsmith").get_all("Project-URL") or []
    except metadata.PackageNotFoundError:
        return []


# --- the flow -----------------------------------------------------------------------------------------


def _error(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def clone_url() -> str:
    """$DOTFILES_REPO, else the Source URL in the package metadata (pyproject.toml)."""
    if "DOTFILES_REPO" in os.environ:
        return os.environ["DOTFILES_REPO"]
    for entry in _project_urls():
        label, _, url = entry.partition(",")
        if label.strip().lower() == "source":
            return url.strip()
    return ""


def _from_wheel(args: list[str]) -> int:
    home = Path.home()
    folder = Path(os.environ.get("DOTFILES_DIR") or home / ".dotfiles")
    if (folder / "config.yaml").is_file():
        return _rerun(folder, args)
    if "_ARGCOMPLETE" in os.environ:  # tab completion must never start a clone
        return 0
    if {"-h", "--help", "--version"} & set(args):
        print(HELP.format(url=clone_url() or "your dotfiles repo"), end="")
        return 0
    if folder.exists() and any(folder.iterdir()):
        return _error(f"{folder} exists but is not a dotsmith checkout (no config.yaml); not cloning into it")

    url = clone_url()
    if not URL_OK.match(url):
        return _error(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
    if not shutil.which("git"):
        return _error("git is not installed: install it (apt install git / dnf install git) and rerun")
    args, ref = _take_ref(args)
    shown = str(folder).replace(str(home), "~", 1)
    if not ({"-y", "--yes"} & set(args)):
        if not _terminal():
            return _error(f"no dotfiles at {shown}: run `dotsmith --yes <command>` to clone {url} there")
        if _ask(f"No dotfiles at {shown}. Clone {url} there? [Y/n]") not in ("", "y", "yes"):
            return _error("nothing was cloned")
    code = _clone(url, folder, ref)
    return code if code else _rerun(folder, args)


def _take_ref(args: list[str]) -> tuple[list[str], str]:
    """`--ref NAME` is the launcher's own flag: take it out, the CLI doesn't know it."""
    out, ref, i = [], "", 0
    while i < len(args):
        if args[i] == "--ref" and i + 1 < len(args):
            ref, i = args[i + 1], i + 2
        elif args[i].startswith("--ref="):
            ref, i = args[i].partition("=")[2], i + 1
        else:
            out.append(args[i])
            i += 1
    return out, ref


def _clone(url: str, folder: Path, ref: str) -> int:
    """A partial, sparse clone: full history (update merges need it), no file contents until
    needed, and only the folders in runtime-paths.txt checked out. Never --depth."""
    argv = ["git", "clone", "--filter=blob:none", "--sparse", *(["--branch", ref] if ref else []), "--"]
    done = subprocess.run([*argv, url, str(folder)], check=False)
    if done.returncode != 0:
        return _error(f"git clone failed (exit {done.returncode}); nothing was set up")
    try:
        sparse.checkout(folder, ["dotkit"])  # enough to read the list
        sparse.apply(folder)
    except sparse.SparseError as exc:
        return _error(str(exc))
    return 0


def _rerun(folder: Path, args: list[str]) -> int:
    """Hand over to the repo's own code, so the data and the code are one version."""
    if not (folder / "dotkit" / "__init__.py").is_file():
        return _error(f"{folder} has no dotkit/ checked out: run `git -C {folder} sparse-checkout reapply`")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(folder), *([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])]
    )
    _exec([sys.executable, "-m", "dotkit", *args], env)
    return 0  # not reached: exec replaces this process
