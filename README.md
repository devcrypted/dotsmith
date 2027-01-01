# dotsmith

Set up a new computer with one command: apps, tools, shell, dotfiles and settings, all from your own
Git repo. It shows every change first, asks, and is safe to run again.

## Install

**Linux or WSL** (Debian 12+, Ubuntu 24.04+, Linux Mint 22+, Fedora 42+, Omarchy 4+), as your normal user:

```bash
curl -fsSL https://dot.kamal.sh | bash
```

**Windows 11**, in PowerShell:

```powershell
irm https://dot.kamal.sh | iex
```

It installs what it needs, asks which repo is yours (or makes a private copy for you), shows the plan and
waits for your yes. Prefer to choose in the browser first? [dot.kamal.sh](https://dot.kamal.sh)

## Everyday use

```bash
dots plan                  # what would change
dots apply                 # change it
dots add vlc               # add an app to your setup
dots edit ~/.config/...    # change a config file
dots save --push           # back your changes up to your repo
dots update                # get the newest dotsmith
dots --version             # which one you have
```

Since 0.3.4 dotsmith tells you when a newer version is out. On an older one, run `dotsmith update` once.

## Learn more

[Get started](https://github.com/devcrypted/dotsmith/blob/main/docs/get-started.md) ·
[Customize](https://github.com/devcrypted/dotsmith/blob/main/docs/customize.md) ·
[Commands](https://github.com/devcrypted/dotsmith/blob/main/docs/usage.md) ·
[Windows](https://github.com/devcrypted/dotsmith/blob/main/docs/windows.md) ·
[Troubleshooting](https://github.com/devcrypted/dotsmith/blob/main/docs/troubleshooting.md) ·
[What's new](https://github.com/devcrypted/dotsmith/blob/main/CHANGELOG.md)

[MIT License](https://github.com/devcrypted/dotsmith/blob/main/LICENSE)
