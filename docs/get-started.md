# Get started

## How it fits together

| Piece | Where | What it holds |
| --- | --- | --- |
| The project | [devcrypted/dotsmith](https://github.com/devcrypted/dotsmith) | The code, and the apps and settings everyone starts from |
| dotsmith | `~/.local/share/dotsmith` | A copy of the project, kept current by `dots update`. You never edit it |
| Your repo | `~/.dotfiles`, and your GitHub account | Only your own settings and files. Shared by all your machines |
| This machine | `~/.config/dotsmith/` | Your git name and email, your answers, this machine's exceptions. Never in git |

## Linux and WSL

As your normal user, not with `sudo`:

```bash
curl -fsSL https://dot.kamal.sh | bash
```

1. It installs git and [uv](https://docs.astral.sh/uv/) if they are missing, then `dotsmith`.
2. It asks **where your own settings are**: 1) in a repo you already have, 2) nowhere yet, make a private one
   on GitHub (this needs the GitHub CLI, `gh`, and `gh auth login`), or 3) only on this machine for now.
3. You pick a [preset](customize.md#presets) or answer a few questions.
4. It lists every change and asks. Nothing is changed before your yes.
5. At the end, open a new terminal. A new login shell or driver needs you to sign out or restart.

Only look, change nothing: `curl -fsSL https://dot.kamal.sh | bash -s -- plan`

Already have uv and git? `uv tool install dotsmith && dotsmith` does the same.

## Omarchy

Install Omarchy, then in its terminal:

```bash
omarchy pkg add github-cli && gh auth login     # only if your own settings are in a private repo
curl -fsSL https://dot.kamal.sh | bash
dotsmith ssh                                    # a new SSH key for this machine
```

Run it from the desktop, not over SSH: Omarchy's default apps can only be set there. What changes:
[features.md](features.md#omarchy).

**Beside Windows:** back up first. In Windows, turn BitLocker off and wait until it has finished. Keep every Windows
partition (there are usually four) and delete only the old Linux ones. In Omarchy's installer choose the free space, not
the whole disk.

## Windows 11

See [windows.md](windows.md).

## Your next machine

Run the same command, choose 1 and paste your repo's URL. For the same answers too, run
`dots save-profile laptop && dots save --push` on the old machine and add `--preset laptop` on the new one.

## Without questions

For servers and scripts, answer with flags. `--yes` also skips the question before applying:

```bash
curl -fsSL https://dot.kamal.sh | bash -s -- --yes --repo https://github.com/you/dotfiles --role server
```

Without `--repo` it uses the project's own repo. A preset can be given too: `--preset minimal-server`.
Without `--yes` and without a terminal it changes nothing and exits with code 2.
