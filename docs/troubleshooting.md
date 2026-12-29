# Troubleshooting

Something failed? Fix what the message names and run the same command again: finished work is kept, and it
carries on from there. `dots doctor` checks your repo and setup; `dots apply -v` shows every command.

| What you see | What to do |
| --- | --- |
| `… is not supported` | The system is too old or has no apt or dnf. Nothing was changed. |
| `sudo is not installed` | Run the command it names as root (`su -c '…'`), then run the installer again. |
| `could not download …` | Check the network. Behind a proxy: `export https_proxy=http://proxy:port` first. |
| `dotsmith: command not found` | Open a new terminal, or run `~/.local/bin/dotsmith`. |
| `… is from an older version and holds work that is saved nowhere else` | Commit and push what it lists, or move it away, and run it again. |
| `… exists but is not a dotsmith checkout` | Something else is in `~/.dotfiles`. Move it, or set `DOTFILES_DIR` to another folder. |
| `… has an older layout` | That repo is from before dotsmith. Choose the project's repo or a new private copy, then copy your changes into `user/`. |
| `git clone failed` | For a private repo: `gh auth login`, or an [SSH key](usage.md#ssh-keys). |
| `nothing was changed: rerun with --yes` | There is no terminal to ask on. Add `--yes` if you want the changes. |
| `local edits outside user/` from `dots update` | Move them into your own layer with `dots edit <path>`. |
| An app is listed as `# skipped` | It can't run on this machine; the line says why. |
| Windows: nothing starts after the restart | Open Ubuntu and run `curl -fsSL https://dot.kamal.sh \| bash`. |

## Undo

- Files it replaced are in `~/.config/dotsmith/backups/`.
- An older clone is kept as `~/.dotfiles.old-<date>`. Delete it when you no longer need it.
- Take out one app or tool: `dots remove <name>`.
- Leave a part alone on this machine: [customize.md](customize.md#one-machine-only).

Still stuck? [Open an issue](https://github.com/devcrypted/dotsmith/issues) with the output and your system's name.
