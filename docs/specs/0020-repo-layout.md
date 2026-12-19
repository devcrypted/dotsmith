# 0020: Repo layout by scope, enforced

Status: approved

## Why

Root holds 30+ entries of mixed purpose (data, code, docs, tools). Nothing says where a new file
goes, nothing enforces it, and repo paths are hard-coded in 13 modules. We want one folder per
purpose, one owner per folder, and rules that keep it that way: an agent must know what to check
first, and docs come before tests, tests before code.

## Decisions

Answered in conversation: this is the owner's own repo, no forks to keep compatible; the layout must
be long-term, role/scope based, and CODEOWNERS-ready; Claude rules must enforce docs first, work second.

Taken as the recommended default (owner did not answer; change before approving if wrong):

- Guard hook **blocks** out-of-order edits (not warn-only).
- PyPI 0.1.0 is **yanked** after 0.2.0 is published.
- Every scope is owned by the repository owner now; teams are a one-line change in `scopes.toml` later.
- One shot, no compatibility release: the owner reruns `install.sh` once per machine.

## Behaviour

### Layout (one scope per top-level folder)

| Path | Scope | Holds |
| --- | --- | --- |
| `dotsmith/` | code | Linux CLI and engine (was `dotkit/`): `host/`, `core/`, `pkg/`, `tasks/`, `commands/`, `cli/`, `scripts/` |
| `windows/` | code | PowerShell only: `install.ps1`, `harden.ps1`, `ssh.ps1` |
| `web/` | code | `worker.js`, `wrangler.toml`, `public/` (its JS tests live in `tests/web/`) |
| `config/` | data | Everything installed or placed: `config.yaml`, `cloud.yaml`, `presets/`, `modules/` (was `home/`), `seed/`, `etc/`, `desktop/`, `skills/`, `data/`, `windows/` (JSON data, `home/`) |
| `user/` | data | The owner's layer, same shape as `config/` |
| `tests/` | quality | Mirrors the source tree; `tests/repo/` holds governance tests |
| `docs/` | knowledge | `architecture.md`, `usage.md`, `managing.md`, `features.md`, `cloud.md`, `contributing.md`, `specs/` |
| `tools/` | ops | Maintainer-only generators (`nvidia-gpu-table.py`) |
| `.claude/` `.github/` | agents / repo | Rules, hooks, skills; CI, CODEOWNERS, `scopes.toml` |

Root keeps only what tools require there: `AGENTS.md`, `CLAUDE.md`, `README.md`, `LICENSE`,
`install.sh`, `pyproject.toml`, `uv.lock`, and tool dotfiles. `runtime-paths.txt` is deleted; a
sparse checkout is `dotsmith config user` (one constant in `host/sparse.py`, which `install.sh` runs).

Rules of the layout: data only in `config/` and `user/`; code only in `dotsmith/`, `windows/`, `web/`;
the test for `X/a/b.py` lives in `tests/X/a/`; no `.py` in `config/`, no `.ps1` outside `windows/`.
Python layering is `host` ← `core` ← `pkg` ← `tasks` ← `commands` ← `cli` (a package may import only
packages to its left), and an import against that direction is a failure. The bootstrap modules
(`cli/launcher`, `core/paths`, `host/layout`, `host/sparse`, `commands/repo`) import only the standard
library, because they run before anything is installed.

### `host/layout.py`

The lowest layer (amendment 8). The only module that writes a repo path (`config/config.yaml`, `config/modules`, …). Everything else
asks it. Replaces the hard-coded joins in `cli`, `hooks`, `launcher`, `catalog`, `config`, `files`,
`skills`, `software`, `adopt`, `hardware` and the `tasks/` modules.

### `.github/scopes.toml` (single source of truth)

TOML, not YAML (amendment 1): the Claude hooks, the commit check and CI must read it with the standard
library alone, and Python 3.11 ships `tomllib`.

Per scope: `id`, `kind`, `paths`, `owner`, `gate` (`free`, `spec`, `tdd`), `test_dir`, `docs` (files it
must keep current), `commit_prefix`, `forbid_ext`. The root allowlist is the first path component of
every scope path.
Read by: the generated `.github/CODEOWNERS`, `tests/repo/`, the Claude hooks, the commit-msg check, CI.

