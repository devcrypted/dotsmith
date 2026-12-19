# 0019: Your own repo, and a small local folder

Status: draft

## Why

`dotsmith` from PyPI (spec 0018) clones the *project's* repo on a new machine, and nothing remembers
which repo a machine belongs to. A product has to send each user to their own fork (or help them make
one), and each of a user's machines may use a different one. Also, files dotsmith owns are spread over
`~/.config/dotfiles/` and `~/.dotfiles/` with no rule about what goes where.

## Decisions

- **Two places, never mixed:** the fork (git) holds everything that can be shared between machines; the
  local folder holds only what must not be in git. (owner)
- Fork clone: stays **`~/.dotfiles`** (what you edit; `user/` is yours). (owner, after the rule above)
- Local folder: **`~/.config/dotsmith/`** (Windows `%ProgramData%\dotsmith\`), renamed from
  `~/.config/dotfiles/`. It is kept to the bare minimum: personal data and machine-only choices. (owner)
- First run with no repo **asks** which repo to use; never a silent clone of upstream. (owner)
- With no fork yet it **offers to create one** with `gh` (private, after login), never without a yes. (owner)
- Existing machines are **moved automatically** on first run. (owner)

## Behaviour

- **In the fork** (shared, versioned): `config.yaml`, `user/` (aliases, apps, `modules/`, `presets/`),
  everything a second machine needs. Nothing personal.
- **In `~/.config/dotsmith/`** (this machine only, never git): `profile.yaml` (name, email, answers),
  `config.local.yaml` (overrides), `source.yaml` (`url:` of this machine's fork; no secrets), `state/`,
  `backups/`. `$DOTSMITH_HOME` overrides the folder (replaces `DOTFILES_MACHINE_DIR`); `$DOTFILES_DIR`
  points at a fork elsewhere. The clone is never inside the local folder.
- Finding the fork, in order: `$DOTFILES_DIR`, the running checkout, `source.yaml`'s `path`, `~/.dotfiles`.
- No fork, on a terminal: "Which dotfiles repo should this machine use?": paste a URL (your fork or a
  private repo; sparse clone as in spec 0018); create my own private copy on GitHub (needs `gh`
  logged in; then clone it); or use the project's own repo read-only (says that `user/` can't be
  pushed). The answer is saved to `source.yaml`, so this machine doesn't ask again.
- No terminal: exit 2 naming `--repo URL` (with `--yes` to clone); never a silent upstream clone.
- Private repos: git's own credentials; on an access failure the message names `gh auth login` and
  `dotsmith ssh`. `git` or `gh` missing: the message names the package; nothing is installed unasked.
- **Replicating your answers:** `dotsmith save-profile NAME` writes this machine's non-personal answers
  (role, personas, docker, gpu, heavy, wm, skipped apps) as `user/presets/NAME.yaml` in the fork, with
  no name, email or other personal field (the preset rules already forbid them). A rebuilt or new
  machine runs `--preset NAME` and is asked only for its git name and email. It refuses to overwrite an
  existing preset without `--force`.
- Migration, once, printing what moved: `~/.config/dotfiles/` to `~/.config/dotsmith/`. The clone
  does not move. Never overwrites; a conflict is reported and nothing moves. Windows likewise.
- `install.sh` writes `source.yaml` too. Pick another repo with `--repo` or by editing `source.yaml`.

## Acceptance

- [ ] `machine_dir()` is `~/.config/dotsmith` (honours `$DOTSMITH_HOME`); no code or doc names `~/.config/dotfiles` except the migration.
- [ ] The local folder never contains the clone, and a test lists what dotsmith may write there (profile, local config, source, state, backups) and fails on anything else.
- [ ] A new machine with a terminal is asked which repo; each of the three answers works (tests with a local repo and a fake `gh`); the URL is saved and not asked again.
- [ ] No terminal and no `--repo`: exit 2, nothing cloned. Only `https://`, `git@host:` and `file://` URLs (as in 0018).
- [ ] "Create my own copy" asks first, uses `gh repo create --private`, and stops with a clear message if `gh` is missing or logged out.
- [ ] A private-repo access failure names `gh auth login` and `dotsmith ssh`.
- [ ] Migration moves profile, local config and state, is idempotent, never overwrites; the second run does nothing.
- [ ] `save-profile NAME` writes a preset with no personal field, refuses to overwrite without `--force`, and `--preset NAME` on a clean machine reproduces the same plan, asking only name and email.
- [ ] Two machines with different `source.yaml` use different repos.
- [ ] A second machine needs only the fork and the onboarding questions (e2e: delete the local folder, rerun, same plan).
- [ ] `install.sh`, e2e (Ubuntu, Debian, Fedora), `windows/` scripts and Pester tests use the new folder.
- [ ] README, USAGE, MANAGING, AGENTS and the `dotsmith` skill state the fork-versus-local rule.

## Out of scope

A hosted catalogue of forks; non-GitHub forges' `create` (any git URL still works to clone);
syncing `profile.yaml` between machines (it's per machine on purpose).
