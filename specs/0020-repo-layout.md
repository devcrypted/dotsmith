# 0020: Repo layout by scope, enforced

Status: draft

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
- Every scope is owned by the repository owner now; teams are a one-line change in `scopes.yaml` later.
- One shot, no compatibility release: the owner reruns `install.sh` once per machine.

## Behaviour

### Layout (one scope per top-level folder)

| Path | Scope | Holds |
| --- | --- | --- |
| `dotsmith/` | code | Linux CLI and engine (was `dotkit/`): `cli/`, `commands/`, `core/`, `host/`, `tasks/`, `scripts/` |
| `windows/` | code | PowerShell only: `install.ps1`, `harden.ps1`, `ssh.ps1` |
| `web/` | code | `worker.js`, `wrangler.toml`, `public/`, JS tests beside their file's scope |
| `config/` | data | Everything installed or placed: `config.yaml`, `cloud.yaml`, `presets/`, `modules/` (was `home/`), `seed/`, `etc/`, `desktop/`, `skills/`, `data/`, `windows/` (JSON data, `home/`) |
| `user/` | data | The owner's layer, same shape as `config/` |
| `tests/` | quality | Mirrors the source tree; `tests/repo/` holds governance tests |
| `docs/` | knowledge | `architecture.md`, `usage.md`, `managing.md`, `features.md`, `cloud.md`, `contributing.md`, `specs/` |
| `tools/` | ops | Maintainer-only generators (`nvidia-gpu-table.py`) |
| `.claude/` `.github/` | agents / repo | Rules, hooks, skills; CI, CODEOWNERS, `scopes.yaml` |

Root keeps only what tools require there: `AGENTS.md`, `CLAUDE.md`, `README.md`, `LICENSE`,
`install.sh`, `pyproject.toml`, `uv.lock`, and tool dotfiles. `runtime-paths.txt` is deleted; a
sparse checkout is `dotsmith config user`.

Rules of the layout: data only in `config/` and `user/`; code only in `dotsmith/`, `windows/`, `web/`;
the test for `X/a/b.py` lives in `tests/X/a/`; no `.py` in `config/`, no `.ps1` outside `windows/`.
Python layering is `host` ← `core` ← `tasks` ← `commands` ← `cli`, and an import against that
direction is a failure. `launcher`, `paths`, `sparse`, `layout` import only the standard library.

### `core/layout.py`

The only module that writes a repo path (`config/config.yaml`, `config/modules`, …). Everything else
asks it. Replaces the hard-coded joins in `cli`, `hooks`, `launcher`, `catalog`, `config`, `files`,
`skills`, `software`, `adopt`, `hardware` and the `tasks/` modules.

### `.github/scopes.yaml` (single source of truth)

Per scope: `paths`, `kind`, `owner`, `test_dir`, `docs` (files it must keep current), `commit_prefix`.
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
  entry not in `scopes.yaml`; code or test edits with no approved spec in `.claude/active-spec`
  (gitignored); code edits before a test in the matching test dir has changed; code or test edits
  before every doc the spec lists is modified on the branch. `config/` and `docs/` edits are always
  allowed. `DOTSMITH_GUARD=off` is the owner's override and `AGENTS.md` forbids agents from setting it.
- The hook sees only Claude's edit tools, not `sed -i` through Bash. CI is therefore the real gate:
  `tests/repo/`, a `docs-first` job (a push touching a code scope must touch `docs/` or a spec, or carry
  a `Docs-Impact: none: <reason>` trailer), a commit-msg prefix check, and line caps on `AGENTS.md`
  and `architecture.md`.

### Migration (one shot, docs first)

1. `docs:` this spec, `architecture.md`, `scopes.yaml`. Approval point.
2. `repo:` governance tests, run and seen failing.
3. `repo:` pure `git mv` commit, no content edits, so `git log --follow` works.
4. `dotsmith:` `layout.py`, rename `dotkit` → `dotsmith`, subpackages, `install.sh`, `install.ps1` data URL, `pyproject` 0.2.0.
5. `docs:` fix every path and link. Old specs are historical and stay as written.
6. `agents:` `repo:` rules, hooks, CODEOWNERS, commit-msg check, CI jobs.
7. Verify: pytest, ruff, pre-commit, node tests, Pester if available, Docker e2e.

Manual after merge: rerun `~/.dotfiles/install.sh` on each machine (relinks `$HOME`, reinstalls the
`dotsmith` tool); tag `v0.2.0`; yank 0.1.0.

## Acceptance

- [ ] Root contains only entries listed in `scopes.yaml`; a test fails on any other.
- [ ] Every top-level folder maps to exactly one scope; every scope has an owner, a `test_dir` and a `commit_prefix`.
- [ ] `.github/CODEOWNERS` equals what `scopes.yaml` generates.
- [ ] No `.py` under `config/` or `user/`; no `.ps1` outside `windows/`; no data files under `dotsmith/` except `scripts/`.
- [ ] Every `tests/test_*.py` sits in the directory mirroring the source it tests.
- [ ] An import against the layering direction fails a test; the stdlib-only modules import nothing else.
- [ ] No module outside `core/layout.py` joins a repo path by literal (`"home"`, `"seed"`, `"presets"`, `"config.yaml"`, …).
- [ ] `dotsmith plan` and `apply` give the same results as before on the e2e images; links in `$HOME` point into `config/modules/`.
- [ ] `sparse` checkout of `dotsmith config user` is enough to run `dotsmith plan`.
- [ ] Every doc link and every path named in a doc exists (test).
- [ ] `docs/architecture.md` names every scope in `scopes.yaml`, and nothing else.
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

`docs/architecture.md` (new), `docs/README.md` (new index), `AGENTS.md`, `README.md`, `usage.md`,
`managing.md`, `features.md`, `cloud.md`, `contributing.md` (from `TESTING.md` and the developer part
of `MANAGING.md`), `.claude/skills/spec/SKILL.md`, `.claude/skills/add-app/SKILL.md`,
`docs/specs/README.md` (new path and template).

## Open points to verify while building

- The hooks docs summary says `tool_input.file_path` is absolute for Write, Edit and Read; confirm
  against a real payload before relying on it.
- `.claude/rules/` `paths:` loading is documented for Read, Write and Edit; confirm it also fires on
  the Bash reads the docs mention, or the first-touch routing may miss.
- Whether `git mv` of `desktop/cinnamon/spices/` (many files) keeps rename detection above git's similarity threshold: check with `git log --follow` after step 3.