### Work order (in `AGENTS.md`, always loaded, kept short)

1. Orient: `git status`, branch, active spec (a SessionStart hook prints them).
2. Route: find the scope in `docs/architecture.md`; its `.claude/rules/<scope>.md` loads on first touch.
3. Check first: `rg` for an existing helper or fact, find the one doc that owns it, find an existing spec.
4. Spec: behaviour or structure change needs an approved spec; data edits in `config/` and `user/` do not.
5. Docs: edit every file the spec's "Docs to update" lists, describing the target behaviour.
6. Tests: write the failing test in the scope's test dir and see it fail.
7. Code: make it pass.
8. Check: run all checks, set the spec `done`, one scope per commit, subject prefixed `scope:`.

### Enforcement

- `.claude/rules/<scope>.md` per scope, with `paths:` frontmatter: what belongs, what to read first,
  which tests to run, which docs to update.
- `.claude/hooks/guard.py`, PreToolUse on Write, Edit, MultiEdit, NotebookEdit. Denies: a new root
  entry not in `scopes.toml`; code or test edits with no approved spec in `.claude/active-spec`
  (gitignored); code edits before a test in the matching test dir has changed; code or test edits
  before every doc the spec lists is modified on the branch. `config/` and `docs/` edits are always
  allowed. `DOTSMITH_GUARD=off` is the owner's override and `AGENTS.md` forbids agents from setting it.
- The hook sees only Claude's edit tools, not `sed -i` through Bash. CI is therefore the real gate:
  `tests/repo/`, a `docs-first` job (a push touching a code scope must touch `docs/` or a spec, or carry
  a `Docs-Impact: none: <reason>` trailer), a commit-msg prefix check, and line caps on `AGENTS.md`
  and `architecture.md`.

### Migration (one shot, docs first)

1. `docs:` this spec, `architecture.md`, `scopes.toml`. Approval point.
2. `repo:` governance tests, run and seen failing.
3. `repo:` pure `git mv` commit, no content edits, so `git log --follow` works.
4. `dotsmith:` `layout.py`, rename `dotkit` → `dotsmith`, subpackages, `install.sh`, `install.ps1` data URL, `pyproject` 0.2.0.
5. `docs:` fix every path and link. Old specs are historical and stay as written.
6. `agents:` `repo:` rules, hooks, CODEOWNERS, commit-msg check, CI jobs.
7. Verify: pytest, ruff, pre-commit, node tests, Pester if available, Docker e2e.

Manual after merge: rerun `~/.dotfiles/install.sh` on each machine (relinks `$HOME`, reinstalls the
`dotsmith` tool); tag `v0.2.0`; yank 0.1.0.

## Acceptance

- [ ] Root contains only entries listed in `scopes.toml`; a test fails on any other.
- [ ] Every top-level folder maps to exactly one scope; every scope has an owner, a `test_dir` and a `commit_prefix`.
- [ ] `.github/CODEOWNERS` equals what `scopes.toml` generates.
- [ ] No `.py` under `config/` or `user/`; no `.ps1` outside `windows/`; no data files under `dotsmith/` except `scripts/`.
- [ ] Every Python test sits in `tests/<scope>/…`; one under `tests/dotsmith/<pkg>/` imports from `dotsmith.<pkg>`.
- [ ] The `dots` task reinstalls the command when its entry point differs from `pyproject.toml`'s.
- [ ] `install.sh` on an existing sparse clone re-applies the runtime folder list before running.
- [ ] `windows/install.ps1 -ListPackages` still lists the same packages (data read from `config/windows/`).
- [ ] An import against the layering direction fails a test; the stdlib-only modules import nothing else.
- [ ] No module outside `host/layout.py` joins a repo path by literal (`"home"`, `"seed"`, `"presets"`, `"config.yaml"`, …).
- [ ] `dotsmith plan` and `apply` give the same results as before on the e2e images; links in `$HOME` point into `config/modules/`.
- [ ] `sparse` checkout of `dotsmith config user` is enough to run `dotsmith plan`.
- [ ] Every doc link and every path named in a doc exists (test).
- [ ] `docs/architecture.md` names every scope in `scopes.toml`, and nothing else.
- [ ] The guard hook denies a code edit with no approved spec, a code edit before its test, and an edit before the spec's docs; it allows `docs/` and `config/` edits. Tested with fixture stdin payloads.
- [ ] The commit-msg check rejects a subject without a known scope prefix.
- [ ] The `docs-first` CI job fails on a code-only push and passes with the trailer.
- [ ] `AGENTS.md` and `architecture.md` stay under their line caps.
- [ ] The PyPI wheel built from the new tree contains `dotsmith/` and runs `dotsmith --help`.

