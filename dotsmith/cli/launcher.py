"""The `dotsmith` command from PyPI (spec 0018): a thin launcher.

The wheel holds only the code. The data (config/, user/) lives in the user's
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
from datetime import datetime
from pathlib import Path

from dotsmith.commands import repo
from dotsmith.core import paths
from dotsmith.host import layout, sparse

REPO = layout.REPO
URL_OK = paths.URL_OK
HELP = """\
dotsmith (PyPI launcher): sets up your machine from your own dotfiles repo (a fork of {url}).
This machine has none yet. Run any command (for example `dotsmith plan`) and it asks which
repo to use, then clones it to ~/.dotfiles. `--repo URL` names it, `--yes` clones without asking
and `--ref NAME` pins a tag or branch. The choice is remembered in ~/.config/dotsmith/source.yaml.
"""
CHOICES = """\
Which dotfiles repo should this machine use?
  1) one I already have (my fork, or a private repo): paste its URL
  2) make my own private copy of {url} on GitHub (needs `gh auth login`)
  3) the project's own repo, read-only (I can't save changes of my own)"""


def packaged() -> bool:
    """True when this code was installed as a wheel: no config/ beside the package."""
    return not layout.config_file(REPO).is_file()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not packaged():
        from . import main as cli

        return cli.main(args)
    return _from_wheel(args)


# --- the pieces the tests replace -------------------------------------------------------------------


def _exec(argv: list[str], env: dict[str, str]) -> None:
    os.execve(argv[0], argv, env)


def _terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _today() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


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


def project_url() -> str:
    """The Source URL in the package metadata (pyproject.toml): the project's own repo."""
    for entry in _project_urls():
        label, _, url = entry.partition(",")
        if label.strip().lower() == "source":
            return url.strip()
    return ""


def known_url() -> str:
    """The repo this machine was told to use: $DOTFILES_REPO, else ~/.config/dotsmith/source.yaml."""
    return os.environ.get("DOTFILES_REPO") or paths.read_source().get("url", "")


