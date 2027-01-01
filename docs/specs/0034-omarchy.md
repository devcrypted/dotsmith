# 0034: Omarchy

Status: done

## Why

The owner moves their PC from Fedora to Omarchy. One dotsmith run after the install must give the same setup, and Mint,
Ubuntu, Debian, Fedora and Windows must stay exactly as they are.

## Decisions (the owner's)

- Omarchy only, not plain Arch. The CLI detects it; the website offers it as a system of its own.
- bash only. Omarchy keeps its theme, bar, drivers, snapshots and updates.
- Package source order: pacman (with Omarchy's own repo), then AUR, only for apps that name it.
- The web apps and packages Omarchy preinstalls are removed once, by name, so the user's own are never touched.
  WhatsApp and web apps from Omarchy's Google service stay. (Omarchy 4.6.3 preinstalls no terminal app its own removal finds.)
- Defaults: Claude Code, Brave, Ghostty, VS Code. Docker works without sudo, as on the other systems; a switch turns that off.
- Todoist comes from the AUR. WhatsApp is Omarchy's own web app, so Whatsie is left out, and so is Jan.
- One branch and one pull request for specs 0034 to 0036.

## Behaviour

- Omarchy is `ID=omarchy` in os-release, or an Arch system with `/usr/share/omarchy`. Other Arch systems are refused.
- `config/omarchy/config.yaml` is a layer over `config.yaml`, read only on Omarchy: what differs there, and the `omarchy:`
  section. The user's own `omarchy/config.yaml` in their repo is the same for them.
- Packages take `pacman:` beside `apt:` and `dnf:`. Apps also take `aur: [names]` and `omarchy: [command]`, one Omarchy
  setup command that runs once after the app's packages are installed.
- An app gets one source on Omarchy: `pacman`, else what `omarchy.sources` names for it (`aur` or `flatpak`), else `mise`,
  else `script`. An app that only the AUR or Flathub has is skipped and the summary says how to allow it.
- Packages install with `pacman -S --needed`, never `-Sy`. `upgrade` is `omarchy update -y`.
- `skip_tasks` (new, for every system) names tasks that don't run. On Omarchy: swap, snapshots, cinnamon, gnome, themes, sway, harden, nvidia,
  cuda, repos, fonts.
- New tasks, only on Omarchy: `debloat` (`omarchy.remove`; each item goes once, so what is added later stays), `keep` (marks what
  the config installs as wanted, so that Omarchy's orphan clean-up leaves it), `defaults` (`omarchy.defaults`; each value
  is set once, so a later choice in Omarchy's menu stays).
- Docker is never installed by us there, and the user joins the `docker` group unless `docker: {sudoless: false}`.
- Btrfs: Docker, containerd, Podman, VM disks, Ollama's models, Flatpak and `/var/tmp` leave the root snapshots.
  `/var/log` and the package cache already have subvolumes, so `/var/cache` and `/var/log` are not moved.
- On every other system nothing changes: no new task runs and no plan differs.

## Acceptance

- [x] Omarchy is detected; plain Arch is refused with a clear message, by the CLI and by `install.sh`.
- [x] No "Fedora, else Debian" branch sends Omarchy down the Debian path.
- [x] Every app without a source for Omarchy is reported.
- [x] Web apps are removed once; one added later survives every later run.
- [x] A default chosen later in Omarchy's menu survives `apply`.
- [x] The second `apply` on a fresh VM changes nothing.
- [x] The website offers Omarchy and hides what does not apply.

## Out of scope

Plain Arch, fish and zsh on Omarchy, and Typer.

## Docs to update

- `docs/features.md`, `docs/architecture.md`, `docs/get-started.md`, `docs/managing.md`
- `README.md`, `CHANGELOG.md`, `web/README.md`
