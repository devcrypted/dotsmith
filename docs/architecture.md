# Architecture

The map of the repo: what lives where, who owns it, and what order work happens in. Agents read this
first. The machine-readable twin is [`.github/scopes.toml`](../.github/scopes.toml); `tests/repo/` fails
when the two, or the tree, disagree. Nothing here is a suggestion.

## The one idea

Every top-level folder is a **scope**: one purpose, one owner, one test folder, one commit prefix.
Data is in `config/` and `user/`. Code is in `dotsmith/` (Python), `windows/` (PowerShell), `web/` (JS)
and `tools/` (maintenance). A fact lives in exactly one place; everything else links to it.

## Scopes

| Scope | Path | Kind | Gate | Tests in | Commit prefix |
| --- | --- | --- | --- | --- | --- |
| `dotsmith` | `dotsmith/`, `install.sh` | code | tdd | `tests/dotsmith/` | `dotsmith:` |
| `windows` | `windows/` | code | tdd | `tests/windows/` | `windows:` |
| `web` | `web/` | code | tdd | `tests/web/` | `web:` |
| `tools` | `tools/` | ops | tdd | `tests/repo/` | `tools:` |
| `config` | `config/` | data | free | `tests/config/` | `config:` |
| `user` | `user/` | data | free | `tests/config/` | `user:` |
| `tests` | `tests/` | quality | spec | `tests/repo/` | `tests:` |
| `docs` | `docs/`, `README.md`, `CHANGELOG.md` | knowledge | free | `tests/repo/` | `docs:` |
| `agents` | `.claude/`, `AGENTS.md`, `CLAUDE.md` | agents | spec | `tests/repo/` | `agents:` |
| `repo` | `.github/`, `.vscode/`, `.dockerignore`, `.editorconfig`, `.gitignore`, `.gitleaks.toml`, `.gitleaksignore`, `.markdownlint.yaml`, `.pre-commit-config.yaml`, `.shellcheckrc`, `pyproject.toml`, `uv.lock`, `LICENSE` | repo | spec | `tests/repo/` | `repo:` |

Gate: `free` edit directly. `spec` needs an approved spec and the docs it lists changed first.
`tdd` is `spec` plus a failing test under the scope's test folder before the code.
A new root file or folder is a change to `scopes.toml` and this page first; any other root entry fails
`tests/repo/`. Owners are in `scopes.toml`; `.github/CODEOWNERS` is generated from it
(`python tools/scopes.py codeowners`).

## `dotsmith/`: layers

A package may import only packages to its left. `tests/repo/` checks every import.

| Package | Holds | Rule |
| --- | --- | --- |
| `host/` | `layout`, `system`, `hardware`, `progress`, `dconf`, `fsops`, `sparse`, `python` | The lowest layer: the machine, the filesystem, where the repo's files are. Knows nothing of config. |
| `core/` | `paths`, `checks`, `rules`, `state`, `config`, `presets`, `link`, `render`, `completion`, `catalog`, `release` | The model: schema, rules, rendering. No installs. |
| `pkg/` | `pm`, `apt`, `dnf`, `pacman` | Package-manager backends; tasks use `ctx.pm`, never a package manager directly. |
| `tasks/` | `base`, one file per task, `skill_links`, `ssh_key` | Plan, then apply. `__init__.py` holds the run order. |
| `commands/` | `repo`, `split`, `files`, `adopt`, `after_update`, `default_apps`, `software`, `reinstall`, `onboard`, `look`, `machine`, `hooks` | What a subcommand does. |
| `cli/` | `main`, `parser`, `ready`, `launcher`, `output`, `document` | The command line (Click, all of it in `parser`), output, the PyPI entry point; `ready` adds a missing library before the rest loads. |
| `scripts/` | `mint/harden.sh`, `mint/cinnamon-capture.sh`, `gnome/` | Shell code, and the code of our own GNOME extensions: what runs on machines. |

- `host/layout.py` is the only place a repo path is written (`config/config.yaml`, `config/modules`, …).
  Everything else asks it. A literal repo path anywhere else fails `tests/repo/`.
- Bootstrap modules import only the standard library (they run before anything is installed):
  `cli/launcher`, `core/paths`, `host/layout`, `host/sparse`, `commands/repo`.
- On a machine dotsmith's folder and the user's repo are two clones (spec 0024); `layout.user_dir` and
  `layout.own_repo` are the only places that know.
