"""The user's ~/.dotfiles as a repo (specs 0011, 0024): init, update, check, save, doctor.

``repo`` is where dotsmith runs from. Normally that is dotsmith's own folder and the user's files are in a
repo of their own (`layout.is_split`): `update` moves the first forward, everything else works on the
second. In an older copy both are one repo: the user changes only `user/`, and `update` merges the project
into it. Each function returns a dict, printed as text or, with --json, as JSON.

Standard library only at import: the PyPI launcher uses it before anything is installed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from dotsmith.host import layout, sparse

USER = f"{layout.USER}/"
USER_CONFIG = """\
# Your own settings, shared by all your machines (spec 0011). Merged over config.yaml and the
# preset, under each machine's profile. Same keys as config.yaml, e.g.:
#   aliases: {gs: git status}
#   apps: {zed: null}          # null removes something config.yaml or a preset adds
#   modules: [vim]             # links modules/vim/ from beside this file into $HOME
"""
README = """\
# My dotfiles

What makes a machine mine, applied by [dotsmith](https://github.com/devcrypted/dotsmith).

- `config.yaml`: my apps and settings
- `modules/<name>/`: my config files, linked into the home folder
- `presets/`: my answers for a kind of machine

On a new machine, run this, choose 1 and paste this repo's URL:

```bash
curl -fsSL https://dot.kamal.sh | bash
```
"""
GITIGNORE = """\
# Secrets and one machine's own settings never belong here (`dots save` refuses them too).
config.local.yaml
profile.yaml
.env
.env.*
*.pem
*.key
*.p12
*.pfx
*.kdbx
.netrc
"""
CONFIG = layout.user_config(Path()).name
START = {CONFIG: USER_CONFIG, "README.md": README, ".gitignore": GITIGNORE}  # a new repo of the user's
# This project's own commit-message rule is not for the user's commits.
OWN_COMMITS = {"SKIP": "commit-message-scope"}
# Hooks that keep secrets and personal data out of the user's layer (.pre-commit-config.yaml).
CHECKS = (
    ("--hook-stage", "manual", "gitleaks-user"),  # scans user/, staged or not
    ("forbidden-files",),
    ("blocked-words",),
)

GITHUB = re.compile(
    r"^(?:https://(?:[^@/]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])(?P<path>.+?)(?:\.git)?/?$"
)
GITHUB_SSH = "git@github.com:{}.git"
GITHUB_HTTPS = "https://github.com/{}.git"
# What git, ssh and GitHub say when the login is the problem, not the push itself.
_NO_LOGIN = re.compile(
    "could not read (Username|Password)|Authentication failed|Permission denied|Host key verification failed"
    "|terminal prompts disabled|returned error: 40[13]|Repository not found|without `workflow` scope"
)


class RepoError(Exception):
    pass


def _login(*, ask: bool) -> dict[str, str]:
    """Environment for git: the GitHub CLI's login as a last resort, since git's own settings may be a link
    that isn't there yet. Without ``ask``, git fails instead of asking a question behind captured output."""
    env = {} if ask else {"GIT_TERMINAL_PROMPT": "0"}
    if shutil.which("gh"):
        try:
            at = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
        except ValueError:
            return env
        env |= {
            "GIT_CONFIG_COUNT": str(at + 1),
            f"GIT_CONFIG_KEY_{at}": "credential.https://github.com.helper",
            f"GIT_CONFIG_VALUE_{at}": "!gh auth git-credential",
        }
    return env


def _git(repo: Path, *argv: str, check: bool = True, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["git", *argv],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **_login(ask=False), **(env or {})},
    )
    if check and result.returncode != 0:
        raise RepoError(f"`git {' '.join(argv)}` failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout


def _gh(*argv: str) -> str:
    try:
        result = subprocess.run(["gh", *argv], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise RepoError("the GitHub CLI (gh) isn't installed") from None
    if result.returncode != 0:
        raise RepoError(f"`gh {' '.join(argv)}` failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout


def _remote(repo: Path, name: str) -> str:
    return _git(repo, "remote", "get-url", name, check=False).strip()


def push_out(repo: Path, ref: str) -> str:
    """Push ``ref`` to origin with the first login that works (spec 0033); returns which one."""
    url = _remote(repo, "origin")
    github = GITHUB.match(url)
    if not github:
        _git(repo, "push", "--quiet", "origin", ref)
        return "git's own login"
    path = github["path"]
    ssh = ("your SSH key", GITHUB_SSH.format(path), None)  # ssh itself asks for a passphrase
    ways = [("the GitHub CLI", GITHUB_HTTPS.format(path), None)] if shutil.which("gh") else []
    ways.insert(0 if not url.startswith("https") else len(ways), ssh)
    # Without the GitHub CLI's login that _git adds.
    ways.append(("git's own login", GITHUB_HTTPS.format(path), {"GIT_CONFIG_COUNT": "0"}))
    failed = []
    for name, address, env in ways:
        try:
            # Another address for this one push: origin stays, and git still notes what it has.
            _git(repo, "-c", f"remote.origin.pushurl={address}", "push", "--quiet", "origin", ref, env=env)
            return name
        except RepoError as exc:
            if not _NO_LOGIN.search(str(exc)):
                raise
            failed.append(f"  {name}: {str(exc).partition('failed: ')[2] or exc}")
    raise RepoError(
        "not pushed, no login for GitHub works:\n"
        + "\n".join(failed)
        + "\nLog in with `gh auth login`, or set up a key with `dotsmith ssh`"
    )


def _same(a: str, b: str) -> bool:
    def norm(url: str) -> str:
        return url.strip().rstrip("/").removesuffix(".git").lower()

    return bool(a) and norm(a) == norm(b)


def _changed(repo: Path) -> list[str]:
    """Tracked files changed in the work tree (not new files), repo-relative."""
    lines = _git(repo, "status", "--porcelain", "--untracked-files=no").splitlines()
    return [line[3:].split(" -> ")[-1] for line in lines if line.strip()]


def _prefix(repo: Path) -> str:
    """Where the user's layer starts inside the repo that holds it."""
    return "" if layout.is_split(repo) else USER


def _user_files(repo: Path) -> list[str]:
    own, where = layout.own_repo(repo), _prefix(repo) or "."
    out = _git(own, "ls-files", "-z", "--cached", "--others", "--exclude-standard", where)
    return sorted({f for f in out.split("\0") if f and (own / f).exists()})


def _identity(repo: Path) -> dict[str, str]:
    """A stand-in author for a commit dotsmith makes before the user's git identity is set up."""
    if _git(repo, "config", "user.email", check=False).strip() or os.environ.get("GIT_AUTHOR_EMAIL"):
        return {}
    who = {"NAME": "dotsmith", "EMAIL": "dotsmith@localhost"}
    return {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in who.items()}


# -- the two folders (spec 0024) ----------------------------------------------------------


def clone(url: str, folder: Path, ref: str = "") -> None:
    """Partial (no file contents until needed) and sparse: only the root files until the caller says."""
    argv = ["git", "clone", "--filter=blob:none", "--sparse", *(["--branch", ref] if ref else [])]
    done = subprocess.run(
        [*argv, "--", url, str(folder)], check=False, env={**os.environ, **_login(ask=True)}
    )
    if done.returncode != 0:
        raise RepoError(
            f"git clone failed (exit {done.returncode}); nothing was set up. For a private repo, run "
            "`gh auth login` (or add an SSH key with `dotsmith ssh` once it is installed) and rerun"
        )


def install_engine(url: str, folder: Path, ref: str = "") -> None:
    """dotsmith's own folder: cloned when missing, finished when a clone was cut short."""
    if not (folder / ".git").exists():
        if folder.exists() and any(folder.iterdir()):
            raise RepoError(f"{folder} is where dotsmith goes, but something else is in it; move that away")
        clone(url, folder, ref)
    if not layout.config_file(folder).is_file():
        try:
            sparse.apply(folder)
        except sparse.SparseError as exc:
            raise RepoError(str(exc)) from None
    if not layout.config_file(folder).is_file():
        raise RepoError(f"{folder} is missing files it tracks: see `git -C {folder} status`")


def join(engine: Path, own: Path) -> None:
    """Point dotsmith's folder at the user's repo."""
    link = layout.user_link(engine)
    if link.is_symlink():
        link.unlink()
    link.symlink_to(own.resolve())
    exclude = layout.git_dir(engine) / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    line = f"/{layout.USER}\n"
    if line not in (exclude.read_text() if exclude.exists() else ""):
        with exclude.open("a") as f:
            f.write(line)


def scaffold(own: Path) -> list[str]:
    """Make ``own`` a repo with the user's few files; what is there stays. Returns what was made."""
    new = not (own / ".git").exists()
    own.mkdir(parents=True, exist_ok=True)
    if new:
        _git(own, "init", "--quiet", "--initial-branch=main")
    created: list[str] = []
    for folder in layout.USER_FOLDERS:
        if not (own / folder).is_dir():
            (own / folder).mkdir()
            created.append(f"{folder}/")
    empty = not _git(own, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    files = START if empty else {CONFIG: USER_CONFIG}
    made = [name for name in files if not (own / name).exists()]
    for name in made:
        (own / name).write_text(files[name])
    if empty:
        _git(own, "add", *files)
        _git(own, "commit", "--quiet", "-m", "Start my dotfiles", env=_identity(own))
    return created + made


def publish(own: Path, name: str) -> None:
    """The user's repo as a new private one on GitHub."""
    _gh("repo", "create", name, "--private", "--source", str(own), "--remote", "origin", "--push")


# -- commands ----------------------------------------------------------------------------


def init(repo: Path, *, upstream: str, private: bool = False, name: str = "dotfiles") -> dict[str, Any]:
    """Make the user's files that are missing; with ``private``, put their repo on GitHub."""
    if layout.is_split(repo):
        own = layout.own_repo(repo)
        created = scaffold(own)
        if private and not _remote(own, "origin"):
            publish(own, name)
        origin = _remote(own, "origin")
        return {
            "repo": str(own),
            "upstream": _remote(repo, "origin"),
            "origin": origin,
            "private_copy": bool(origin),
            "created": created,
        }
    if private and _same(_remote(repo, "origin"), upstream):
        raise RepoError(
            "this clone holds the whole project, which is not yours to publish: run `dotsmith split` first, "
            "so that your repo has only your own files"
        )
    created = []
    for folder in layout.USER_FOLDERS:
        path = layout.user_dir(repo) / folder
        if not path.is_dir():
            path.mkdir(parents=True)
            created.append(f"{USER}{folder}/")
    config = layout.user_config(repo)
    if not config.exists():
        config.write_text(USER_CONFIG)
        created.append(f"{USER}{config.name}")
    if not _remote(repo, "upstream"):
        _git(repo, "remote", "add", "upstream", upstream)
    origin = _remote(repo, "origin")
    return {
        "repo": str(repo),
        "upstream": _remote(repo, "upstream"),
        "origin": origin,
        "private_copy": bool(origin) and not _same(origin, upstream),
        "created": created,
    }


def update(repo: Path) -> dict[str, Any]:
    """The project's newest. dotsmith's own folder only moves forward; an older copy merges it, never
    with local edits outside user/, and a conflict is backed out completely."""
    split = layout.is_split(repo)
    outside = [p for p in _changed(repo) if split or not p.startswith(USER)]
    if outside and split:
        raise RepoError(
            f"files in dotsmith's own folder were edited: {', '.join(outside)}. Keep your version with "
            f"`dots edit <path>`, undo the edit with `git -C {repo} checkout .`, then rerun"
        )
    if outside:
        raise RepoError(
            f"local edits outside user/: {', '.join(outside)}. Move each into your own layer with "
            "`dots edit <path>` (or commit it), then rerun; nothing was changed"
        )
    remote = "upstream" if _remote(repo, "upstream") else "origin"
    _git(repo, "fetch", "--quiet", remote)
    branch = next(
        (
            b
            for b in ("main", "master")
            if _git(repo, "rev-parse", "--verify", "-q", f"{remote}/{b}", check=False)
        ),
        None,
    )
    if branch is None:
        raise RepoError(f"{remote} has no main or master branch")
    ref = f"{remote}/{branch}"
    count = int(_git(repo, "rev-list", "--count", f"HEAD..{ref}").strip() or 0)
    if count:
        merged = subprocess.run(
            ["git", "merge", *(["--ff-only"] if split else ["--no-edit"]), "--quiet", ref],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **OWN_COMMITS},
        )
        if merged.returncode != 0 and split:
            raise RepoError(f"{repo} has commits of its own, so it can't follow {ref}; nothing was changed")
        if merged.returncode != 0:
            files = _git(repo, "diff", "--name-only", "--diff-filter=U").split()
            _git(repo, "merge", "--abort", check=False)
            raise RepoError(
                f"conflict with {ref} in {', '.join(files) or 'the merge'}: those files were edited both "
                "here and upstream. Nothing was changed; move your edits into user/ (`dots edit`) and rerun"
            )
    if sparse.is_sparse(repo):  # a sparse clone: check out the folders the merged list names (spec 0018)
        try:
            sparse.apply(repo)
        except sparse.SparseError as exc:
            raise RepoError(str(exc)) from None
    return {"merged": count, "from": ref, "older_copy": not split and sparse.is_sparse(repo)}


def _run_hooks(argv: list[str], cwd: Path) -> tuple[int, str]:
    try:
        # uv installs pre-commit into ~/.local/bin, which a plain script's PATH may lack.
        local_bin = str(Path.home() / ".local" / "bin")
        env = {**os.environ, "PATH": os.pathsep.join([os.environ.get("PATH", ""), local_bin])}
        result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False, env=env)
    except FileNotFoundError:
        raise RepoError("pre-commit isn't installed; `./install.sh` sets it up (the hooks task)") from None
    return result.returncode, (result.stdout + result.stderr).strip()


def check(repo: Path, paths: list[str] | None = None) -> dict[str, Any]:
    """Secrets and personal data in the user's layer, with the repo's own commit checks."""
    from dotsmith.core import checks  # needs PyYAML

    files = paths if paths is not None else _user_files(repo)
    if not files:
        return {"ok": True, "findings": ""}
    findings = []
    config = checks.write(repo)
    for hook in CHECKS:
        argv = ["pre-commit", "run", *config, *hook]
        if hook[0] != "--hook-stage":
            argv += ["--files", *files]
        code, out = _run_hooks(argv, layout.own_repo(repo))
        if code != 0:
            findings.append(out)
    return {"ok": not findings, "findings": "\n".join(findings)}


def save(repo: Path, *, message: str, push: bool = False) -> dict[str, Any]:
    """Check the user's layer, commit it (only user/), and push it when asked."""
    split, own = layout.is_split(repo), layout.own_repo(repo)
    upstream = _remote(repo, "upstream")
    origin = _remote(own, "origin")
    if push and split and not origin:
        raise RepoError("your repo is only on this machine: run `dots init --private` to put it on GitHub")
    if push and not split and (not upstream or _same(origin, upstream)):
        raise RepoError("origin is the shared upstream repo, not yours: run `dots init --private` first")
    result = check(repo)
    if not result["ok"]:
        raise RepoError(f"not saved: secrets or personal data found\n{result['findings']}")
    _git(own, "add", "--all", _prefix(repo) or ".")
    staged = _git(own, "diff", "--cached", "--name-only").split()
    outside = [] if split else [p for p in _changed(repo) if not p.startswith(USER)]
    if staged:
        _git(own, "commit", "--quiet", "-m", message, env=OWN_COMMITS)
    login = push_out(own, "HEAD") if push else ""  # also what was committed since the last push
    return {"committed": staged, "outside_user": outside, "pushed": push, "login": login}


def doctor(repo: Path) -> dict[str, Any]:
    """Health of the user's repo: each check with ok and what to do when it isn't."""
    if layout.is_split(repo):
        own, edited = layout.own_repo(repo), _changed(repo)
        found = [
            ("your repo", (own / ".git").exists(), "run `dots init`"),
            ("on GitHub", bool(_remote(own, "origin")), "run `dots init --private` to back it up"),
            ("dotsmith's own folder is untouched", not edited, "use `dots edit`"),
        ]
        return {"checks": [{"name": n, "ok": ok, "fix": "" if ok else fix} for n, ok, fix in found]}
    upstream, origin = _remote(repo, "upstream"), _remote(repo, "origin")
    home_repo = Path.home() / ".dotfiles"
    checks = [
        (
            "location",
            repo.resolve() == home_repo.resolve(),
            f"move it: mv {repo} ~/.dotfiles && ~/.dotfiles/install.sh (links and dots are repaired)",
        ),
        ("user layer", layout.user_dir(repo).is_dir(), "run `dots init`"),
        ("upstream remote", bool(upstream), "run `dots init`"),
        (
            "private copy",
            bool(origin) and bool(upstream) and not _same(origin, upstream),
            "run `dotsmith split` to keep your changes in a repo of your own",
        ),
        (
            "edits only in user/",
            not [p for p in _changed(repo) if not p.startswith(USER)],
            "use `dots edit`",
        ),
    ]
    return {"checks": [{"name": n, "ok": ok, "fix": "" if ok else fix} for n, ok, fix in checks]}