def _from_wheel(args: list[str]) -> int:
    folder = paths.repo_dir()
    if layout.config_file(folder).is_file():
        return _rerun(folder, args)
    if "_ARGCOMPLETE" in os.environ:  # tab completion must never start a clone
        return 0
    if {"-h", "--help", "--version"} & set(args):
        print(HELP.format(url=project_url() or "the dotsmith project"), end="")
        return 0
    if not shutil.which("git"):
        return _error("git is not installed: install it (apt install git / dnf install git) and rerun")
    args, ref = _take_flag(args, "--ref")
    args, repo_url = _take_flag(args, "--repo")
    yes = bool({"-y", "--yes"} & set(args))
    if _halfway(folder):
        return _finish_clone(folder, args)
    replaced = ""  # the origin of an older clone set aside: never cloned again
    home_clone = Path.home() / "dotfiles"  # where the older installer put it
    older = [folder]
    if folder == Path.home() / ".dotfiles":
        older.append(home_clone)
    for old in older:
        if _is_older(old):
            done = _set_aside(old, yes)
            if isinstance(done, int):
                return done
            replaced = replaced or done
    if folder.exists() and any(folder.iterdir()):
        return _error(
            f"{folder} exists but is not a dotsmith checkout (no {layout.CONFIG}/); not cloning into it"
        )
    known = known_url()
    if replaced and known and repo._same(known, replaced):
        known = project_url() if yes else ""
    url, create = repo_url or known, False
    shown = str(folder).replace(str(Path.home()), "~", 1)
    if url:
        if not URL_OK.match(url):
            return _error(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
        if not yes and not repo_url:
            if not _terminal():
                return _error(f"no dotfiles at {shown}: run `dotsmith --yes <command>` to clone {url} there")
            if _ask(f"No dotfiles at {shown}. Clone {url} there? [Y/n]") not in ("", "y", "yes"):
                return _error("nothing was cloned")
    else:
        if not _terminal():
            return _error(
                "no dotfiles repo is chosen for this machine: rerun with `dotsmith --repo URL <command>` "
                "(your fork or private repo; add --yes to clone without asking)"
            )
        chosen = _choose()
        if isinstance(chosen, int):
            return chosen
        url, create = chosen
    if not URL_OK.match(url):
        return _error(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
    name = "" if not create else _copy_name()
    code = _clone(url, folder, ref, partial=not create)
    if code:
        return code
    if not layout.config_file(folder).is_file():
        shutil.rmtree(folder, ignore_errors=True)  # we just made it
        return _error(
            f"{url} has an older layout (no {layout.CONFIG}/), which this version can't use. "
            "Choose the project's repo or make a new copy of it; nothing was set up"
        )
    if create:
        code = _make_copy(folder, url, name)
        if code:
            shutil.rmtree(folder, ignore_errors=True)  # we just made it: a half-set-up clone would be reused
            return code
        url = repo._git(folder, "remote", "get-url", "origin").strip() or url
    try:
        paths.write_source(url, str(folder) if folder != Path.home() / ".dotfiles" else "")
    except (ValueError, OSError) as exc:
        print(f"warning: could not remember the repo ({exc})", file=sys.stderr)
    return _rerun(folder, args)


def _run_git(folder: Path, *argv: str) -> str | None:
    """git's output, or None when it failed."""
    done = subprocess.run(["git", *argv], cwd=folder, capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else None


def _halfway(folder: Path) -> bool:
    """A clone in today's layout whose folders were never checked out (a run that was cut short)."""
    if not (folder / ".git").exists():
        return False
    entry = layout.config_file(folder).relative_to(folder).as_posix()
    return bool(_run_git(folder, "ls-tree", "--name-only", "HEAD", "--", entry))


def _finish_clone(folder: Path, args: list[str]) -> int:
    print(f"Finishing the setup of {folder}, which was cut short.")
    try:
        sparse.apply(folder)
    except sparse.SparseError as exc:
        return _error(str(exc))
    if not layout.config_file(folder).is_file():
        return _error(f"{folder} is missing files it tracks: see `git -C {folder} status`")
    origin = (_run_git(folder, "remote", "get-url", "origin") or "").strip()
    if not known_url() and URL_OK.match(origin):
        paths.write_source(origin, str(folder) if folder != Path.home() / ".dotfiles" else "")
    return _rerun(folder, args)


def _is_older(folder: Path) -> bool:
    """A clone from before the current layout: the installer and config.yaml both at its root."""
    if not (folder / ".git").exists():
        return False
    marks = [layout.installer(folder).name, layout.config_file(folder).name]
    found = _run_git(folder, "ls-tree", "--name-only", "HEAD", "--", *marks) or ""
    return sorted(found.split()) == sorted(marks)


def _unsaved(folder: Path) -> list[str]:
    """Work that exists only in this clone: edits, new files, stashes, commits on no remote."""
    out = (_run_git(folder, "status", "--porcelain") or "").splitlines()
    out += (_run_git(folder, "stash", "list") or "").splitlines()
    unpushed = _run_git(folder, "log", "--oneline", "--branches", "HEAD", "--not", "--remotes")
    out += (unpushed or "").splitlines()
    return out


def _set_aside(folder: Path, yes: bool) -> str | int:
    """Rename an older clone so a new one can take its place. Returns its origin, or an exit code."""
    unsaved = _unsaved(folder)
    if unsaved:
        listed = "".join(f"\n  {line}" for line in unsaved[:20])
        return _error(
            f"{folder} is from an older version and holds work that is saved nowhere else:{listed}\n"
            "Commit and push it (or move it away), then rerun. Nothing was changed"
        )
    backup = Path.home() / f".dotfiles.old-{_today()}"
    while backup.exists():
        backup = backup.with_name(backup.name + "-2")
    if not yes:
        if not _terminal():
            return _error(f"{folder} is from an older version: rerun with --yes to keep it as {backup}")
        question = f"{folder} is from an older version. Keep it as {backup} and set up a new one? [Y/n]"
        if _ask(question) not in ("", "y", "yes"):
            return _error("nothing was changed")
    origin = (_run_git(folder, "remote", "get-url", "origin") or "").strip()
    folder.rename(backup)
    print(f"Kept the older {folder} as {backup}")
    return origin


def _copy_name() -> str:
    """A name for the private copy that is free on the user's GitHub account."""
    while True:
        name = _ask("Name for your private GitHub repo [dotfiles]:") or "dotfiles"
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            print("Use letters, digits, dots, dashes and underscores.")
            continue
        found = subprocess.run(["gh", "repo", "view", name], capture_output=True, check=False)
        if found.returncode != 0:
            return name
        print(f"You already have a repo called {name}: choose another name.")


def _choose() -> tuple[str, bool] | int:
    """Ask which repo this machine uses. Returns (url, make_a_copy), or an exit code."""
    project = project_url()
    print(CHOICES.format(url=project or "the project"))
    answer = _ask("Choose 1, 2 or 3:")
    if answer == "1":
        url = _ask("Repo URL (https://… or git@host:owner/name):").strip()
        return (url, False) if url else _error("no URL given; nothing was cloned")
    if answer in ("2", "3"):
        if not project:
            return _error("this install does not know the project's repo; use option 1 or `--repo URL`")
        if answer == "3":
            print("note: read-only. `dotsmith init --private` later makes your own copy.")
            return project, False
        if not shutil.which("gh"):
            return _error("the GitHub CLI (gh) is not installed: install it, run `gh auth login`, and rerun")
        return project, True
    return _error("nothing was cloned")


def _make_copy(folder: Path, upstream: str, name: str) -> int:
    """Your own private GitHub copy of the project, as `origin` (the project stays `upstream`)."""
    try:
        repo.init(folder, upstream=upstream, private=True, name=name)
    except repo.RepoError as exc:
        return _error(f"{exc}. Run `gh auth login`, then `dotsmith init --private` in {folder}")
    return 0


def _take_flag(args: list[str], flag: str) -> tuple[list[str], str]:
    """`--ref NAME` and `--repo URL` are the launcher's own: take them out, the CLI doesn't know them."""
    out, value, i = [], "", 0
    while i < len(args):
        if args[i] == flag and i + 1 < len(args):
            value, i = args[i + 1], i + 2
        elif args[i].startswith(flag + "="):
            value, i = args[i].partition("=")[2], i + 1
        else:
            out.append(args[i])
            i += 1
    return out, value


def _clone(url: str, folder: Path, ref: str, partial: bool = True) -> int:
    """A sparse clone: full history (update merges need it) and only the runtime folders
    (host/sparse.py) checked out. Partial (no file contents until needed) unless the clone is about
    to be pushed to a new repo, which needs every object. Never --depth."""
    argv = ["git", "clone", *(["--filter=blob:none"] if partial else []), "--sparse"]
    argv += [*(["--branch", ref] if ref else []), "--", url, str(folder)]
    done = subprocess.run(argv, check=False)
    if done.returncode != 0:
        return _error(
            f"git clone failed (exit {done.returncode}); nothing was set up. For a private repo, run "
            "`gh auth login` (or add an SSH key with `dotsmith ssh` once it is installed) and rerun"
        )
    try:
        sparse.apply(folder)
    except sparse.SparseError as exc:
        return _error(str(exc))
    return 0


def _rerun(folder: Path, args: list[str]) -> int:
    """Hand over to the repo's own code, so the data and the code are one version."""
    if not layout.entry_point(folder).is_file():
        return _error(
            f"{folder} has no {layout.CODE}/ checked out: "
            f"run `python3 -m {layout.CODE}.host.sparse {folder}` "
            f"or `git -C {folder} sparse-checkout reapply`"
        )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(folder), *([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])]
    )
    _exec(
        [sys.executable, "-P", "-m", layout.CODE, *args], env
    )  # -P: never import dotsmith from the current folder
    return 0  # not reached: exec replaces this process
