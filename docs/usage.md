# Commands

New here? Start with [get-started.md](get-started.md). To make it yours: [customize.md](customize.md).

## The dots command

`dots` is short for `dotsmith`; both have tab completion in bash, zsh and fish. From a clone,
`./install.sh` takes the same commands. `dots --help` lists them, and `dots plan --help` explains one and its options.

| For | Commands |
| --- | --- |
| This machine | `dots plan`, `dots apply`, `dots upgrade`, `dots status`, `dots setup`, `dots look`, `dots hardware`, `dots doctor` |
| Apps | `dots search <term>`, `dots add <name>`, `dots remove <name>`, `dots reinstall <name>` |
| Your files | `dots which <path>`, `dots edit <path>`, `dots adopt <path>`, `dots release <path>`, `dots scan` |
| Your repo | `dots init [--private]`, `dots update`, `dots split`, `dots check`, `dots save [-m MSG] [--push]`, `dots save-profile NAME` |

- `apply` and `upgrade` show the plan and ask before they change anything. `--yes` or `-y` skips the question.
- Plans read like Terraform's: `+` add, `~` change, `-` remove, `-/+` replace.
- Every command takes `--json`, for scripts and AI assistants: one JSON document on standard output, and it never asks.
  A failed command's document has an `error`.
- Without a terminal no command waits for an answer.
- Exit codes: 0 done, 1 an error (for `doctor`: something to fix), 2 not confirmed or wrong usage (nothing was changed),
  130 stopped with Ctrl+C, 141 the program reading the output closed it.

| Command | Effect |
| --- | --- |
| `dots apply` | Show the plan, ask, then apply everything, including pending one-time tasks |
| `dots plan` | Show every change it would make |
| `dots status` | One line per task: ok, pending, or done (one-time) |
| `dots save --push` | Check for secrets, commit, and push to your repo with the first login that works: the GitHub CLI, your SSH key, then git's own |
| `dots save` | On Omarchy, first shows what its menus changed and asks what to keep (`-y`: all of it, except a changed default app, which it only names) |
| `dots doctor` | Check your repo and this machine: settings loaded, packages there, changes saved, large folders in snapshots. On a terminal it offers the fix |
| `dots update` | Get the newest dotsmith; your repo is not touched |
| `dots --version` | The version you have |
| `dots split` | A repo from before 0.3.2: leave only your own files in it |
| `dots upgrade` | Apply, then upgrade everything: `apt full-upgrade` or `dnf upgrade`, mise tools, flatpaks and .debs/.rpms no repo tracks |
| `dots reinstall ghostty node` | Install the named apps, mise tools or system packages again from scratch |
| `dots setup` | Answer the machine profile questions again |
| `dots apply --role server --persona node` | Set profile answers without asking (saved) |
| `dots apply --skip-apps jan,zed` | Leave those apps out on this machine (`none` clears) |
| `dots look [NAME] [--light\|--dark]` | GNOME: switch apps, shell, icons and cursor together; `dots look original` goes back ([looks](features.md#looks)) |
| `dots catalog` | Print the choices the web configurator offers, as JSON |
| `dots apply --no-once` | Routine sync: skip one-time tasks |
| `dots apply --once-only` | Only the one-time tasks |
| `dots apply --rerun nvidia,upgrade` | Run one-time tasks again |
| `dots apply --only links,mise` / `--skip docker` | Pick tasks |
| `dots cloud` | Set up a Claude Code cloud VM ([docs/cloud.md](cloud.md)) |
| `dots adopt ~/.config/<tool>` | Move a tool's config into the repo and link it back |
| `dots apply -v` | Print each command and its output |

`dotsmith` from PyPI is a launcher: the first run puts dotsmith in `~/.local/share/dotsmith` and your repo in
`~/.dotfiles`. `--repo URL` names your repo without asking, `--ref v0.3.2` pins a version of dotsmith.

Once a day `plan`, `status` and `apply` ask dot.kamal.sh which version is current (nothing about you or the
machine is sent). If yours is older they say so, and `apply` offers to update first. `updates: auto` in your
`config.yaml` updates without asking; `updates: never` turns the check off.

## AI assistants

Claude Code, Codex, Cursor, OpenCode, GitHub Copilot, Gemini CLI and other assistants that read
[Agent Skills](https://agentskills.io) get the **dotsmith skill** (`config/skills/dotsmith/SKILL.md`): when
you ask one to install something, change a setting ("show line numbers in vim") or fix a dotfile,
it makes the change through `dotsmith`, so it lands in `~/.dotfiles`, checks it for secrets, commits it, and
asks before pushing. When a change fixes a real bug or adds something many users would want, it
offers to open a GitHub issue upstream, only on your yes. The first run asks once whether to set
it up; `dotsmith skill status|install|remove` manage it, `--no-ai-skill` turns it off, and
`skill: {skip: [cursor]}` in config.local.yaml leaves one tool out. Your own skills go in
`skills/<name>/SKILL.md` in your repo and are linked the same way. Which tools are known, and where their
skills live: `ai_tools` in config.yaml.

One marked line in the assistants' global instructions (`~/.claude/CLAUDE.md`, on Omarchy `~/.agents/AGENTS.md`) points them
to the skill in every session. `ai_instructions: {text: ""}` in your `config.yaml` removes it.

## SSH keys

`dotsmith ssh` puts your SSH key in place on a new machine: the right folder and permissions
(`~/.ssh` 700, key 600, `.pub` 644), a passphrase, and a marked block in `~/.ssh/config` with
`AddKeysToAgent yes`. It never overwrites a key that exists (it reports it and exits 0; `--force`
backs the old files up with a timestamp first).

```bash
dotsmith ssh                                  # asks: use an existing key, or generate a new one
dotsmith ssh --paste                          # your existing key, pasted (it is not shown)
dotsmith ssh --from-file ~/old/id_ed25519     # ... from a file
cat key | dotsmith ssh --from-stdin           # ... from stdin
dotsmith ssh --from-bitwarden "My SSH key"    # ... from an SSH-key item (bw CLI, BW_SESSION)
dotsmith ssh --generate                       # a new ed25519 key (asks for a passphrase)
dotsmith ssh status                           # key present, encrypted, permissions, agent
dotsmith ssh --dry-run --from-file key        # list the steps, change nothing
```

You only give the private key: the public one is made from it.

Which source is used: a flag, then `ssh.key_source` in `config.yaml` (`ask`, `existing` or
`generate`, default `ask`), then the question. `apply` never generates a key unless
`key_source` is `generate`. The private key is held in memory and written only to its final
path; it is never printed or put in a temp file. If it has no passphrase you are offered one
(`ssh-keygen -p`). Nothing is uploaded: add the public key to GitHub yourself or with
`gh ssh-key add`. An agent that already runs (the system one, gnome-keyring) is used and none
is started.

Exit codes: 0 done or nothing to do, 1 `status` found a problem, 2 usage or no terminal,
3 Bitwarden unavailable or locked, 4 key invalid or the wrong kind of item. On WSL (a Windows
machine) your main key needs `--allow-master`; `--generate` makes a separate one. On Windows,
[`windows/ssh.ps1`](../windows/ssh.ps1) generates a separate GitHub-only key by default and
refuses the main key unless `-FromFile` comes with `-AllowMaster` (owner-only permissions with
`icacls`, the OpenSSH agent service started, `-DryRun` to preview).

## Claude Code cloud environments

`dots cloud` sets up a Claude Code cloud VM from [`config/cloud.yaml`](../config/cloud.yaml), without
questions. **[docs/cloud.md](cloud.md)** walks through every field of the environment dialog.
