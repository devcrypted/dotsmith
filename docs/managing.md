# Managing the project

For people who change dotsmith itself. To change your own setup, see [customize.md](customize.md).

The rule: what every user should get goes in `config/`, either as a line in `config/config.yaml` (what to
install) or as a file under `config/modules/` (how it is configured). `dots adopt --upstream PATH` brings a
file into the shared modules.

## Where each change goes

| I want to… | Change | Notes |
| --- | --- | --- |
| Install an application only some machines get (GUI apps, heavy tools) | `apps:` in `config.yaml` | See [Adding an application](#adding-an-application). |
| Install tools for one kind of work (a language, a cloud, a stack) | `personas:` in `config.yaml` | See [Adding a persona](#adding-a-persona). |
| Install a system package on every machine | `packages:` in `config.yaml` | The first choice: anything in the distro archive of Ubuntu 24.04, Debian 12 and Fedora. Use `{apt: x, dnf: y}` when the names differ. Removing the line does *not* uninstall. |
| Install a CLI tool on every machine that apt lacks or ships too old | `tools:` in `config.yaml` | Check the [mise registry](https://mise.jdx.dev/registry.html). Removing the line uninstalls it. |
| Update everything | `./install.sh upgrade` | Pulls this repo, applies it, then upgrades apt packages, mise tools, flatpaks and .debs. |
| Repair a broken install | `./install.sh reinstall <name>…` | Names from `apps`, `tools`, a persona's tools, or `packages`. |
| Install from a vendor's apt or dnf repo | `apt_repos:` / `dnf_repos:` in `config.yaml` | Key URL, repo URL and the packages it provides. See the comment in `config.yaml`. |
| Keep a tool's config file | `./install.sh adopt ~/.config/<tool>` | Moves it into `config/modules/<tool>/`, links it back and enables the module. |
| Edit a managed config file | Edit it in place (`~/.config/...`) | It's a symlink into the repo, so the change shows up in `git status`. |
| Add an alias, env var or PATH entry | `aliases:` / `env:` / `path:` in `config.yaml` | Applies to bash, zsh and fish. |
| Add a shell function or setting | `config/modules/shell/.config/shell/common.sh` (bash+zsh), `config/modules/fish/.config/fish/` (fish) | A shell-specific setting goes in `config/modules/<shell>/`. |
| Change the login shell or prompt | `shells.default`, `prompt` in `config.yaml` | |
| Change what this machine is (desktop or server, personas, GPU, Docker, heavy apps) or its git identity | `./install.sh setup` | Rewrites `~/.config/dotsmith/profile.yaml`. |
| Change something on one machine only | `~/.config/dotsmith/config.local.yaml` | Merged over `config.yaml`; `key: null` removes a key. |
| Add a Windows app | `config/windows/packages.json` (every machine) or `config/windows/personas.json` (one kind of work) | Then rerun `windows/install.ps1`; `-Plan` previews. Store-only apps aren't used (a test checks). A package is in one place, never both (a test checks). |
| Keep a Cinnamon desktop change (Linux Mint) | `dotsmith/scripts/mint/cinnamon-capture.sh` | Saves settings into `config/desktop/cinnamon/`; Spices applets and themes go in `cinnamon:` in `config.yaml`. |
| Remove a preinstalled app or harden something | `dotsmith/scripts/mint/harden.sh`, `windows/harden.ps1` | Lists at the top of each script. `./install.sh` (the `harden` task) and `windows/install.ps1` run them again when the script changes. |
| Automate something none of the above covers | A new task in `dotsmith/tasks/` | See [Adding a task](#adding-a-task). |

After any change: `./install.sh plan` to preview, `./install.sh` to apply, then commit.

## The lifecycle of a tool

1. **Try it.** Install by hand, or add it to `tools:` / `packages:` and run
   `./install.sh`.

2. **Configure it** the normal way, wherever the tool keeps its config.

3. **Keep it.**

   ```bash
   ./install.sh adopt ~/.config/<tool>          # or a single file
   ./install.sh adopt ~/.<tool>rc --module <tool>   # outside ~/.config: name the module
   git add config/modules/<tool> config.yaml && git commit -m "Add <tool> config"
   ```

   `adopt` warns when a file looks like it contains credentials. Keep those out
   of git (see [Secrets](#secrets-and-personal-data)).

4. **Change it later** by editing `~/.config/<tool>/...` as usual. You're editing the
   repo copy through the symlink, so commit when happy.

5. **Retire it.** Remove it from `tools:` / `modules:` and run `./install.sh`.
   Its links are removed and its mise install is deleted. Delete `config/modules/<tool>/` and
   commit if you don't want it back.

## What is *not* tracked here, by design

| What | Where it lives | Why |
| --- | --- | --- |
| Secrets: SSH keys, tokens, `~/.config/gh/hosts.yml`, cloud credentials | Only on the machine | Public repo. Re-authenticate on a new machine (`gh auth login`, `az login`, …). |
| Lines tools append to `~/.bashrc`, `~/.zshrc`, `~/.config/fish/config.fish`, `~/.gitconfig` | Only on the machine | These files are deliberately local. If a line matters everywhere, move it into the repo (an `env:`/`path:` entry or `config/modules/<shell>/`). |
| Tool caches and state (`~/.cache`, `~/.local/share`, history files) | Only on the machine | Regenerated automatically. |
| Installer bookkeeping | `~/.config/dotsmith/state/state.json` | Records what this machine has applied. |

## Staying in sync

- `git status` shows edits to managed files, because they're symlinks into the repo.
- `./install.sh status` shows each task as ok or pending on this machine.
  Run it after pulling changes made on another machine.
- `./install.sh --no-once` is the quick routine sync.

## Secrets and personal data

This repo is public, so nothing personal or secret may be committed: no names, emails,
phone numbers, hostnames, public IPs, account or tenant IDs, tokens, keys or passwords.

- Personal values a machine needs (git name and email) are asked by the installer and
  live in `profile.yaml`. Anything else machine-specific goes in `config.local.yaml`.
  Both live in `~/.config/dotsmith/`, and the commit checks refuse them.
- If a tool mixes settings and secrets in one file, adopt only the settings file, or
  keep the secret part in an untracked file the tool can include (many support an
  `include` directive, like `~/.gitconfig` does here).
- Every commit, commit message and push is scanned by gitleaks (default secret rules
  plus the PII rules in `.gitleaks.toml`), a forbidden-files check and your
  `blocked_words`; CI repeats it over the whole history. See
  [docs/features.md](features.md#commit-checks-pre-commit-configyaml).
- Put your own name, employer and client names in `blocked_words` in
  `config.local.yaml`: no pattern can recognise a bare name, that list can.
- On GitHub, keep **Secret scanning** and **Push protection** turned on (Settings →
  Code security). They are free for public repos and catch what a skipped hook misses.
- A secret that was pushed is compromised even after a force-push: rotate it first.

## Adding an application

Add an entry under `apps:` in `config.yaml`, then `./install.sh plan` and commit.

```yaml
apps:
  <name>:                      # a-z, 0-9 and -
    when: [desktop, heavy]     # optional; every condition must hold on the machine
    flatpak: org.example.App   # one or more sources, see below
```

Every app names one of the nine `categories`, and joins a `bundles` entry when it belongs in a
ready-made set (otherwise people add it by name). A config without `bundles` installs every app
that fits the machine.

**`when`** decides which machines get it, from the [machine profile](features.md#machine-profile):

| Condition | Holds when |
| --- | --- |
| `desktop` | the machine is a desktop (use for every GUI app) |
| `server` | the machine is a server |
| `heavy` | the user said yes to heavy apps (big downloads, lots of RAM or disk) |
| `docker` | Docker is installed |
| `gpu` | an NVIDIA GPU is present and the user said yes to it |
| `persona` | a persona selected on the machine lists the app under its `apps` |

No `when` means every machine.

**Sources, in order of preference.** Native packages come first: use the first source in
this table that exists for the app, and check that it exists before adding it. An app
may list several, and all of them are installed (`podman-desktop` pairs `apt: [podman]`
with its flatpak).

| # | Source | Use when | Updated by | Example |
| --- | --- | --- | --- | --- |
| 1 | `apt: [pkg, …]`, `dnf: [pkg, …]`, `pacman: [pkg, …]` | The archive has it, in a usable version (Ubuntu 24.04 *and* Debian 12 for apt; Fedora for dnf) | apt / dnf | `timeshift` |
| 2 | `apt_repo: {key, url, suite, components, packages}`, `dnf_repo: {key, url, packages, gpgcheck, repo_gpgcheck}` | The vendor runs an apt or dnf repo | apt / dnf | `brave`, `doppler`, `claude-code` |
| 3 | `deb: {…}`, `rpm: {package, url: {amd64: …, arm64: …}}` | The vendor offers a stable "latest .deb" (or .rpm) URL | apt when the .deb adds its repo (`vscode`), else `./install.sh upgrade` refetches it (`bitwarden`) | `vscode` |
| 4 | `mise: {tool: version}` | A CLI in the [mise registry](https://mise.jdx.dev/registry.html) | `./install.sh upgrade` | `lazydocker` |
| 5 | `script: {command, url, apt, dnf, only}` | The vendor's own installer is the only native route; it runs unless `command` is on `PATH`. `apt`/`dnf` name the distro package to use instead on releases that have it; `only: [debian]` keeps a one-family script off the other | the app itself | `ghostty`, `zed` |
| 6 | `flatpak: <app id>` | Last resort: none of the above exists. The id is in the [Flathub](https://flathub.org) page URL | `./install.sh upgrade` | `todoist` |

CLI tools every machine gets stay in `packages:` (apt/dnf, preferred) or `tools:` (mise).
Removing an app stops it from being installed on new machines. Only its `mise` tools
are uninstalled; apt packages, flatpaks and debs stay until you remove them by hand.

## Compatibility rules

An app that can't work everywhere says so in `config.yaml`, and the installer and the website
both respect it ([how it works](features.md#hardware-and-compatibility)):

```yaml
apps:
  bitwarden:
    requires: {arch: [amd64]}  # every fact listed must have one of the values
    needs: [docker]            # options switched on with it
    conflicts: [other-app]     # can't be on together
    warns: {ram_gb: 16}        # allowed, with a warning below this
```

Facts: `arch`, `virt`, `gpu`, `hybrid`, `laptop`, `secure_boot`, `family`, `distro`, `role`;
their values and wording are in `dotsmith/core/rules.py` (`LABELS`). Built-in options (Docker,
NVIDIA, CUDA, the container toolkit, hardening, Cinnamon) have theirs under `rules:`. When
adding an app, check which CPU architectures its source publishes (Flathub lists them per
app); x86-64 only means `requires: {arch: [amd64]}`. A new rule case belongs in
`tests/fixtures/rules_cases.json`, which both implementations run.

## Debian family, Fedora and Omarchy

One `config.yaml` serves all. A package is a plain name, or `{apt: x, dnf: y, pacman: z}` when the names
differ (an empty `""` means that family deliberately doesn't need it; leaving one out is
reported at the end of a run). An app needs a source for each family it should reach: the
`apt`/`dnf`, repo and download sources belong to one family each, while `flatpak`, `script`
and `mise` work on both. An app that can't run on one family says so with `only: [debian]` (or
`fedora`); a test fails for an app that has neither a source nor an `only` limit.
On Omarchy an app gets one source: `pacman` (check the name with `pacman -Si`), else `mise`, else `script`. `aur: [pkg]`
is only used when a user allows it, and `omarchy: [command]` is one setup command to run after the install. What
differs only there goes in `config/omarchy/config.yaml`.
`config/seed/<name>/` copies first-run files (Brave's settings) only where none exist, via `seed:` on the app.
Verify vendor URLs before adding them: a repo's signing-key file name can differ per release.

## Adding a preset

A preset is data only: `config/presets/<name>.yaml`, name in lowercase letters, digits and dashes. Copy
`config/presets/_template.yaml`, edit it, and open a pull request (or keep it private in
`~/.config/dotsmith/presets/`). It holds an `about` line, `os`, the install answers under `profile`
(`role`, `personas`, `docker`, `gpu`, `heavy`, `skip_apps`, ...), what Windows uses under
`windows.personas`, and any `config.yaml` key with the same shape (`packages`, `aliases`, ...).
Not allowed, because they are personal or security-sensitive: `user`, `sudo_nopasswd`,
`blocked_words`, `upgrade`, `swap`, `ssh`, `pre_commit`. Tests check every file in `presets/`:
valid keys, existing apps and personas, resolves on every system, no personal data.
After a change run `./install.sh catalog > web/public/catalog.json` and
`./install.sh catalog windows-presets > config/windows/presets.json`; a test fails when they are stale.

## Adding a persona

A persona is data only: an entry under `personas:` in `config.yaml`, no code.

```yaml
personas:
  rust:                          # a-z, 0-9 and -
    about: Rust development (rustup toolchain, cargo tools)   # shown in the question
    docker: false                # true: selecting the persona installs Docker
    packages: [pkg-config]       # apt, first choice
    tools: {rust: latest}        # mise
    apps: [some-app]             # entries in `apps` with `persona` in their `when`
    modules: [cargo]             # config/modules/<module>/ to link
    aliases: {c: cargo}
```

Personas combine, so a tool or app may appear in several (`node` and `ai` both list
`claude-code`), as long as each tool has one version everywhere. A machine selects
personas in its profile: `./install.sh setup` or `--persona rust,node`.

## Adding a task

For setup the config keys can't express (a desktop setting, an installer script, a
service), add a task:

1. Create `dotsmith/tasks/<name>.py` with a `Task` subclass (`dotsmith/tasks/ssh.py` is a
   small example). `plan()` returns the changes still needed and must not modify
   anything. Set `once = True` for one-time setup.
2. Register it in `TASKS` in `dotsmith/tasks/__init__.py` (the order is the run order).
3. Add a config key in `dotsmith/core/config.py` if it needs one, and document it in
   `config.yaml`.
4. Add a row to [docs/features.md](features.md). A test fails until you do.
5. Run the tests (see [Development](#development)).

## Releasing

`dotsmith` is on PyPI as a thin launcher (spec 0018): the wheel holds only `dotsmith/`, and the first
run clones this repo to `~/.local/share/dotsmith` (partial and sparse: only the folders in `RUNTIME` in
[`dotsmith/host/sparse.py`](../dotsmith/host/sparse.py), never `web/`, `tests/` or `docs/`). The user's own
files are in a separate repo, `~/.dotfiles` (spec 0024). A new
folder a user needs goes into `RUNTIME` and into a scope with `runtime = true` in
[`.github/scopes.toml`](../.github/scopes.toml) (a test keeps the two equal); `install.sh` then checks
it out on every machine.

**One release for everything.** `version` in `pyproject.toml` is the one version of the package, the
website, both installers and the docs. To release:

1. Raise `version`, run `uv lock`, and add a `## X.Y.Z` entry to [`CHANGELOG.md`](../CHANGELOG.md), in the
   same pull request as the change. CI fails when something users get changed and the version did not
   (`tools/release.py`).
2. Merge to `main`. [`deploy.yaml`](../.github/workflows/deploy.yaml) runs every check, then publishes to PyPI,
   tags the commit, deploys [dot.kamal.sh](https://dot.kamal.sh), checks that the live site serves this
   version (`tools/live_check.py`), and makes the GitHub release from the changelog entry.

Did a step fail? Fix the cause and choose *Re-run failed jobs*: what is done is not done again. A published
version can't be replaced, so a mistake in one is fixed in the next.

One-time setup, by the owner:

1. **PyPI:** the project's *Publishing* settings → a trusted publisher: owner `devcrypted`, repository
   `dotsmith`, workflow `deploy.yaml`, environment `pypi`. No token is stored.
2. **Cloudflare:** create an API token from the *Edit Cloudflare Workers* template, limited to the account
   and zone of `kamal.sh`. In the GitHub repo's *Settings* → *Secrets and variables* → *Actions*, save it as
   the secret `CLOUDFLARE_API_TOKEN`, and the account's ID as the variable `CLOUDFLARE_ACCOUNT_ID`.
3. **Optional:** to approve each release by hand, add yourself as a required reviewer in *Settings* →
   *Environments* → `pypi`.

## Development

Changes follow three rules, spelled out for AI agents in [AGENTS.md](../AGENTS.md):

- **Spec first.** Anything beyond a data edit starts as a short spec in `specs/`
  (template: [docs/specs/README.md](specs/README.md)), agreed before code is written.
- **Test first.** Write the failing test, then the code that passes it.
- **Data apart from logic, each fact once.** What to install lives in `config.yaml`;
  `dotsmith/` only knows how. Nothing is stated in two places.

```bash
python3 -m pytest                                        # unit tests (pytest, PyYAML, Click)
ruff check . && ruff format --check .
docker build -f tests/e2e/Dockerfile -t dotfiles-e2e . && docker run --rm dotfiles-e2e
```

The end-to-end test installs into a fresh container, checks that a second run makes
zero changes, then edits the config and checks that only those changes are applied.
CI runs it on Ubuntu 24.04 and 26.04, Debian 12 and 13 and Fedora 42 and 43. Build it with `--build-arg BASE=fedora:43` to try Fedora locally.
The test's `git reset` step discards uncommitted changes inside the image, so commit (or copy a committed clone) first.
