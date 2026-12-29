"""The commit checks of the user's own repo (spec 0024): secrets, personal data, blocked words.

They are this project's checks (.pre-commit-config.yaml), minus the ones for working on dotsmith itself,
with paths into dotsmith's folder. The file is generated inside the user's `.git/`, so their repo holds
nothing of it. In an older copy or a full clone the repo's own file is used as it is.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import yaml

from dotsmith.host import layout

FILE = Path(".git") / "dotsmith-checks.yaml"
KEEP = ("gitleaks", "forbidden-files", "blocked-words")


def text(repo: Path) -> str:
    data = yaml.safe_load(layout.commit_checks(repo).read_text())
    rules = layout.secret_rules(repo)
    repos = []
    for source in data["repos"]:
        hooks = [dict(h) for h in source["hooks"] if h["id"] in KEEP]
        for hook in hooks:
            entry = hook.get("entry", "")
            if hook["id"] == "blocked-words":
                hook["entry"] = f"env PYTHONPATH={shlex.quote(str(repo))} {entry}"
            elif hook["id"] == "gitleaks" and not entry:
                hook["args"] = ["--config", str(rules)]
            elif hook["id"] == "gitleaks":
                entry = entry.replace(rules.name, shlex.quote(str(rules)))
                hook["entry"] = (
                    entry.removesuffix(f" {layout.USER}") + " ." if "gitleaks dir" in entry else entry
                )
        if hooks:
            repos.append({**source, "hooks": hooks})
    kept = {k: v for k, v in data.items() if k.startswith("default_")}
    return "# Made by dotsmith; `dots apply` rewrites it.\n" + yaml.safe_dump(
        {**kept, "repos": repos}, sort_keys=False
    )


def current(repo: Path) -> bool:
    if not layout.is_split(repo):
        return True
    path = layout.own_repo(repo) / FILE
    return path.is_file() and path.read_text() == text(repo)


def write(repo: Path) -> list[str]:
    """Bring the file up to date; returns pre-commit's arguments that name it."""
    if not layout.is_split(repo):
        return []
    path = layout.own_repo(repo) / FILE
    path.write_text(text(repo))
    return ["--config", str(FILE)]
