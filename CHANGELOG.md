# Changelog

What changed for users, newest first. A new version here and in `pyproject.toml` releases the package,
the website and the GitHub release together ([how](docs/managing.md#releasing)).

## 0.3.1

- **A simpler website.** [dot.kamal.sh](https://dot.kamal.sh) shows one command, a Copy button and three
  short steps. Presets, apps and settings are in one optional section. Existing links still work.

## 0.3.0

- **One command installs everything.** `curl -fsSL https://dot.kamal.sh | bash` gets git, uv and
  dotsmith itself, asks which repo is yours, shows the plan and ends with what to do next.
- **Windows:** `irm https://dot.kamal.sh | iex` asks for Administrator rights itself, shows what it will
  do first, goes on after the restart and starts the Linux setup inside Ubuntu.
- **`apply` and `upgrade` show the plan and ask first.** `--yes` or `-y` skips the question. Without a
  terminal and without `--yes` they change nothing and exit 2, so scripts need `--yes` now.
- A setup from the older `dotfiles` repo is kept under a new name, never deleted. One with work that
  isn't pushed stops the run instead.
- A first run that was cut short is finished by the next one.
- The private copy of your repo can have any free name.
- Fixed: setting the login shell on a clean Fedora, which has no `chsh`.
- The website, both installers and the package now always come from the same version.
- New guides: get started, customize, Windows and troubleshooting.

## 0.2.0

- The repo has one folder per purpose; `dotsmith` from PyPI works with it again.

## 0.1.0

- First release on PyPI.
