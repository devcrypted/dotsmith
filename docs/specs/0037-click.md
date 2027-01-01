# 0037: The command line on Click

Status: approved

## Why

`dotsmith --help` is one long list: every flag of every command, with the command's name in front of its text. Each
command should have a help page of its own. This replaces the "No Typer" decision in spec 0018.

## Decisions (the owner's)

- Click, not Typer. Typer brings 16 MB with `pydantic` and `rich`, and distros carry versions from 0.7 to 0.35. Click is
  0.5 MB, and each distro's own package (8.1.3 or newer) works. It replaces `argcomplete` (0.2 MB).
- Same pull request and version as specs 0034 to 0036.

## Behaviour

- Every command, flag, place of a flag, shortened long flag, default and exit code stays. Each command still accepts
  every flag; its help shows only its own.
- `dotsmith --help` lists the commands by topic, and `dotsmith plan --help` explains one. A mistyped command gets a suggestion.
- Tab completion comes from Click, for bash, zsh and fish, and for the `dots` alias in bash.
- `install.sh` from a clone installs the distro's Click beside its PyYAML.
- **Updating from an older version:** its Python environment has no Click. The new code notices before it needs it, adds
  what is missing with `uv` and goes on. Without `uv` or a network it changes nothing and prints the command to run (exit 2).
- A completion file from the older version, still loaded in an open shell, gets no answer. It never starts a command.
- `cli/launcher.py` still needs only the standard library.

## Acceptance

- [ ] `test_parse.py`, written against argparse, passes unchanged on Click 8.1.3 and on the newest.
- [ ] A command's help shows its own flags and not another command's.
- [ ] Completion answers in real bash, zsh and fish, and for `dots` in bash.
- [ ] An environment without Click repairs itself, and says what to do when it can't.
- [ ] A request from an argcomplete file does nothing.
- [ ] Fresh installs still pass on Ubuntu, Fedora, Debian 12 and Omarchy.

## Out of scope

New commands or flags, and coloured help.

## Docs to update

- `docs/usage.md`, `docs/architecture.md`, `docs/managing.md`
- `CHANGELOG.md`, `AGENTS.md`