## Out of scope

- Fork compatibility, a compatibility release, or old-path fallbacks.
- Changing behaviour of any task, command or config key.
- Rewriting old specs.
- Multiple owners or teams (a one-line change later).
- Blocking `sed -i` or other Bash edits locally; CI covers it.

## Docs to update

`docs/architecture.md` (new), `docs/README.md` (new index), `docs/contributing.md` (new, from
`TESTING.md` and the developer half of `MANAGING.md`), `docs/usage.md`, `docs/managing.md`,
`docs/features.md`, `docs/cloud.md`, `docs/specs/README.md`, `AGENTS.md`, `README.md`,
`.claude/skills/spec/SKILL.md`, `.claude/skills/add-app/SKILL.md`.

## Amendments (found while building, each changes what is above)

1. **TOML for the scope map** (see above).
2. **A `pkg/` layer.** The real import graph has `config → system` and `apt/dnf/pm → config`, so
   `pm`, `apt`, `dnf` cannot sit in `host/` and above `core/`. They get `pkg/`. `completion` joins
   `core/` (no dependencies; `render` is its neighbour); `output` joins `cli/`; `hooks` and `onboard`
   join `commands/`; `catalog` and `link` join `core/`.
3. **`skills.py` and `sshkey.py` live in `tasks/`** (as `skill_links.py` and `ssh_key.py`): a task and a
   CLI command share them, and `commands/` must not be imported by `tasks/`.
4. **JS tests move to `tests/web/`**, so tests mirror the source for every scope and `.assetsignore`
   no longer needs to hide them.
5. **The `dots` task also reinstalls when the installed command's entry point differs from
   `pyproject.toml`'s**, so a renamed entry point repairs itself.
6. **`install.sh` re-applies the sparse folder list on an existing clone**, so a pulled layout change
   needs no manual `git sparse-checkout`.
7. **Two pre-0011 compatibility paths are removed** because they assumed the old root layout:
   `_migrate_machine_files` (moving `profile.yaml` from beside the repo's config into the machine
   folder) and the legacy fallback in `commands/hooks.py`. A machine old enough to need them runs the
   previous release once first.
8. **`layout` lives in `host/`, not `core/`.** `host/hardware.py` reads the GPU table from the repo, and
   `host/` is the lowest layer, so the module that knows where files are must be at or below it.
9. **`windows/install.ps1` finds data at `config/windows/` and code at `windows/`** through one
   repo-relative lookup, locally or from the raw GitHub URL.
10. **`layout` is the only place a repo path is spelled** (`tests/repo/` parses every module and fails
    on a literal `repo / "x"` join, a `__file__` lookup or a whole-string `config.yaml` outside it).
    Helpers take the repo as an argument, so tests build a throwaway repo with the same functions.
11. **btrfs units' backup suffix** is `.dotsmith-old` and the unit names `dotfiles-btrfs-*` stay as
    installed; the source folder is `config/etc/systemd/system/`.
12. **Tests import shared helpers from the top-level `tests/conftest.py`** (`FIXTURES`, `FACTS`, `write`,
    the `repo` fixture for CLI runs); pytest runs with `--import-mode=importlib` so the governance
    folder's own `conftest.py` does not shadow it.

## Open points to verify while building

- The hooks docs summary says `tool_input.file_path` is absolute for Write, Edit and Read; confirm
  against a real payload before relying on it.
- `.claude/rules/` `paths:` loading is documented for Read, Write and Edit; confirm it also fires on
  the Bash reads the docs mention, or the first-touch routing may miss.
- Whether `git mv` of `desktop/cinnamon/spices/` (many files) keeps rename detection above git's similarity threshold: check with `git log --follow` after step 3.
