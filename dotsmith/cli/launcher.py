"""The `dotsmith` command from PyPI (spec 0018): a thin launcher.

The wheel holds only this code. What it runs lives in two folders (spec 0024): dotsmith's own, with the
code and the shared config (always one version), and the user's repo, ~/.dotfiles, with only their files.
The first run sets both up; every run then hands over to the code in dotsmith's folder. An older copy,
where both are one repo, runs its own code as before. From a checkout, or the editable install the `dots`
task makes, it just runs the CLI. Standard library only until it hands over.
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
from dotsmith.core import completion, paths
from dotsmith.host import layout, sparse

REPO = layout.REPO
URL_OK = paths.URL_OK
HELP = """\
dotsmith (PyPI launcher): sets up your machine from {url}
and from your own dotfiles. This machine has none yet. Run any command (for example `dotsmith plan`) and it
asks where yours are, then keeps them in ~/.dotfiles. `--repo URL` names your repo, `--yes` doesn't ask and
`--ref NAME` pins a tag or branch of dotsmith.
"""
CHOICES = """\
Where are your own settings? (Only your files go there, never dotsmith itself.)
  1) in a repo I already have: paste its URL
  2) nowhere yet: make me a private repo on GitHub (needs `gh auth login`)
  3) nowhere yet: keep them on this machine for now"""


def packaged() -> bool:
    """True when this code was installed as a wheel: no config/ beside the package."""
    return not layout.config_file(REPO).is_file()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not packaged():
        from . import ready

        return ready.start(args)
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


def _own_version() -> str:
    from importlib import metadata

    try:
        return metadata.version("dotsmith")
    except metadata.PackageNotFoundError:
        return "unknown"


def engine_url() -> str:
    """Where dotsmith itself is cloned from ($DOTSMITH_SOURCE: a mirror, or the tests)."""
    return os.environ.get("DOTSMITH_SOURCE") or project_url()


def known_url() -> str:
    """The user's repo, as this machine was told: $DOTFILES_REPO, else ~/.config/dotsmith/source.yaml."""
    return os.environ.get("DOTFILES_REPO") or paths.read_source().get("url", "")


def _from_wheel(args: list[str]) -> int:
    own, engine = paths.repo_dir(), paths.engine_dir()
    if layout.config_file(own).is_file():
        return _rerun(own, args)  # an older copy: the whole project and the user's files in one repo
    if layout.config_file(engine).is_file() and layout.user_config(engine).is_file():
        return _rerun(engine, args)
    if {"_ARGCOMPLETE", completion.ASKING} & set(os.environ):  # tab completion must never start a clone
        return 0
    if {"-V", "--version"} & set(args):
        print(f"dotsmith {_own_version()}")
        return 0
    if {"-h", "--help"} & set(args):
        print(HELP.format(url=project_url() or "the dotsmith project"), end="")
        return 0
    if not shutil.which("git"):
        return _error(
            "git is not installed: install it (apt, dnf or `omarchy pkg add` install git) and rerun"
        )
    args, ref = _take_flag(args, "--ref")
    args, repo_url = _take_flag(args, "--repo")
    yes = bool({"-y", "--yes"} & set(args))
    if not URL_OK.match(engine_url()):
        return _error("this install does not know where dotsmith comes from; set DOTSMITH_SOURCE to its URL")
    if _kind(own) == "project":  # an older copy whose clone was cut short
        return _finish_older(own, args)
    replaced = ""  # the origin of an older clone set aside: never cloned again
    home_clone = Path.home() / "dotfiles"  # where the older installer put it
    older = [own, *([home_clone] if own == Path.home() / ".dotfiles" else [])]
    for old in older:
        if _kind(old) == "older":
            done = _set_aside(old, yes)
            if isinstance(done, int):
                return done
            replaced = replaced or done
    if own.exists() and any(own.iterdir()) and _kind(own) not in ("own", "empty"):
        return _error(f"{own} exists but does not look like your dotsmith files; nothing was changed in it")
    if not own.exists() or not any(own.iterdir()):
        code = _set_up_own(own, args, repo_url, replaced, yes)
        if code is not None:
            return code
    try:
        repo.install_engine(engine_url(), engine, ref)
        repo.scaffold(own)
        repo.join(engine, own)
    except (repo.RepoError, OSError) as exc:
        return _error(str(exc))
    return _rerun(engine, args)


