# Troubleshooting

Something failed? Fix what the message names and run the same command again: finished work is kept, and it
carries on from there. `dots doctor` checks your repo and setup; `dots apply -v` shows every command.

| What you see | What to do |
| --- | --- |
| `… is not supported` | The system is too old or has no apt or dnf. Nothing was changed. |
| `Details for a bug report: …` | Run the command again. If it stops at the same place, open an issue with that file's text. |
| `LookupError: unknown encoding: idna` (0.3.1 and older) | The upgrade replaced Python during the run. Run `dotsmith apply`: it carries on. |
| `sudo is not installed` | Run the command it names as root (`su -c '…'`), then run the installer again. |
| `could not download …` | Check the network. Behind a proxy: `export https_proxy=http://proxy:port` first. |
| `dotsmith: command not found` | Open a new terminal, or run `~/.local/bin/dotsmith`. |
| `… is from an older version and holds work that is saved nowhere else` | Commit and push what it lists, or move it away, and run it again. |
| `… does not look like your dotsmith files` | Something else is in `~/.dotfiles`. Move it, or set `DOTFILES_DIR` to another folder. |
| `… does not look like a dotsmith repo` | It has no `config.yaml` or `modules/` at its root. Start a new one (choose 2 or 3) and copy your files into it. |
| `git clone failed` | For a private repo: `gh auth login`, or an [SSH key](usage.md#ssh-keys). |
| `nothing was changed: rerun with --yes` | There is no terminal to ask on. Add `--yes` if you want the changes. |
| `files in dotsmith's own folder were edited`, or `local edits outside user/` | Keep your version with `dots edit <path>`; it says how to undo the edit. |
| GitHub runs `deploy` or `ci` in your repo, or Dependabot opens pull requests | It still holds the whole project (made before 0.3.2). Run `dotsmith update`, then `dotsmith split`. |
| `dotsmith split` (0.3.2, 0.3.3) asked for a password, and now the prompt or `dotsmith` is broken | Your files are safe. Run `PYTHONPATH=~/.local/share/dotsmith ~/.local/share/uv/tools/dotsmith/bin/python -P -m dotsmith apply --yes --only links,hooks,dots,skill`, then `dotsmith save --push`. |
| `no login for GitHub works` | Do one: `gh auth login`, or `dotsmith ssh` for a key (add it to GitHub). Then `dots save --push`. |
| `without workflow scope` when it pushes | `gh auth refresh -h github.com -s workflow`, then `dots save --push`. |
| Omarchy: a setting of yours is gone after an update | `dots apply`, or `dotsmith after-update`. |
| Omarchy: before a factory reset, when you give the computer away | The reset erases your home, not the folders dotsmith keeps out of snapshots (`snapshots.exclude`, such as Docker's). Empty those first, for example with `docker system prune -a --volumes`. |
| Omarchy: `… is gone or renamed` | Omarchy changed that file. Everything else works; run `dots update` for a dotsmith that knows the new name. |
| `… is a file that Omarchy ships` | It can't be adopted. Use [your own file](customize.md#omarchy) for it. |
| An app is listed as `# skipped` | It can't run on this machine; the line says why. |
| Windows: nothing starts after the restart | Open Ubuntu and run `curl -fsSL https://dot.kamal.sh \| bash`. |

## Undo

- Files it replaced are in `~/.config/dotsmith/backups/`.
- An older clone is kept as `~/.dotfiles.old-<date>`. Delete it when you no longer need it.
- Take out one app or tool: `dots remove <name>`.
- Leave a part alone on this machine: [customize.md](customize.md#one-machine-only).

Still stuck? [Open an issue](https://github.com/devcrypted/dotsmith/issues) with the output and your system's name.
