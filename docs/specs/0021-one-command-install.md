# 0021: One command installs everything

Status: approved

## Why

`install.sh` clones the project's repo without asking for the user's own, applies without a preview and
ends without saying what to do next. On a machine set up from the older `dotfiles` repo it stops with
`No module named dotsmith`. On Windows the user must open an elevated PowerShell, restart, open Ubuntu
and start the Linux steps by hand.

## Decisions

- Always show the preview and ask before applying; `--yes` or `-y` skips the question. (owner)
- One URL for every system; the installer gets every prerequisite itself. (owner)
- The `dotsmith` command stays inside WSL on Windows; no native Windows CLI. (plan)
- Systems without apt or dnf get a clear refusal before anything changes. (plan)

## Behaviour

- **Linux and WSL**, `curl -fsSL https://dot.kamal.sh | bash`: checks the system, installs what is missing
  (git, Python, `uv`), installs `dotsmith` with `uv tool install`, then runs it. Questions are read from
  `/dev/tty`, so they work through a pipe.
- **First run:** which repo (spec 0019), preset, preview, "Apply these changes?", apply. The private
  copy asks for a repo name and offers another when that name is taken.
- **`apply` everywhere** asks the same question. Nothing to change: no question. No terminal and no
  `--yes`: print the preview, change nothing, exit 2. `cloud` counts as `--yes`.
- **The end:** what was set up, what failed and how to retry it, whether to log out or restart, and
  the five commands to know. The same summary after a failure, with a non-zero exit code.
- **Older `dotfiles` clone** in `~/dotfiles` or `~/.dotfiles`: explain, ask, rename it to
  `~/.dotfiles.old-<date>` and clone afresh. Never deleted. With uncommitted or unpushed work,
  stop before changing anything and list it, even with `--yes`.
- **Edge cases**, each with a message naming the fix: no `sudo`, offline, proxy, unsupported or too old
  system, an interrupted earlier run, `~/.local/bin` not on `PATH`.
- **Windows**, `irm https://dot.kamal.sh | iex`: checks for Windows 11 and `winget`, asks for Administrator
  rights itself, previews, asks, applies. If a restart is needed it asks, continues once after the next
  sign-in, then starts the Linux installer inside Ubuntu. `-Yes` skips the questions but never restarts
  without asking.
- **Switch off:** every step keeps its existing `--skip` or `-Skip…` flag.

## Acceptance

- [ ] Clean Ubuntu, Debian and Fedora (42, 43, 45) go from the one command to a working `dotsmith`.
- [ ] Piped into bash with a terminal, the repo, preset and apply questions are asked and answered.
- [ ] `apply` changes nothing until yes; `--yes` and `-y` skip the question; no terminal exits 2.
- [ ] An older clone is renamed, never deleted; one with unsaved work stops the run untouched.
- [ ] An interrupted clone is recovered by running the same command again.
- [ ] An unsupported system is refused before any package is installed.
- [ ] A taken private repo name asks for another and leaves no half-made clone.
- [ ] The closing summary lists failures and exits non-zero when there are any.
- [ ] Windows: elevation, the preview and continuing after a restart are covered by Pester with fakes.
- [ ] Windows: one full run on a real Windows 11 machine, by the owner, before release.

## Out of scope

macOS, Arch, openSUSE and other package managers; a native Windows `dotsmith`; the website (spec 0022).

## Docs to update

- `README.md`
- `docs/usage.md`
- `docs/features.md`
- `docs/managing.md`
