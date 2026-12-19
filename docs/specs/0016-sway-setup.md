# 0016: Sway tiling window manager setup

Status: done

## Why

The owner will use sway (a Wayland tiling window manager). Today a desktop machine gets the
Cinnamon look (spec for the `cinnamon` task) but nothing for sway: no packages, no config, no
way to say "this machine runs sway".

## Decisions

- Targets: Debian family (Ubuntu, Debian, Mint) and Fedora. Sway is installed beside any
  existing desktop; the user picks the sway session at the login screen. (Asked.)
- Switch: a profile question and flag (`--wm none|sway`, default `none`) plus `sway.enabled`
  in `config.yaml` / `config.local.yaml`. Off by default; nothing is forced. (Asked.)
- Contents: sway, waybar (bar), wofi (launcher), swaylock + swayidle (lock, idle), mako
  (notifications), grim + slurp (screenshots), wl-clipboard, brightnessctl, playerctl,
  cliphist. (Asked.)
- Keys: sway's stock bindings with Super as the modifier, plus screenshot, lock, volume and
  brightness keys. (Asked.)
- Terminal is Ghostty, browser Brave (existing owner choices); the config launches them.

## Behaviour

- **Data** (`config.yaml`, one `sway:` section): `enabled`, the package list (`{apt, dnf}`
  where names differ), the terminal and launcher commands used by the config.
- **Files**: `home/sway/` holds `sway/config`, `waybar/config` + `style.css`, `wofi/`,
  `mako/config`; the `links` task symlinks them into `~/.config/`. Existing files are backed
  up as for every other module, never overwritten silently.
- **Task `sway`** (`dotkit/tasks/sway.py`, after `packages`): runs only when `sway.enabled`
  is true on a desktop profile, not WSL, not cloud. Installs the packages through `ctx.pm`.
  `plan()` changes nothing; a second run changes nothing.
- **Profile**: new `Profile` field `wm` (`none` default), question in `onboard.py`, flag in
  `cli.py`, row in `FEATURES.md#machine-profile`. `wm: sway` resolves `sway.enabled: true`;
  `config.local.yaml` can still turn it off.
- **Elsewhere**: a server, WSL, cloud or `wm: none` machine plans no sway change. On a Mint
  machine with Cinnamon, both can coexist; sway never touches Cinnamon settings.
- **Website/Windows**: the wizard's Use step gets a "Sway window manager" toggle on Linux
  only (via `catalog.json`); the Windows installer ignores it.

## Acceptance

- [x] `wm` defaults to `none`; `--wm sway` and the onboarding answer set it; invalid values are rejected.
- [x] `wm: sway` resolves `sway.enabled`; a `config.local.yaml` override can disable it.
- [x] The task is skipped (no plan) for `none`, servers, WSL and cloud; planned for a desktop with `sway`.
- [x] The plan lists the packages not installed, for both apt and dnf names; a second run plans nothing.
- [x] `home/sway/` files are linked into `~/.config/` with backup; the sway config parses (`sway -C` when available, else a syntax-shaped test).
- [x] No package name or command for sway appears in `dotkit/` (data in `config.yaml` only).
- [x] The link/website carries `wm`; `catalog.json` is regenerated and a test checks it is not stale.
- [x] `FEATURES.md` has the task row and the profile row (the existing test passes).

## Out of scope

Replacing Cinnamon, a display manager, login-screen theming, GTK/cursor theming and wallpapers,
other tiling managers (i3, Hyprland), NVIDIA-on-Wayland tuning.

## Docs to update

`FEATURES.md` (task + profile rows), `USAGE.md` (`--wm`), `MANAGING.md` if the task list is named, `web/README.md`.
