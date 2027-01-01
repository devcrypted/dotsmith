# Customize

Two places, never mixed. **Your repo** (`~/.dotfiles`) holds what you want on every machine, and nothing else:
dotsmith itself is in a folder of its own. **`~/.config/dotsmith/`** holds what must stay off git: your git
name and email, this machine's answers and exceptions.

## The short way

```bash
dots search video             # find an app
dots add vlc                  # add it; dots remove vlc takes it out
dots edit ~/.config/ghostty/config.ghostty   # change a file that dotsmith manages
dots adopt ~/.config/htop     # keep a config file you already have
dots plan && dots apply       # look, then change this machine
dots save --push              # check for secrets, commit, back up to your repo
```

## Your repo

| In `~/.dotfiles` | What |
| --- | --- |
| `config.yaml` | Your settings for all your machines. Same keys as [`config/config.yaml`](../config/config.yaml), where each one is explained |
| `modules/<name>/` | Your dotfiles. A file here replaces the shared one at the same path |
| `presets/` | Your own presets |
| `skills/` | Your own skills for AI assistants |

```yaml
# ~/.dotfiles/config.yaml
aliases: {gs: git status}
apps: {zed: null}            # null takes out something shared
shells: {default: zsh}
```

`dots update` gets the newest dotsmith and never touches your repo. `dots init --private` puts a repo that is
only on this machine on GitHub, as a private one.

**Set up before 0.3.2?** Then your repo still holds the whole project, with your files in `user/`. That keeps
working. To leave only your own files in it: `dotsmith update`, then `dotsmith split`.

## One machine only

`dots setup` asks this machine's questions again. For anything else, use
`~/.config/dotsmith/config.local.yaml`. It is merged last, and `null` removes a key:

```yaml
shells: {default: bash}          # keep bash as the login shell
tools: {atuin: null}             # don't install atuin here
updates: auto                    # get a newer dotsmith before each apply (ask | auto | never)
upgrade: false                   # no full system upgrade on the first run
swap: {enabled: false}           # don't create a swap file (or: {size: 8G})
harden: {skip: [firewall]}       # Mint: leave ufw alone
snapshots: {exclude: null}       # don't move folders into btrfs subvolumes
```

Or for one run: `dots apply --skip btrfs,nvidia` or `--only links,mise`.

## Presets

