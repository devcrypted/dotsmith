# Get started

## How it fits together

| Piece | Where | What it holds |
| --- | --- | --- |
| The project | [devcrypted/dotsmith](https://github.com/devcrypted/dotsmith) | The code, and the apps and settings everyone starts from |
| Your repo | `~/.dotfiles`, and your GitHub account | The project plus your own changes, in `user/`. Shared by all your machines |
| This machine | `~/.config/dotsmith/` | Your git name and email, your answers, this machine's exceptions. Never in git |

## Linux and WSL

As your normal user, not with `sudo`:

```bash
curl -fsSL https://dot.kamal.sh | bash
```

1. It installs git and [uv](https://docs.astral.sh/uv/) if they are missing, then `dotsmith`.
2. It asks **which repo to use**. Without one of your own, choose 2 for a private copy on GitHub
   (this needs the GitHub CLI, `gh`, and `gh auth login`), or 3 to try the project's own repo first.
3. You pick a [preset](customize.md#presets) or answer a few questions.
4. It lists every change and asks. Nothing is changed before your yes.
5. At the end, open a new terminal. A new login shell or driver needs you to sign out or restart.

Only look, change nothing: `curl -fsSL https://dot.kamal.sh | bash -s -- plan`

Already have uv and git? `uv tool install dotsmith && dotsmith` does the same.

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