- No package names, URLs or versions for user software in Python: that is data in `config/`.

## `config/`: data

| Path | What | Reached by |
| --- | --- | --- |
| `config/config.yaml` | Every package, tool, persona, app, alias, setting; every key commented | `layout.config_file` |
| `config/omarchy/config.yaml` | What differs on Omarchy, merged over `config.yaml` only there (spec 0034) | `layout.family_config` |
| `config/omarchy/modules/<name>/` | Omarchy's variants of module files, and files only Omarchy gets (spec 0035) | `layout.module_roots` |
| `config/cloud.yaml` | Overrides for Claude Code cloud VMs | `layout.cloud_file` |
| `config/presets/` | Shareable base profiles; the website and Windows presets are generated from them | `layout.presets_dir` |
| `config/modules/<name>/` | Files symlinked into `$HOME` (was `home/`) | `layout.modules_dir` |
| `config/seed/<name>/` | Files copied into `$HOME` only where absent | `layout.seeds_dir` |
| `config/skills/` | Agent Skills shipped to users' AI tools (not `.claude/skills`, which is for this repo) | `layout.skills_dir` |
| `config/etc/` | System files installed under `/etc` | `layout.etc_dir` |
| `config/desktop/cinnamon/` | Saved Mint desktop look | `layout.cinnamon_dir` |
| `config/desktop/gnome/` | GNOME defaults (`dconf.ini`), `metadata.json` of our own extensions | `layout.gnome_dir` |
| `config/data/` | Generated reference data (`nvidia-gpus.json`) | `layout.data_dir` |
| `config/windows/` | Windows data: `packages.json`, `personas.json`, `harden.json`, generated `presets.json`, `home/` | `layout.windows_data_dir` |

`user/` has the same shape (`config.yaml`, `modules/`, `presets/`, `skills/`, `omarchy/`), merged over `config/`.
Upstream never ships a file in it (CI checks); personal values live only in `~/.config/dotsmith/`.

## Tests mirror the source

`tests/dotsmith/<package>/` for `dotsmith/<package>/` (a test there imports from that package),
`tests/windows/`, `tests/web/`, `tests/config/` (data checks), `tests/repo/` (governance: layout,
scopes, layering, docs, hooks), `tests/e2e/` (Docker installs), `tests/fixtures/` (shared data).

## Where a change goes

| I want to… | Scope and place | Read first |
| --- | --- | --- |
| Add or change an app, tool, package, persona, alias, preset | `config/` | [managing.md](managing.md), the `add-app` skill |
| Add a feature, task, command, profile question | `dotsmith/` after a spec | [features.md](features.md), `.claude/rules/dotsmith.md` |
| Change the Windows installer | `windows/` (data in `config/windows/`) | `.claude/rules/windows.md` |
| Change the website or install URL | `web/` | `web/README.md` |
| Change a rule for agents, a hook or a skill | `.claude/` after a spec | `.claude/rules/agents.md` |
| Change CI, packaging, a linter | `repo` scope after a spec | [contributing.md](contributing.md) |
| Move, add or remove a folder | `scopes.toml` + this page, then the move | below |

## Order of work (agents and people)

1. **Orient.** `git status`, the branch, and `.claude/active-spec`. A session hook prints them.
2. **Route.** Find the scope above. Its `.claude/rules/<scope>.md` loads when you touch its files.
3. **Check first.** `rg` for an existing helper or fact, find the one doc that owns it, find a spec.
4. **Spec.** Behaviour or structure change: `docs/specs/NNNN-<slug>.md`, approved before anything else.
5. **Docs.** Edit every file the spec's *Docs to update* lists, in the tense of the finished work.
6. **Tests.** Write the failing test in the scope's test folder; run it; see it fail.
7. **Code.** Make it pass.
8. **Verify.** Run every check in `AGENTS.md`, set the spec `done`, one scope per commit, prefixed `scope:`.

The `PreToolUse` hook (`.claude/hooks/guard.py`) refuses an edit that skips steps 4 to 6; CI repeats the
check on every push (`tools/docs_first.py`), because a hook only sees an agent's own edit tools.

## Changing the structure itself

Add the scope or path to `.github/scopes.toml`, describe it on this page, add its
`.claude/rules/<scope>.md`, regenerate `CODEOWNERS`, then move files with `git mv` in a commit that
changes nothing else. `tests/repo/` tells you what you forgot.
