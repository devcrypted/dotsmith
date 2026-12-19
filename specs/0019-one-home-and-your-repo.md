# 0019: One home folder, and your own repo

Status: draft

## Why

`dotsmith` from PyPI (spec 0018) clones the *project's* repo on a new machine, and nothing remembers which
repo a machine belongs to. A product has to send each user to their own fork (or help them make one),
and every machine of a user may use a different one. Also, dotsmith's files are spread over
`~/.config/dotfiles/` and `~/.dotfiles/`; one owned folder is easier to find, back up and delete.

## Decisions

- Everything dotsmith creates on a machine lives in **`~/.config/dotsmith/`** (Windows:
  `%ProgramData%\dotsmith\`): the clone, profile, local overrides, state, backups. (owner)
- The clone moves into it: **`~/.config/dotsmith/repo/`**. `~/.dotfiles` is no longer created. (owner)
- First run with no repo **asks** which repo to use; it never silently clones upstream. (owner)
- With no fork yet it **offers to create one** with `gh` (private, after login), never without a yes. (owner)
- The chosen URL is remembered **per machine** in `~/.config/dotsmith/source.yaml`. (owner)
- Existing machines are **moved automatically** on first run. (owner)

## Behaviour

- Layout: `~/.config/dotsmith/{repo/, profile.yaml, config.local.yaml, presets/, state/, source.yaml}`.
  `$DOTSMITH_HOME` overrides the folder (replaces `DOTFILES_MACHINE_DIR`; `DOTFILES_DIR` still
  points at a repo elsewhere, e.g. a checkout you develop in).
- Finding the repo, in order: `$DOTFILES_DIR`, the folder of the running checkout, `source.yaml`'s
  path, `~/.config/dotsmith/repo/`.
- No repo, on a terminal: "Which dotfiles repo should this machine use?" with three choices:
  paste a URL (your fork, or a private repo; the clone is a sparse clone as in spec 0018);
  create my own copy of dotsmith on GitHub (needs `gh` logged in; private by default; then clone it);
  use the project's own repo read-only (no `user/` changes can be pushed; says so).
  The answer is saved to `source.yaml` (`url:`, no secrets), so the next run on this machine doesn't ask.
- No terminal: exit 2 naming `--repo URL` (also `--yes` with `--repo`); never a silent upstream clone.
- Private repos: git's own credentials are used; if the clone fails for access, the message says to
  run `gh auth login` (or add an SSH key with `dotsmith ssh`) and rerun. `git` or `gh` missing:
  the message names the package; nothing is installed without asking.
- Migration: if `~/.config/dotfiles/` exists and `~/.config/dotsmith/` doesn't, move it over (and
  `~/.dotfiles` to `repo/`, fixing the `dots` tool's install path) on the first run, once, printing
  what moved. Windows likewise. Never overwrites an existing target; a conflict is reported and nothing moves.
- `install.sh` clones to the same place and writes `source.yaml`.
- Switching off: `--repo`/`source.yaml` pick another repo; a machine that keeps its checkout elsewhere sets `$DOTFILES_DIR`.

## Acceptance

- [ ] `machine_dir()` is `~/.config/dotsmith` (honours `$DOTSMITH_HOME`); no code or doc names `~/.config/dotfiles` except the migration.
- [ ] A new machine with a terminal is asked which repo; each of the three answers works (tests with a local repo and a fake `gh`); the URL is saved and not asked again.
- [ ] No terminal and no `--repo`: exit 2, nothing cloned. Only `https://`, `git@host:` and `file://` URLs are accepted (as in 0018).
- [ ] "Create my own copy" asks first, uses `gh repo create --private`, and stops with a clear message if `gh` is missing or logged out.
- [ ] A private-repo access failure names `gh auth login` and `dotsmith ssh`.
- [ ] Migration moves profile, local config, state and the clone, is idempotent, never overwrites, and the second run does nothing.
- [ ] Two machines with different `source.yaml` use different repos.
- [ ] `install.sh`, e2e (Ubuntu, Debian, Fedora), `windows/` scripts and their Pester tests use the new folder.
- [ ] README, USAGE, MANAGING, AGENTS and the `dotsmith` skill describe the one folder and the repo choice.

## Out of scope

A hosted catalogue of forks; non-GitHub forges' `create` (any git URL still works to clone);
syncing `profile.yaml` between machines (it's per machine on purpose).