A preset is a ready-made starting profile in `config/presets/<name>.yaml`: the shipped ones are `kamal`
(the owner's own), `minimal-server`, `fullstack-developer`, `ai-engineer` and `devops-engineer`. On
a first run with a terminal the installer lists them next to *Customize*; after you pick one it asks
only what the preset leaves open, then your git name and email, then "Change anything?".

```bash
dots --preset fullstack-developer            # pick one by name
dots --preset ./my-preset.yaml               # or from a file
dots --preset fullstack-developer -y         # no questions at all
dots --preset fullstack-developer --persona node,k8s   # flags win over the preset
dots --preset none                           # leave the preset behind
```

A preset sits between `config.yaml` and your own answers: `config.yaml` < preset < `profile.yaml`
< `config.local.yaml`. `profile.yaml` keeps the preset's name and only the answers that differ
from it, so improving a preset (`git pull`) reaches your machine and your own choices are never
overwritten. Private presets go in `~/.config/dotsmith/presets/`. On Windows:
`windows\install.ps1 -Preset fullstack-developer` (its personas; `-Persona` still wins). To write
or share one, see [docs/managing.md](managing.md#adding-a-preset).

## Personas

A persona is a named toolset in `config.yaml`. Every machine gets the base (shell, git,
editor, terminal tools); personas add what the machine is for, and they combine.

| Persona | Adds |
| --- | --- |
| `node` | Node.js LTS, pnpm, Wrangler, Supabase CLI, Doppler CLI, Claude Code, Docker |
| `python` | Latest Python, uv |
| `k8s` | kubectl, kind, Helm, Terraform, their aliases, Docker |
| `ai` | Claude Code, opencode, Cline, herdr, rtk |
| `azure` | Azure CLI, PowerShell |

Change them later with `dots setup` or `--persona a,b` (`--persona none` for the
base only). Dropping a persona uninstalls its mise tools. To add or edit one, see
[docs/managing.md](managing.md#adding-a-persona).

## App bundles and categories

Apps come in ready-made **bundles**, asked on the first run (`--bundles essentials,creator`):

| Bundle | What |
| --- | --- |
| `essentials` (default) | Browser, passwords, snapshots, VPN, chat and notes |
| `developer` (default) | Editors, terminal, containers and cloud tools |
| `creator` | Image, video and audio editing, screen recording |
| `gaming` | Steam, game launchers, Proton versions, performance tools, Discord |

Every app also has one of nine categories (browsers, development, terminals & editors,
containers & cloud, communication, productivity & notes, media & graphics, system & security, AI),
for browsing on [dot.kamal.sh](https://dot.kamal.sh). Add single apps with `dotsmith add vlc` or
`--add-apps vlc,slack`; leave one out with `--skip-apps`. The list: `apps` in config.yaml.

## GNOME

`gnome:` in config.yaml lists the extensions and themes ([what you get](features.md#gnome)). To show your Claude and
Codex usage in the top bar, add this to your own `config.yaml` and run `dotsmith apply`:

```yaml
gnome:
  optional_extensions:
    - claude-quota@andrearicchi.com
    - codex-usage-indicator@stone.dev
```

Your own look is one entry more, made of any themes this machine has:

```yaml
gnome:
  looks:
    mine:
      about: Yaru with Papirus
      dark: {theme: Yaru-dark, icons: Papirus-Dark, cursor: Bibata-Modern-Ice}
      light: {theme: Yaru, icons: Papirus-Light, cursor: Bibata-Modern-Classic}
```

The usage extensions are third-party, not from Anthropic or OpenAI. They read the login saved by Claude Code or Codex
and ask that company's server for your usage. `gnome: {enabled: false}` or `--no-gnome` turns the whole setup off.

## Omarchy

Omarchy updates often and has commands that copy its own files over yours. So on Omarchy your settings are never in its
files. They are in files of their own, loaded last, so they win:

| To change | Edit | Omarchy's file gets one marked block |
| --- | --- | --- |
| Keys, windows, anything in Hyprland | `dots edit ~/.config/hypr/dotsmith.lua` | `~/.config/hypr/hyprland.lua` |
| Ghostty | `dots edit ~/.config/ghostty/config` | the same file |
| tmux | `dots edit ~/.config/tmux/tmux.conf` | the same file |
| git | `dots edit ~/.config/git/config` | `~/.gitconfig` |
| Neovim | `dots edit ~/.config/nvim/init.lua` | none: `after/plugin/dotsmith.lua` loads by itself |
| lazygit, Starship | `dots edit ~/.config/lazygit/config.yml`, `~/.config/starship.toml` | none: set in the shell |

`dots edit` opens your own copy, not Omarchy's file. Leave colours and themes out of it, so Omarchy's themes keep working.

- **What you change in Omarchy's menus** is kept with `dots save`: it shows each change, asks, and copies it to
  `omarchy/captured/` in your repo. `dots apply` puts it back on a new install. Add files to `omarchy.capture.files`.
- **Your default browser, terminal, editor and AI agent** are kept too, in `omarchy.defaults` in your `omarchy/config.yaml`.
  An app can make itself the default, so `dots save` asks about these, and `-y` leaves them out and says so.
- **After an update** dotsmith puts a missing block back by itself and names packages that are gone. If Omarchy renames or
  drops a file, you are told, and the rest keeps working.
- **A file Omarchy ships is never linked or replaced**, also when a later update starts to ship it.
- **For Omarchy only:** `omarchy/config.yaml` and `omarchy/modules/<name>/` in your repo work like `config.yaml` and
  `modules/`, and win over them there.
- **Less of it:** `omarchy: {overlays: {tmux: null}}` leaves one file alone. `omarchy.modules` lists what only Omarchy gets;
  without `omarchy-hook` nothing runs after an update.

## Large folders and reminders

`dots doctor` lists folders over 5 GB that are in every system snapshot, and offers to keep one out: for this machine or for
all of them. Nothing is deleted. `doctor: {large_gb: 20}` changes the size. Once a week `plan`, `status` or `apply` may end
with a line about what is not saved yet or too large; `reminders: false` stops that.

## Setup links

A setup is one link: open it in a browser to see its tools on the board and change them, or install them with
`curl -fsSL "<link>" | bash` (Windows: `irm "<link>" | iex`). For example:
`https://dot.kamal.sh/?preset=fullstack-developer&bundles=essentials,gaming&apps=+vlc,-zed&set.prompt=builtin`.

| Key | Values |
| --- | --- |
| `preset`, `role`, `harden`, `wm` | a preset name; `desktop`/`server`; `none`/`standard`/`aggressive`; `none`/`sway` |
| `gpu`, `docker`, `heavy` | `0`/`1` (for `gpu` also a GPU type: `nvidia`, `nvidia-legacy`, `amd`, `intel`, `none`) |
| `personas`, `bundles` | names, comma-separated, or `none` |
| `apps` | `+name` adds, `-name` leaves out, on top of the preset's own list, e.g. `apps=+vlc,-zed` |
| `os`, `hybrid`, `arch`, `machine` | the hardware the link was made for; this machine's own wins, and the run says what differed |
| `set.<setting>` | `snapshots.keep.*`, `btrfs.balance`, `swap.enabled`, `swap.size`, `nvidia.flavor`, `nvidia.container_toolkit`, `nvidia.cuda`, `shells.default`, `prompt` |

A link can't set anything else: no user details, sudo, repos, URLs, paths or free text, and any
other character stops it before anything runs. After a link with choices the installer asks only what its page
doesn't show, such as your name and email. Its settings are kept in
`~/.config/dotsmith/profile.yaml`; flags you type still win (`--link QUERY` passes one by hand).
