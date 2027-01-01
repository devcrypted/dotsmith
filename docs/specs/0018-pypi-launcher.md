# 0018: `dotsmith` on PyPI, as a thin launcher

Status: done

## Why

The owner wants `dotsmith` installable from PyPI (`uv tool install dotsmith`), first to try it on
Fedora. Today the product is the repo: the code finds `config.yaml`, `home/`, `presets/` next to
`dotkit/` (`REPO = parent of dotkit`), and spec 0011 makes `~/.dotfiles` the user's own fork. A wheel
holds only `dotkit/` (checked: 58 files, no data), so a plain upload would install a command that
finds nothing to apply.

## Decisions

- **Thin launcher** (asked): the wheel is the command; the repo stays the single source of truth.
  No bundled data, no change to the fork model or the `user/` layer.
- **Clone only what a user needs** (the owner left the how to us): `git clone --filter=blob:none
  --sparse`, then `git sparse-checkout set <folders>`. Nothing is ever deleted: `web/`, `tests/`,
  `specs/`, `windows/` and `.github/` are simply not checked out, so a user's own files can't be hit by
  a clean-up. Checked against the real repo: full history (121 commits), those folders absent, a 0.9 MB
  tree instead of 1.8 MB (the repo is small; the gain is a clean tree, not speed). Not `--depth 1`:
  `dotsmith update` merges upstream and needs the shared history. `user/` must always be in the
  checkout (git refuses to track a file outside it; found while testing).
- **The wheel stays a stdlib launcher** around today's argparse CLI. No Typer: argcomplete already
  gives completion, and a rewrite of the 700-line CLI would add dependencies for no user-visible gain.
  (Since spec 0037 the CLI is on Click.)
- **Publishing** (asked): Trusted Publishing from GitHub Actions on a `vX.Y.Z` tag, straight to
  PyPI after a manual approval (the owner dropped a TestPyPI stage). No token anywhere. The owner registers the project once.
- **Version** (asked): `version` in `pyproject.toml`; the workflow refuses a tag that differs.
  First release 0.1.0.
- Name `dotsmith` is free on PyPI (404 on the lookup). No author name or email in the metadata
  (public repo, spec rule 1); license MIT, already in `LICENSE`.

## Behaviour

- **Packaged mode** is when `REPO / "config.yaml"` is missing (a wheel install). A checkout or the
  editable install from the `dots` task behaves exactly as today.
- **Finding the repo**, in order: `$DOTFILES_DIR`, `~/.dotfiles` (what `install.sh` uses).
  If it holds a `config.yaml`, the launcher re-runs the command with that repo's code first on
  `PYTHONPATH` (`python -m dotkit <same arguments>`, via `os.execve`), so the data and the code are
  always the same version. Exit codes are those of the re-run.
- **No repo yet**: on a terminal the launcher says "No dotfiles at ~/.dotfiles. Clone
  <url> there?" `[Y/n]`, then runs `git clone --filter=blob:none --sparse -- <url> <dir>`, checks out
  the folders in `runtime-paths.txt` and re-runs as above. It follows the newest `main`, as
  `install.sh` does; `--ref NAME` pins a tag or branch. With no terminal it exits 2 and prints the
  one-line command; `--yes` clones without asking. Without `git` it says so (exit 2).
- **`runtime-paths.txt`** (repo root, one folder per line, the one place that says what a user
  needs): `dotkit home seed presets skills etc data desktop scripts user`. The launcher checks out
  `dotkit` first, reads the file, then sets the full list; `dotsmith update` sets it again after
  every merge, so a folder added upstream later arrives without a new launcher. `user/` is always
  included. Existing full clones are left as they are.
- **The URL** comes from `$DOTFILES_REPO`, else the package metadata (`[project.urls] Source` in
  `pyproject.toml`: one new fact, which `install.sh`'s default must equal; a test checks it).
  Only `https://` and `git@host:` URLs are accepted.
- **After the first `apply`** the `dots` task installs the editable command (`uv tool install
  --editable ~/.dotfiles`) over the PyPI one; the name is the same, nothing to undo.
- **Release workflow** `.github/workflows/deploy.yaml`, on tags `v*`: `build` (checks the tag equals
  the `pyproject.toml` version, `uv build`, lists the wheel and sdist, uploads them), then `pypi`
  (environment `pypi`, required reviewer = the approval).
  `id-token: write` only in the two publish jobs; actions pinned to commit SHAs like `ci.yml`.
- **Metadata**: `readme`, `license`, `classifiers`, `[project.urls]` Source/Issues; the page's text
  is `README.md`. `requires-python >=3.11` already covers Debian 12 through Fedora 43.
- **Switch off**: nothing is forced; the launcher only acts when the wheel is what runs.

## Acceptance

- [x] Packaged mode is detected by the missing `config.yaml` and only then; a checkout and the editable install are unchanged.
- [x] Repo order `$DOTFILES_DIR`, then `~/.dotfiles`; a found repo is re-run with its own code and the arguments and exit code pass through (test with a fake repo and `execve`).
- [x] No repo: asks on a terminal, clones on yes, exits 2 with the command on no terminal, clones silently with `--yes`; missing `git` is a clear exit 2.
- [x] The clone uses `--filter=blob:none --sparse` (never `--depth`), checks out `dotkit` then the folders in `runtime-paths.txt`, and a folder added to the file is checked out by the next `dotsmith update`.
- [x] `runtime-paths.txt` always lists `user/` and the folders the code reads at runtime, and never `web`, `tests`, `specs`, `windows` or `.github` (a test scans the code for `REPO /` paths and checks both ways).
- [x] A commit in `user/` and an upstream merge both work in a sparse clone (test with a local bare repo).
- [x] The clone URL is `$DOTFILES_REPO`, else the metadata Source; other schemes are refused; `install.sh`'s default equals `[project.urls] Source`.
- [x] The wheel and sdist contain `dotkit/`, the license and the readme, and no personal data (a test lists them).
- [x] `deploy.yaml`: tag must match the version, publish jobs use environments and `id-token: write` only there, no secrets referenced, every action SHA-pinned.
- [x] e2e (Ubuntu, Debian, Fedora): build the wheel, `uv tool install` it with no `~/.dotfiles`, point `DOTFILES_REPO` at a local copy of the repo, and `dotsmith plan --yes` clones it (sparse: no `web/` or `tests/` afterwards) and plans.
- [x] `MANAGING.md` has the release steps and the owner's one-time setup (the trusted publisher on pypi.org, the `pypi` GitHub environment); `README.md`/`USAGE.md` show `uv tool install dotsmith`.

## Out of scope

A self-contained wheel (bundled data, a `user/` layer outside the repo), a Typer rewrite of the CLI, slimming existing full clones, publishing from a machine
by hand, Windows packaging, automatic version bumps and changelogs, package signing beyond what
the publish action does by default. The first real upload and the pypi.org registration are the
owner's steps; nothing is published by building this.

## Docs to update

`MANAGING.md` (releasing), `README.md` (one install line), `USAGE.md` (install and first run).