def _set_up_own(own: Path, args: list[str], repo_url: str, replaced: str, yes: bool) -> int | None:
    """The user's repo: cloned, made on GitHub, or only here. An exit code when that ends the run."""
    known = known_url()
    if replaced and known and repo._same(known, replaced):
        known = ""
    url, create = repo_url or known, False
    shown = str(own).replace(str(Path.home()), "~", 1)
    if url and repo._same(url, engine_url()):
        url = ""  # the project itself holds nothing of the user's
    elif url:
        if not URL_OK.match(url):
            return _error(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
        if not yes and not repo_url:
            if not _terminal():
                return _error(f"nothing at {shown}: run `dotsmith --yes <command>` to clone {url} there")
            if _ask(f"Your files are not at {shown} yet. Clone {url} there? [Y/n]") not in ("", "y", "yes"):
                return _error("nothing was cloned")
    elif not yes:
        if not _terminal():
            return _error(
                "nobody to ask where your settings are: rerun with `dotsmith --repo URL <command>`, or with "
                "--yes to start with none of your own; nothing was changed"
            )
        chosen = _choose()
        if isinstance(chosen, int):
            return chosen
        url, create = chosen
        if url and not URL_OK.match(url):
            return _error(f"{url!r} is not a clone URL dotsmith accepts (https://, git@host:path or file://)")
    try:
        if url:
            repo.clone(url, own)
            kind = _kind(own)
            if kind == "project":
                _remember(url, own)
                return _finish_older(own, args)
            if kind not in ("own", "empty"):
                raise repo.RepoError(
                    f"{url} does not look like a dotsmith repo (no {layout.config_file(own).name} or "
                    "modules/ at its root), or is from an older version; nothing was set up"
                )
            if kind == "own":
                repo._git(own, "sparse-checkout", "disable")
        else:
            name = _copy_name() if create else ""
            repo.scaffold(own)
            if create:
                repo.publish(own, name)
    except repo.RepoError as exc:
        shutil.rmtree(own, ignore_errors=True)  # it was missing or empty: all of it is from this run
        return _error(f"{exc}" + (". Run `gh auth login`, then rerun" if create else ""))
    _remember(url or repo._remote(own, "origin"), own)
    return None


def _remember(url: str, own: Path) -> None:
    path = str(own) if own != Path.home() / ".dotfiles" else ""
    if not url and not path:
        return
    try:
        paths.write_source(url, path)
    except (ValueError, OSError) as exc:
        print(f"warning: could not remember the repo ({exc})", file=sys.stderr)


def _run_git(folder: Path, *argv: str) -> str | None:
    """git's output, or None when it failed."""
    done = subprocess.run(["git", *argv], cwd=folder, capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else None


def _kind(folder: Path) -> str:
    """What a clone holds, from its last commit: the whole "project" (an older copy), the user's "own"
    files, the "older" layout from before dotsmith, "empty" (no commit yet), or "" for anything else."""
    if not (folder / ".git").exists():
        return ""
    if not _run_git(folder, "rev-parse", "--verify", "-q", "HEAD"):
        return "empty"
    entry = layout.config_file(folder).relative_to(folder).as_posix()
    if _run_git(folder, "ls-tree", "--name-only", "HEAD", "--", entry):
        return "project"
    top = set((_run_git(folder, "ls-tree", "--name-only", "HEAD") or "").splitlines())
    config = layout.config_file(folder).name
    if {layout.installer(folder).name, config} <= top:
        return "older"
    return "own" if {config, *layout.USER_FOLDERS} & top else ""


def _finish_older(folder: Path, args: list[str]) -> int:
    """Check out what an older copy needs to run."""
    try:
        sparse.apply(folder)
    except sparse.SparseError as exc:
        return _error(str(exc))
    if not layout.config_file(folder).is_file():
        return _error(f"{folder} is missing files it tracks: see `git -C {folder} status`")
    if not known_url():
        _remember((_run_git(folder, "remote", "get-url", "origin") or "").strip(), folder)
    return _rerun(folder, args)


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
    """Ask where the user's files are. Returns (url, make_a_repo), or an exit code."""
    print(CHOICES)
    answer = _ask("Choose 1, 2 or 3:")
    if answer == "1":
        url = _ask("Repo URL (https://… or git@host:owner/name):").strip()
        return (url, False) if url else _error("no URL given; nothing was cloned")
    if answer == "2":
        if not shutil.which("gh"):
            return _error("the GitHub CLI (gh) is not installed: install it, run `gh auth login`, and rerun")
        return "", True
    if answer == "3":
        print("Fine. `dots init --private` puts them on GitHub later.")
        return "", False
    return _error("nothing was changed")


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
