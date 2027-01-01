# Features

`./install.sh` runs these tasks top to bottom, for the machine described by
`config.yaml` plus this machine's profile (see [Machine profile](#machine-profile)). Each one checks the system first and
changes only what differs from `config.yaml`, so reruns are cheap and safe.
**One-time** tasks are recorded after they succeed and are skipped on later runs.
They run again when their config section changes or with `--rerun <task>`.

| Task | Kind | What it does |
| --- | --- | --- |
| `swap` | always | Creates a swap file at `/swapfile` (size from RAM, or `swap.size`), turns it on and adds it to `/etc/fstab`, but only on a machine with no swap at all. Skipped in containers and on WSL. `swap: {enabled: false}` turns it off. |
| `btrfs` | always | Only when `/` is btrfs (not in containers or on WSL). Gives each `snapshots.exclude` folder (Docker, containerd, Podman, VM images, Flatpak, `/var/cache`, `/var/log`, `/var/tmp`) its own top-level subvolume, e.g. `@var-lib-docker`, mounted from `/etc/fstab`. Snapshots never include other subvolumes, so these stay out of every snapshot. Existing data is moved in with a reflink copy (instant, no extra space; files marked no-copy-on-write, such as journald's, are copied) while the listed services are stopped, and a failed move puts the folder back. A folder that doesn't exist yet gets an empty subvolume, so software installed later lands outside snapshots. With `btrfs.balance: true` it installs a monthly balance timer (`config/etc/systemd/system/`) and runs one balance when more than half of the data chunk space (and at least 10 GiB) is empty, which gives allocated but unused space back. See [spec 0008](specs/0008-snapshots-and-disk-space.md). |
| `upgrade` | one-time | A full system upgrade (`apt full-upgrade`, `dnf upgrade` or `omarchy update`) on a fresh machine (`upgrade: true`), and again on every `./install.sh upgrade`. |
| `debloat` | always, Omarchy | Removes what Omarchy preinstalls and `omarchy.remove` lists by name: packages and web apps. Each goes once, so one you add later stays, and your own are never touched. Web apps from Omarchy's Google service are kept. |
| `packages` | always | Installs `packages` plus what other enabled tasks need (shells, zsh plugins, …) in one apt or dnf run. A package named per family (`{apt: fd-find, dnf: fd}`) is installed under the name its family uses. Never uninstalls. |
| `repos` | always | Adds each `apt_repos` entry (Debian family: its own signed-by keyring) or `dnf_repos` entry (Fedora: a `.repo` file in `/etc/yum.repos.d/`) and installs its packages. Repos removed from config are removed (packages stay). |
| `links` | always | Symlinks every file in `config/modules/<module>/` to the same path in `$HOME`. Whatever was there is moved to `~/.config/dotsmith/backups/<run>/` with the same folder structure. Links for removed files or disabled modules are pruned, as are old GNU Stow links into the repo. |
| `captured` | always, Omarchy | Puts back what `dots save` kept of Omarchy's menus (`omarchy.capture`): keys, input, look, bar, hooks, theme and font. Never over a newer change of yours; asks when both changed, and for `monitors.lua` on another machine. |
| `overlays` | always, Omarchy | Adds one marked block to an Omarchy file (`~/.config/hypr/hyprland.lua`, `ghostty/config`, `tmux/tmux.conf`) and to `~/.gitconfig` that loads your own file. Nothing else in the file changes, a missing file is never created, and a block that an update removed comes back. [How it works](customize.md#omarchy). |
| `shellenv` | always | Renders `aliases`, `env`, `path` and `mask` into `~/.config/dotsmith/shell/` for bash/zsh (`alias`) and fish (`abbr`). |
| `shells` | always | Installs `shells.install`, adds a small managed block to `~/.bashrc` / `~/.zshrc` that loads `config/modules/<shell>/`, and sets the login shell to `shells.default`. Fish needs no block, because it loads `conf.d/` by itself. |
| `git` | always | Writes the name and email from this machine's `profile.yaml` to the machine-local `~/.gitconfig`. Shared settings are in `~/.config/git/config`. |
| `hooks` | always | Installs this repo's [pre-commit](https://pre-commit.com) checks (see below) so every clone checks commits. `pre_commit: false` turns it off. |
| `mise` | always | Installs [mise](https://mise.jdx.dev) and syncs global `tools` (runtimes and CLIs, matching your CPU architecture). Tools removed from config are uninstalled. |
| `dots` | always | Installs the `dots` command from this repo with `uv tool install --editable`, so it always runs the repo's current code (uv comes from `tools`). Reinstalled when it was installed from another clone. `dots_command: false` turns it off. Commands: [docs/usage.md](usage.md#the-dots-command). |
| `fonts` | always | Installs each Nerd Font in `fonts` to `~/.local/share/fonts`. Skipped on WSL and on servers. |
| `apps` | always | Installs the `apps` this machine's profile selects that come as a flatpak (Flathub, system-wide), a `.deb` or `.rpm` download or an install script. Their `apt`/`dnf`, `apt_repo`/`dnf_repo` and `mise` parts are installed by `packages`, `repos` and `mise`. An app with no source for this machine's family is skipped and listed in the run summary. One app failing is reported at the end and doesn't stop the run. |
| `keep` | always, Omarchy | Marks the packages your config installs as wanted, so that Omarchy's update does not remove them as leftovers. |
| `defaults` | always, Omarchy | Sets Omarchy's default AI agent, browser, terminal and editor from `omarchy.defaults`. Each value is set once, so a later choice in Omarchy's menu stays; `dots save` asks whether to keep it for new installs. Needs the desktop session. |
| `snapshots` | one-time | Sets up whichever snapshot tool `apps` installed: Timeshift on the Debian family, Snapper (+ Btrfs Assistant on desktops) on Fedora, whose default subvolume names Timeshift's btrfs mode can't use. `snapshots.keep` (default: 2 weekly, 1 monthly) becomes Timeshift's schedule and counts, or Snapper's timeline limits with its timeline and cleanup timers on. `snapshots.exclude` goes into Timeshift's exclude list, which only rsync mode (ext4) uses; on btrfs the `btrfs` task keeps those folders out. With no Timeshift config yet it writes one for the root device. Runs again when `snapshots` changes or a snapshot tool gets installed. |
| `seeds` | always | Copies each file in `config/seed/<name>/` (named in `seeds`, or by an app's `seed`) to the same path in `$HOME` only where nothing exists yet, for apps that rewrite their own settings such as Brave. An existing file is never touched. |
| `cinnamon` | one-time | Only on a Linux Mint Cinnamon desktop whose profile said yes to the saved desktop look. Downloads the `cinnamon.applets` and `cinnamon.themes` from [Cinnamon Spices](https://cinnamon-spices.linuxmint.com), installs `cinnamon.packages`, copies the saved applet settings in `config/desktop/cinnamon/spices/` and loads `config/desktop/cinnamon/dconf.ini` (panels, themes, shortcuts, gestures, Nemo). Runs again when either changes; `dotsmith/scripts/mint/cinnamon-capture.sh` saves the current desktop into the repo. |
| `gnome` | one-time | On a desktop with GNOME Shell (not WSL) whose profile says yes. Installs the `gnome.extensions` from [extensions.gnome.org](https://extensions.gnome.org) in the version made for this GNOME (one without such a version is skipped with a note), and applies `config/desktop/gnome/dconf.ini`: [dock, shortcuts, defaults](#gnome). Only settings you never changed are set; your extensions and shortcuts stay. The themes in `gnome.themes` that your distribution packages are installed by `packages`. Runs again when this data changes. |
| `themes` | always | On the same machines as `gnome`: gets the theme sources in `gnome.sources` from GitHub, each at a fixed commit, builds them in a temporary folder and installs them in `~/.local/share/themes` and `icons`, for [`dotsmith look`](#looks) and Tweaks. It never switches your theme. A source that fails is noted and tried again on the next run. |
| `sway` | every run | Only on a desktop whose profile says `wm: sway` (not WSL). Asks the `packages` task for the `sway.packages` in `config.yaml` (sway, waybar, wofi, swaylock, swayidle, mako, grim, slurp, brightnessctl, playerctl, cliphist, pavucontrol, mate-polkit for password prompts, the wlr and gtk portals for screen sharing and file pickers); the config in `config/modules/sway/` (sway with Super as the modifier, waybar, wofi, mako, swaylock, a wallpaper, all in Catppuccin Mocha) is linked by `links`. Your own settings go in `~/.config/sway/config.d/`, which is read last. Sway installs beside the current desktop: pick its session at the login screen. Change nothing itself, so a second run plans nothing. |
| `docker` | always | Installs Docker Engine (with buildx and compose) from download.docker.com (apt or dnf repo; on Fedora it also enables the service) unless a `docker` CLI already exists. Podman's `podman-docker` wrapper doesn't count: the plan shows it replaced, and it is removed before Docker installs (the two conflict). If the existing Docker lacks buildx, installs the matching package. Adds you to the `docker` group. Never in a container (see [Hardware](#hardware-and-compatibility)). |
| `nvidia` | one-time | When the profile says yes to the GPU and the machine has an NVIDIA GPU (not WSL or a container): installs the driver its generation can load. `nvidia.flavor: auto` (default) takes the open driver for GTX 16/RTX and newer and the proprietary 580 branch for GTX 10 and older (`nvidia.legacy`); older GPUs get none, with a note. Through `ubuntu-drivers` on Ubuntu/Mint, the CUDA repo on Debian, RPM Fusion's akmods on Fedora. With Secure Boot on, the module-signing key is prepared and queued with `mokutil`, and the next boot asks to enroll it. Hybrid laptops get `switcheroo-control` and PRIME on-demand, so the built-in GPU drives the display. Also installs `nvidia-container-toolkit` registered with Docker when Docker is installed. |
| `cuda` | always | Same conditions, WSL included, with `nvidia.cuda: true`: installs `cuda-toolkit` from NVIDIA's apt or dnf repo for this release and puts `/usr/local/cuda/bin` on `PATH`. Skipped when any working `nvcc` exists, however it was installed. An interrupted install is finished from the packages already downloaded instead of starting over, and every install is checked by running `nvcc --version`. When NVIDIA has no toolkit for the release yet, it says so and looks again once a week. |
| `skill` | always | When the profile says yes (`ai_skill`, asked once when an AI tool is found) links the dotsmith skill (`skills/`) and the user's own (`skills/` in their repo) into every AI tool found (`ai_tools` in config.yaml: `~/.agents/skills`, `~/.claude/skills`, `~/.gemini/config/skills`). Only its own links are ever changed; `skill: {skip: [...]}` leaves tools out. Also adds one marked line to the assistants' global instructions (`ai_instructions`) that says dotsmith manages this machine. [docs/usage.md](usage.md#ai-assistants). |
| `ssh` | one-time | Only generates `~/.ssh/<ssh.key_name>` (default `id_ed25519`) when `ssh.key_source` is `generate` and no key exists; with `ask` (the default) or `existing` it creates nothing and points at `dotsmith ssh`. A key that exists is never touched. Installs the OpenSSH client either way. [docs/usage.md](usage.md#ssh-keys). |
| `sudo` | always | Off by default. `sudo_nopasswd: true` (set it per machine in `config.local.yaml`) adds a `visudo`-validated `/etc/sudoers.d/90-dotfiles`; switching it back to `false` removes it. |
| `harden` | one-time | Linux Mint only, when the profile's `harden` answer is `standard` or `aggressive`: runs [`dotsmith/scripts/mint/harden.sh`](../dotsmith/scripts/mint/harden.sh). It purges unused preinstalled apps (never one apt would take Mint or Cinnamon down with) and crash reporters, stops network discovery services, hardens sshd, turns on ufw, applies kernel/network sysctl hardening, turns off core dumps, enables automatic updates and cleans caches and logs. `harden.skip` in `config.yaml` leaves sections alone. Runs again when the answer, the skip list or the script changes. |

## Omarchy

On Omarchy, `config/omarchy/config.yaml` is merged over `config.yaml`; `omarchy/config.yaml` in your own repo works the same way.
Omarchy keeps its theme, bar, drivers, snapshots, fonts and updates, so these tasks are off: `swap`, `snapshots`,
`cinnamon`, `gnome`, `themes`, `sway`, `harden`, `nvidia`, `cuda`, `repos`, `fonts` (`skip_tasks`). The shell is bash.

- **Apps** come from Omarchy's and Arch's own packages. One that only the AUR or Flathub has is skipped, and the summary
  names it. Allow it with `omarchy: {sources: {zoom: aur}}`, as Todoist
  already is. WhatsApp is Omarchy's own web app.
- **Docker** works without `sudo`, as on the other systems: you join the `docker` group, so anything you run can become root.
  `docker: {sudoless: false}` leaves it as Omarchy ships it.
- **Snapshots:** Docker, Podman, VM disks, Ollama's models and `/var/tmp` are kept out of Omarchy's snapshots.

## Machine profile

The first `./install.sh` (or `plan`) on a machine detects its hardware (RAM, CPUs,
NVIDIA GPU, desktop session) and asks up to seven questions, then your git name and
email (defaults: what git already uses on the machine). The answers go into
`~/.config/dotsmith/profile.yaml` (never in git), so they're asked only once, and nothing personal is ever
in the public `config.yaml`:

| Question | Default | Effect |
| --- | --- | --- |
| Desktop or server? | desktop when a desktop session or display manager exists (not WSL) | A server gets no `when: [desktop]` apps and no fonts. |
| App bundles? | `essentials`, `developer` | The apps of each chosen bundle ([list](customize.md#app-bundles-and-categories)), plus `--add-apps`, minus `--skip-apps`. |
| Personas? | none | Adds each selected persona's packages, mise tools, apps, modules and aliases ([list](customize.md#personas)). A persona that needs Docker installs it, so that question is skipped. |
| NVIDIA driver and CUDA? | yes; not asked without an NVIDIA GPU | `nvidia`, `cuda` and `when: [gpu]` apps. |
| Docker? | yes on a desktop with 4 GB+ RAM, no on a server | `docker` and `when: [docker]` apps. |
| Heavy apps? | yes on a desktop with 8 GB+ RAM, no on a server | `when: [heavy]` apps. |
| Debloat and harden? | `standard`; only asked on Linux Mint (elsewhere `none`) | `standard`, `aggressive` or `none` for the `harden` task. |
| Apply the saved Cinnamon desktop? | yes; only asked on a Linux Mint Cinnamon desktop (elsewhere no) | The `cinnamon` task. No leaves the desktop exactly as it is. |
| Set up GNOME (dock, shortcuts, themes)? | yes; only asked on a GNOME desktop (elsewhere no) | The `gnome` task. No leaves the desktop exactly as it is. |
| Set up a tiling window manager? | `none`; only asked on a desktop (elsewhere `none`) | `sway` for the `sway` task; `none` sets nothing up. |
| Give your AI assistants the dotsmith skill? | yes; only asked when an AI tool is found (`--ai-skill` / `--no-ai-skill`) | The `skill` task ([AI assistants](usage.md#ai-assistants)). |

A preset (`--preset NAME`, see [docs/customize.md](customize.md#presets)) answers some of these in advance; those are
not asked again, and `profile.yaml` keeps `preset:` plus only the answers that differ from it.

After a [setup link](customize.md#setup-links) with choices, everything its page showed is settled too: role, personas,
bundles, NVIDIA driver, Docker, heavy apps and window manager. What the link leaves out takes the default above.

`./install.sh setup` asks again with the saved answers as defaults. When a newer version of
this repo adds a question, the next run asks only that one and keeps the other answers. Flags answer
without asking and are saved too: `--role desktop|server`, `--persona node,k8s` (`none` clears), `--gpu`/`--no-gpu`,
`--docker`/`--no-docker`, `--heavy`/`--no-heavy`, `--skip-apps jan,zed` (leave those `apps` out; not a question, `none` clears), `--harden none|standard|aggressive`, `--cinnamon`/`--no-cinnamon`, `--gnome`/`--no-gnome`, `--wm none|sway`, and `-y` to take the detected
defaults for anything not given. Without a terminal (CI, cloud-init) the detected
defaults are used and saved. `config.yaml` can still veto: `docker.enabled: false` or
`nvidia.enabled: false` wins over a profile that says yes.

## Hardware and compatibility

Every run detects the machine first, without root: CPU (x86-64 or ARM64), physical, VM,
WSL or container, the GPU and its generation, laptop or not, two GPUs (hybrid), Secure Boot
and RAM. NVIDIA generations come from `config/data/nvidia-gpus.json`, generated from NVIDIA's own
`supported-gpus.json` by `tools/nvidia-gpu-table.py`. `./install.sh hardware` prints all
of it, with a website link pre-filled with this hardware.

Apps, personas and built-in options (`rules:` in `config.yaml`) can say what they
**require** (facts), **need** (options switched on with them), **conflict** with, and
**warn** about (RAM below a minimum). What doesn't fit the machine is skipped before
anything changes, and the run summary says why, e.g. `skipped bitwarden: Needs a 64-bit
Intel/AMD CPU (x86-64) (this machine: an ARM64 CPU)`. The website disables the same
options with the same words: both run `tests/fixtures/rules_cases.json`. How to write rules:
[docs/managing.md](managing.md#compatibility-rules).

## Shell features (bash, zsh, fish)

All three shells are set up the same way, with no framework:

- **Prompt.** [Starship](https://starship.rs) by default. Set `prompt: builtin` for a
  dependency-free prompt with the path, git branch (with a dirty marker in bash/zsh) and a
  `❯` that turns red after a failed command. `user@host` only shows over SSH.
- **Aliases and env** come from `config.yaml` (`abbr` in fish).
- **Better defaults:** `ls`/`ll`/`la`/`lt` via eza and `cat` via bat when installed,
  `fd`/`bat` mapped to Debian's `fdfind`/`batcat`, and human-readable `df`/`du`/`free`.
- **Functions:** `mkcd DIR`, `up [N]`, `mask CMD…`, and `extract FILE…` for any
  common archive format.
- **Navigation and history:** zoxide (`z`), fzf (Ctrl+T, Alt+C), atuin (Ctrl+R, searchable
  history; Up/Down stay prefix search), typing a directory
  name to cd into it, Up/Down searching history by what you've typed, a large shared
  history, and Ctrl+Backspace to delete a word.
- **zsh extras:** autosuggestions, syntax highlighting, case-insensitive menu completion.

## Commit checks (`.pre-commit-config.yaml`)

Three git hooks guard this repo, so a secret has to get past all of them to reach GitHub:

| Hook | Runs | Checks |
| --- | --- | --- |
| `pre-commit` | on `git commit`, over the staged files | Everything listed below. Formatters rewrite the file, so you only re-stage. |
| `commit-msg` | on `git commit`, over the message | Secrets, personal data and blocked words. |
| `pre-push` | on `git push`, over every commit being pushed | Secrets and personal data. Catches commits made with `--no-verify` or before the hooks were installed, while they are still only on your machine. |

CI runs the same hooks with the same pinned versions, then scans the whole history.
Hooks can be skipped on a laptop, so also keep GitHub's **Secret scanning** and **Push
protection** on (Settings → Code security): that check cannot be bypassed locally.

- **Secrets:** [gitleaks](https://github.com/gitleaks/gitleaks) with its full default rule
  set, plus `detect-private-key`, and a list of file names that are never allowed
  (`config.local.yaml`, `profile.yaml`, `.env`, `id_*`, `*.pem`/`*.key`, `hosts.yml`,
  `credentials`, …).
- **Personal data:** gitleaks rules in `.gitleaks.toml` for email addresses (only
  placeholders are allowed), public IP addresses, UUIDs (cloud tenant/subscription IDs),
  home directory paths that name a real user, phone numbers and card numbers.
- **Blocked words:** anything in `blocked_words` (set it in `config.local.yaml`, e.g. an
  employer's or client's name) may never appear in a committed file.
- **Quality:** ruff (lint + format), shellcheck, shfmt, fish_indent, `zsh -n`,
  markdownlint (rumdl), YAML/JSON/TOML validity, whitespace and line-ending fixes, large-file guard,
  and the unit tests.

ruff, shfmt, fish_indent, rumdl and the whitespace fixers fix what they find and stop
the commit once; stage the result and commit again. `pre-commit run --all-files` runs
everything by hand.

## Design notes

- **Shows progress.** A slow step gets a live line under it after a second: elapsed time,
  the latest output and, where the step reports it (apt downloads and installs, file
  downloads), a percentage bar. It's drawn only on a terminal; `-v` streams the full output.
- **Runs as you, not root.** `sudo` is used only for commands that need it, and the
  password is asked at most once per run. A run with nothing to change never prompts.
- **Rc files stay machine-local.** `~/.bashrc`, `~/.zshrc`, `~/.config/fish/config.fish`
  and `~/.gitconfig` are not symlinked, so installers that append to them (nvm, gh,
  cloud CLIs, …) never change this repo.
- **Bookkeeping** lives in `~/.config/dotsmith/state/state.json`. It records which
  one-time tasks ran, which links, tools and repos the installer created, and
  nothing else.
- **Supported:** Debian 12+, Ubuntu 24.04+ and derivatives (Linux Mint, Pop!_OS, WSL Ubuntu).
  Windows setup is separate, in [`windows/`](../windows/install.ps1).

## Snapshots and disk space

Timeshift (Debian family) or Snapper (Fedora) keeps 2 weekly and 1 monthly snapshot by
default (`snapshots.keep`). On a btrfs root, the folders that churn the most (Docker
images, Flatpak, package caches, logs, VM disks) live in their own subvolumes, so
snapshots stay small. A monthly balance gives back space btrfs keeps allocated in
half-empty chunks. `dots plan` lists each folder it will move; take a snapshot
afterwards, because older snapshots still hold the old data until they expire or are
deleted. Settings and per-machine switches: `snapshots` and `btrfs` in `config.yaml`.

## GNOME

On a GNOME desktop the `gnome` task adds a Mac-like dock that hides when a window needs the space, tray icons,
clipboard history and a search bar. **Log out and in once: GNOME starts new extensions only then.** The shortcuts:

| Keys | Opens |
| --- | --- |
| Super+E | Files |
| Super+Enter, Ctrl+Alt+T | Ghostty |
| Super+B | Brave |
| Super+V | Clipboard history (notifications stay on Super+M). It also keeps passwords you copy; clear them there |
| Super+I | Settings |
| Super+R | Run a command |
| Ctrl+Shift+Esc | System Monitor, the task manager |
| Super+Shift+S | Screenshot |
| Super+D | Show the desktop |
| Ctrl+Super+Left, Right | The desktop beside this one |
| Alt+Tab | Switch windows, not apps (Super+Tab switches apps) |

GNOME itself has: Super+L locks, Super+Left and Right put a window on half the screen, Super+Up maximises,
Super+P picks the screen, Super+. opens emoji, Alt+F4 closes, Super+1 to 9 open the dock's apps.

**Super** alone opens a search bar in the middle of the screen, like Spotlight on a Mac. Type to find apps, open
windows, files and settings, or to calculate; Enter opens the first result. Super again or Esc closes it (with text in it, Esc clears that first). Super+W
shows all windows (the overview), and Super closes them. Files are found by name once GNOME has indexed your home
folder; a path such as `~/Doc` works at once. A search that starts with `?` goes to DuckDuckGo. The bar needs GNOME 48, 50 or 51;
elsewhere Super opens GNOME's own search.

## Sway

**Super+/** lists every shortcut; type to search it. The list is read from the Sway config, so it is always right. To put
your own key in it, write what it does on the line above, in any `.conf` file in `~/.config/sway/config.d/`:

```text
#: Open my notes
bindsym $mod+o exec xdg-open ~/notes
```

It also sets window buttons, centred new windows, the weekday, battery percentage, tap to click, folders first in
file dialogs, Papirus icons and the Bibata cursor. A setting you changed yourself, or a shortcut you already use,
is left alone.

| Extension | For |
| --- | --- |
| Dash to Dock | The dock |
| Launchpad Search | The search bar |
| Super key opens search | Ours: opens that bar with Super alone |
| Blur my Shell | Blur behind the top bar, dock and overview; not behind menus or apps, to stay light |
| Tiling Shell | Snap a window to an edge or a zone, as in Windows 11 |
| Vitals | Processor and memory in the top bar, read every 5 seconds |
| Just Perfection | Switches to show or hide parts of GNOME |
| AppIndicator, Clipboard Indicator, User Themes | Tray icons, clipboard history, shell themes |

Turn any of them off in the Extensions app; dotsmith leaves it off.

### Looks

A look is a set of matching app, shell, icon and cursor themes:

```bash
dotsmith look                 # list them and pick one
dotsmith look nord            # switch; --light or --dark picks the side
dotsmith look original        # back to what you had before the first look
```

| Style | Look |
| --- | --- |
| macOS | `whitesur` |
| Windows 11 | `fluent` |
| Material, rounded | `orchis` |
| Black, white and grey | `graphite` |
| The popular colour schemes | `catppuccin`, `nord`, `dracula`, `gruvbox`, `everforest` |

All of them together take about 300 MB of disk space. To mix parts yourself, open GNOME Tweaks → *Appearance*: all of these are listed there, with Yaru, Arc, adw-gtk3,
Papirus, Breeze and Bibata where your distribution packages them.

Newer apps such as Files and Settings follow a look through `~/.config/gtk-4.0`. GNOME doesn't support that officially,
so after a big GNOME update one may look odd until its theme catches up; `dotsmith look original` undoes it. Restart an
open app to see its new look. Flatpak apps keep their own.

**Claude and Codex usage in the top bar** is off by default; turn it on [in your config](customize.md#gnome).

## Linux Mint (Cinnamon)

On a desktop running Linux Mint with Cinnamon, the setup asks whether to apply the
saved desktop look. If yes, the `cinnamon` task brings over the desktop itself: panel layout and applets, themes, icons, cursor, shortcuts,
gestures and Nemo settings (see `cinnamon:` in `config.yaml`). Other distros and
desktops, and servers, skip it. After changing the desktop through System Settings:

```bash
dotsmith/scripts/mint/cinnamon-capture.sh   # saves it into config/desktop/cinnamon/; review with git diff
```

On Mint, `dots apply` also debloats and hardens the machine (the `harden` task) at
the level its profile chose: `standard`, `aggressive` or `none`. It removes
preinstalled apps you don't use (never anything that would take Mint or Cinnamon with
it), purges crash reporters, turns on the firewall, applies kernel and network sysctl
hardening, hardens sshd, and cleans caches, old configs and logs. `dots plan`
lists every change first; take a Timeshift snapshot before the first run. Change the
level with `dots setup`, or skip sections everywhere with `harden.skip` in
`config.yaml`. The script also works on its own: `dotsmith/scripts/mint/harden.sh --help`.
