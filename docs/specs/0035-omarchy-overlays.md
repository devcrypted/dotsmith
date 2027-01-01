# 0035: Omarchy updates never break the setup

Status: approved

## Why

Omarchy releases often, and some of its commands copy its default files over the ones in `~/.config`. A linked file would
be overwritten in the user's repo; a replaced file would miss Omarchy's improvements. Both sides need files of their own.

## Decisions (the owner's)

- dotsmith's settings live in dotsmith's own files and take precedence. An Omarchy file gets one managed block that loads
  them, and nothing else in it changes.
- The worst case after an update is one missing block, which comes back by itself.

## Behaviour

- `omarchy.overlays` in `config/omarchy/config.yaml` maps a module file to its own place and the block that loads it.
  A user's own file in `modules/` follows the same map. Files for Omarchy only are in `config/omarchy/modules/`, and the
  user's in `omarchy/modules/` in their repo; both replace a shared file at the same path.
- Every block is harmless when its file is missing or broken: the include is optional, and Lua is loaded with `pcall`.
- A file that Omarchy ships is never linked or replaced, whether the map knows it or not: dotsmith looks at what the
  installed Omarchy ships (`omarchy.shipped`) on every run. If an update starts to ship a file that dotsmith had linked, the
  link is taken away and the run says so.
- A block is only added to a file that exists. If Omarchy drops or renames the file, dotsmith says so and does not create it.
- A setting that is an environment variable (`STARSHIP_CONFIG`, `LG_CONFIG_FILE`) lists only files that exist when the shell
  starts: lazygit stops when one is missing.
- The shell setup starts mise, zoxide, starship and fzf only when they are not started yet.
- `~/.config/omarchy/hooks/post-update.d/90-dotsmith` runs after each `omarchy update`. It runs `dotsmith after-update`: links
  and blocks that are gone come back (files in `$HOME` only, no password) and missing packages are named. It never fails
  the update or waits for an answer. Leave `omarchy-hook` out of `omarchy.modules` to remove it.
- `dotsmith adopt` on a file that Omarchy ships refuses, and says to use the overlay or `dotsmith save`.
- A weekly CI job checks the newest Omarchy source for every command and file dotsmith relies on.

## Acceptance

- [ ] After `apply`, Omarchy's files differ from before only by managed blocks.
- [ ] After `omarchy reinstall configs`, the next `apply` or update puts every block back.
- [ ] No link ever points from a path that Omarchy ships into a repo.
- [ ] A broken overlay file leaves Hyprland, Ghostty, tmux and bash working.
- [ ] A theme change still reaches Ghostty.
- [ ] The hook exits 0 whatever happens.
- [ ] The `cprof` profile switcher works in bash.

## Out of scope

Changing anything under `/usr/share/omarchy`.

## Docs to update

- `docs/features.md`, `docs/customize.md`, `docs/architecture.md`, `docs/troubleshooting.md`, `docs/contributing.md`
- `CHANGELOG.md`
