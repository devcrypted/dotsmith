---
name: dotsmith
description: >-
  This machine is managed by dotsmith from ~/.dotfiles. Use this skill for any request about this computer's
  software, OS or settings, on any system (Omarchy, Arch, Ubuntu, Mint, Debian, Fedora): install, remove or
  update an app, package or CLI tool; change a shell, alias, editor, terminal, desktop, keybinding, monitor,
  theme, font, default app or any config file or dotfile (e.g. "show line numbers in vim", "change the
  Ghostty theme"); fix an OS or dotfile problem; or back up and move configs. Make every change through
  dotsmith so it lands in the user's repo instead of being lost on the next install or update.
---

# dotsmith

This machine's software and dotfiles come from the user's repo, `~/.dotfiles`, and the shared defaults of
dotsmith (`~/.local/share/dotsmith`), applied by the `dotsmith` command.
A change made straight in `$HOME` or with `apt`/`dnf`/`pacman` is undone or forgotten by the next install.
So every change goes into the repo, then gets applied.

Always run `dotsmith`, never the `dots` alias: aliases don't exist in the non-interactive shell
you run commands in. Every command takes `--json`: one document on standard output, no questions, and an
`error` when it fails. `-y` says yes. Exit codes: 0 done, 1 an error, 2 nothing was changed.

## The user's layer

`~/.dotfiles` holds only the user's files: `config.yaml` (settings for all their machines),
`modules/<module>/` (their dotfiles) and `presets/`. An older setup has the same files under
`~/.dotfiles/user/`; `dotsmith split` changes it over, only on a yes. The shared defaults are updated with
`dotsmith update`. Never edit them in place: `dotsmith edit` first copies a shared file into the user's
repo, and the copy wins from then on.

## Workflow

1. **Find what manages it.** `dotsmith which <path> --json` (e.g. `~/.vimrc`). `module: null`
   means nothing manages it yet.
2. **Change it in the repo.**
   - A managed file: `dotsmith edit <path> --print` prints the file to change (in the user's repo).
     Edit that file.
   - An unmanaged file: `dotsmith adopt <path>` moves it into their `modules/` and links it back;
     then edit it.
   - Software: `dotsmith search <term>`, then `dotsmith add <name>` or `dotsmith remove <name>`.
     Never install with `apt`, `dnf`, `pacman`, `yay`, `flatpak` or `mise` directly for what dotsmith covers.
3. **Preview, then apply.** `dotsmith plan`, then `dotsmith apply -y`. Check the result the way
   the user would: run the app or command, or show the changed setting.
4. **Save.** `dotsmith check` (secrets and personal data), then
   `dotsmith save -m "<what changed and why>"`. Ask before pushing (`dotsmith save --push`);
   never push without a yes.

To find settings nobody manages yet: `dotsmith scan --json` lists them, `dotsmith which <path> --json` tells for
one file. What is set up and pending: `dotsmith status --json`. What needs attention: `dotsmith doctor --json`.

## On Omarchy

The `omarchy` skill, if there is one, knows *how* Omarchy does something; dotsmith makes it *last*.

- Never edit anything under `/usr/share/omarchy`, and never replace or link over a file that Omarchy ships in
  `~/.config`: its updates overwrite those. `dotsmith edit <path> --print` gives the user's own file, which loads
  after Omarchy's and wins. For keys and windows that is `~/.config/hypr/dotsmith.lua`.
- OS actions go through the `omarchy` command (`omarchy --help`): theme, font, default apps, `omarchy update`.
  Never run `pacman -Syu` yourself. Software still goes through `dotsmith add`.
- After a change with Omarchy's menus or commands, run `dotsmith save -m "<what>" -y`, so that it comes back on
  a new install. A changed default app (browser, terminal, editor, agent) is not kept by `-y`, as an app may have changed it:
  when the user asked for it, set it under `omarchy: {defaults: {browser: <name>}}` in `omarchy/config.yaml` in their repo,
  then `dotsmith apply -y`.

## Rules

- No secrets or personal data in the repo: tokens, passwords, keys, emails, hostnames. Point to an
  env file outside the repo or a secret manager instead. `adopt` and `save` refuse them; don't
  work around that.
- Show what you will change before `apply`, and keep changes to what the user asked for.
- When something fails, read the plan output and `dotsmith doctor`; don't force it.

## Keeping the user's setup safe

- If `dotsmith doctor` says the repo is not on GitHub, suggest `dotsmith init --private`: it makes a
  private repo with only their files. Do it only on a yes.
- If `dotsmith scan` lists many settings worth keeping, suggest adopting them with
  `dotsmith adopt <path>`. Move nothing without a yes, and leave anything marked risky alone.

## Contributing back

Suggest this only when the change fixes a real bug in dotsmith or the shared files, or adds
something many users would want (a missing app, a broken default, a wrong driver choice). Not
for personal taste, one machine's setup, or anything in the user's repo.

1. Search first: `gh issue list -R <upstream> --search "<words>" --state all`, where `<upstream>`
   is `devcrypted/dotsmith`. If it's already
   reported, point the user to it.
2. Draft a generic issue: what happens, what should happen, how to reproduce, the distro and
   version. No personal paths, names, settings or config contents.
3. Show the draft and open it with `gh issue create -R <upstream>` only on a yes.
4. Offer a pull request only when the fix is small and generic and the user asks for one.
