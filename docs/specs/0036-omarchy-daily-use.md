# 0036: Capture, doctor, reminders and AI

Status: approved

## Why

Omarchy's menus write settings straight into `$HOME`. They are lost on a reinstall unless dotsmith keeps them. Large
folders also fill the root snapshots without anyone noticing, and AI assistants need to know dotsmith looks after the machine.

## Decisions (the owner's)

- `dots save` shows what Omarchy's menus changed, asks, then copies and commits. It pushes only with `--push`.
- `doctor` offers a fix for a large folder there and then, and never deletes anything.
- A reminder at most once a week, one or two lines. Nothing with `--json`.

## Behaviour

- `omarchy.capture` lists the files the menus write; the theme and font are kept by name. Copies go to `omarchy/captured/`
  in the user's repo, without dotsmith's blocks, and pass the usual secret checks. `-y` takes all; without a terminal
  nothing is taken and the result says so.
- `apply` (task `captured`) copies them back where the file is still Omarchy's default or unchanged since the last save.
  When only this machine's file changed since, it is newer: it stays, and `save` offers it. When both changed, the difference
  is shown and asked about; without a terminal it is left alone and noted.
  `monitors.lua` is always asked about on a machine it was not saved on.
- `doctor` also checks the machine: include blocks, packages, Omarchy commands dotsmith uses, unsaved menu changes, alias
  clashes (for information) and folders over `doctor.large_gb` (5) in the root snapshots. The last one needs sudo and is
  skipped with a note without it. Its JSON keeps its shape. Other systems get the packages and folder checks.
- On a terminal: "Keep <path> out of snapshots?" A yes asks whether that is for this machine (`config.local.yaml`) or all
  (the user's repo), saves it there and moves the folder with the `btrfs` task. `/`, `/var` and
  `/var/lib` are never offered, nor anything in `/etc`, `/usr`, `/opt`, `/boot` or a package manager's database: a restored
  snapshot would no longer match those.
- `reminders: false` turns the weekly reminder off.
- The `skill` task adds one managed line (`ai_instructions`) to the AI tools' global instructions: `~/.agents/AGENTS.md` on
  Omarchy, `~/.claude/CLAUDE.md` elsewhere. A linked file is left alone. An empty text removes the line.
- Every command takes `--json` and prints one document. Without a terminal no command waits for an answer.
  The exit codes stay 0, 1, 2, 130 and 141, and are documented.

## Acceptance

- [ ] A menu change is offered by `save`, and restored by `apply` on a fresh install.
- [ ] A file changed since the last save is never overwritten silently.
- [ ] Captured files never hold dotsmith's blocks.
- [ ] `doctor --json` never asks and keeps its keys.
- [ ] The reminder shows at most once in seven days.
- [ ] Every command gives one JSON document with `--json`.

## Out of scope

New exit codes, and backing up user data.

## Docs to update

- `docs/features.md`, `docs/usage.md`, `docs/customize.md`
- `CHANGELOG.md`
