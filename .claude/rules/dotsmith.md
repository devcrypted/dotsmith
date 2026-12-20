---
paths:
  - "dotsmith/**"
  - "install.sh"
---

# dotsmith/: the Linux CLI and engine

Gate **tdd**: approved spec, docs listed in it changed, a failing test in `tests/dotsmith/<package>/`, then code.

## Check first

- `docs/architecture.md` (layers) and `docs/features.md` (one row per task: add yours).
- `rg -n "def " dotsmith/` for an existing helper before writing one.
- Is it really logic? A package name, URL, version or path list is data: `config/config.yaml`.

## Rules

- Layers: `host ← core ← pkg ← tasks ← commands ← cli`. A package imports only from its left, with
  absolute imports (`from dotsmith.core.config import Config`); relative imports only inside a package.
- A repo path is written only in `host/layout.py`. Everything else calls `layout.<helper>(repo)`.
  Never `repo / "config"`, never `__file__`, never a whole-string `"config.yaml"`.
- Bootstrap modules (`cli/launcher`, `core/paths`, `host/layout`, `host/sparse`, `commands/repo`) import
  only the standard library at module level: they run before anything is installed.
- A task's `plan()` changes nothing; `apply` only what differs; a second run changes nothing.
- Nothing is forced: every behaviour has a switch in the profile or `config.local.yaml`.
- No personal data in code, tests or messages. `example.com`, `Ada Lovelace`.

## Put where

- New task: `tasks/<name>.py`, registered in `tasks/__init__.py` (the order is the run order).
- New subcommand: `commands/<name>.py`, wired in `cli/main.py`, documented in `docs/usage.md`.
- New profile question: `Profile` in `core/config.py`, `resolve()`, `commands/onboard.py`, a flag, `docs/features.md`.

## Done when

`python3 -m pytest -q`, `ruff check . && ruff format --check .`, the spec is `done`, commit `dotsmith: …`.
