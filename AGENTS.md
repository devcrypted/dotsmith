# AGENTS.md

Instructions for AI agents (Claude Code, opencode, Cline, …) working in this repo. `CLAUDE.md`
imports this file; edit here only. Keep it under 120 lines: it is loaded into every session.

Dotfiles for Debian-family (Mint, Ubuntu, Debian, WSL) and Fedora machines plus a Windows installer.
`./install.sh` bootstraps Python and runs `dotsmith/`, which makes the machine match
`config/config.yaml`. Every run is idempotent: it plans, applies only what differs, and a second
run changes nothing.

## Order of work (every change, in this order)

1. **Orient.** Read `docs/architecture.md` (the map: scopes, layers, owners). Then `git status`,
   the branch, and `.claude/active-spec` (one line: the spec this work belongs to). A session hook prints them.
2. **Route.** Find the scope of every file you will touch in `.github/scopes.toml`. Its
   `.claude/rules/<scope>.md` loads when you open its files; follow it.
3. **Check.** Before adding anything, search for what exists: `rg -n "def " dotsmith/`, the docs index
   `docs/README.md`, `docs/specs/`. Reuse the helper, link the one doc that owns the fact.
4. **Spec.** A change beyond a data edit gets `docs/specs/NNNN-<slug>.md` through the `spec` skill:
   ask the owner multiple-choice questions, write it, get it approved, write its name into
   `.claude/active-spec`. No code before approval.
5. **Docs.** Edit every file the spec lists under *Docs to update* first, written as if the work
   is finished. Docs first, work second.
6. **Tests.** Write the failing test in the scope's test folder, run it, see it fail.
7. **Code.** Write the code that passes it. Never weaken or delete a test to get green.
8. **Verify.** Run the checks below, raise `version` in `pyproject.toml` with a `CHANGELOG.md` entry when
   users get the change (merging releases it everywhere), set the spec `Status: done`, commit one scope per commit with
   the prefix `scope:` (`dotsmith: …`, `config: …`).

Enforced, not advisory: the `PreToolUse` hook `.claude/hooks/guard.py` refuses an edit in a `spec`
or `tdd` scope that skips steps 4 to 6; the `commit-msg` hook rejects a wrong prefix or a commit
spanning scopes; CI (`tools/docs_first.py`) repeats both on every push.
A commit trailer waives one check, with a reason: `Docs-Impact: none - <why>`,
`Tests-Impact: none - <why>`, `Scopes: all - <why>` (a mechanical move). Only a person sets
`DOTSMITH_GUARD=off` to turn the edit hook off; an agent never does.

## Rules (in priority order)

R1. **Public repo: no personal data, no secrets.** Never write a name, email, phone, hostname,
   public IP, account/tenant ID, token, key or password into any tracked file, commit message or
   test. Personal values are asked by the installer and live only in `~/.config/dotsmith/`
   (`profile.yaml`, `config.local.yaml`; Windows: `%ProgramData%\dotsmith\`), never in the repo.
   Use `example.com` and `Ada Lovelace` in tests and docs. Don't read or print `profile.yaml` or
   `config.local.yaml`. Never bypass the commit checks (`--no-verify`); fix the finding or
   allowlist a real false positive in `.gitleaks.toml`.
R2. **Spec first**, for anything beyond a data edit (R5). See step 4.
R3. **Test first (TDD).** Every behaviour change has a test that failed before the code.
R4. **Data apart from logic; each fact once (DRY).** What to install or configure is data in
   `config/config.yaml`. `dotsmith/` holds logic only: no package names, URLs or versions for user
   software in Python. A repo path is written only in `dotsmith/host/layout.py`; everything else asks it.
R5. **Data edits need no spec:** an app, tool, package, persona, alias, module, preset or config
   file. Add software with the `add-app` skill.
R6. **Nothing is forced on a machine.** Every behaviour is switchable per machine in the profile or
   `config.local.yaml`.

## Where things live

One top-level folder per purpose; the full table with owners, gates and commit prefixes is in
[docs/architecture.md](docs/architecture.md).

| Path | What |
| --- | --- |
| `dotsmith/` | The Python CLI, in layers `host ← core ← pkg ← tasks ← commands ← cli` (a package imports only from its left). `tasks/` is one file per task; run order in `tasks/__init__.py`; `plan()` must not change anything. |
| `config/` | All data: `config.yaml` (every key commented), `modules/` (symlinked into `$HOME`), `seed/` (copied if absent), `presets/`, `skills/`, `windows/` data, `etc/`, `desktop/`, `data/`. |
| `user/` | The user's own layer. On a machine it is a link to their repo, `~/.dotfiles` (spec 0024): `config.yaml`, `modules/`, `presets/`. Upstream ships nothing there (CI checks). |
| `windows/`, `web/`, `tools/` | PowerShell installer code, the Cloudflare Worker and install page, maintenance scripts. |
| `tests/` | Mirrors the source: `tests/dotsmith/<package>/`, `windows/`, `web/`, `config/`, `repo/` (governance), `e2e/`. |
| `docs/` | Index: `docs/README.md`. For users: `get-started.md`, `customize.md`, `usage.md` (commands), `windows.md`, `troubleshooting.md`, `features.md` (one row per task; a test checks it), `cloud.md`. For us: `architecture.md`, `managing.md` (where each change goes, releasing), `contributing.md`, `specs/`. |
| `.claude/`, `.github/` | Rules, hooks, skills for agents; CI, `scopes.toml`, generated `CODEOWNERS`. |
| `~/.config/dotsmith/` | The one local folder, never in git: `profile.yaml`, `config.local.yaml`, `source.yaml`, `presets/`, `state/`, `backups/`, `shell/`. The user's repo (`~/.dotfiles`) is never inside it. |

## Where a change goes

- **Install software:** `config/config.yaml` only. Source order: `apt`/`dnf` → `apt_repo`/`dnf_repo` →
  `deb`/`rpm` → `mise` → `script` → `flatpak` (last resort). Details: the `add-app` skill. Every
  machine: `packages` (`{apt: x, dnf: y}` when names differ) or `tools` (mise). One kind of work: a
  `personas` entry. Some machines: `apps` with `when`. GUI apps always `when: [desktop]`.
- **New profile question:** field in `Profile` (`dotsmith/core/config.py`), `resolve()`, the question in
  `dotsmith/commands/onboard.py`, a flag in `dotsmith/cli/main.py`, the table in
  [docs/features.md](docs/features.md#machine-profile).
- **New task:** [docs/managing.md](docs/managing.md#adding-a-task), plus its `docs/features.md` row.
- **A new folder or root file:** `.github/scopes.toml` and `docs/architecture.md` first.
- Apps the owner doesn't want: kitty (Ghostty is the terminal), Firefox, Thunderbird, Chrome (Brave is the browser).

## Checks (all must pass before a commit)

```bash
uv run --with pytest --with pyyaml --with argcomplete python -m pytest -q   # or python3 -m pytest -q
ruff check . && ruff format --check .
node --test tests/web/*.test.mjs
pre-commit run --all-files   # everything CI runs, incl. secrets/PII scans and, with pwsh, PSScriptAnalyzer and Pester
```

## Working cheaply

- Search (`rg -n`, a path or glob) before reading; read only the lines needed. Skip
  `config/desktop/cinnamon/spices/` and `windows/harden.ps1` unless the task is about them.
- Run one test file while iterating (`python3 -m pytest -q tests/dotsmith/core/test_config.py`), the
  full suite once at the end. Pipe long output through `tail`.
- Keep replies short: what changed, what was checked, what's left.
