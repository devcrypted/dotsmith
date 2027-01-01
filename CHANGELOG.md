# Changelog

What changed for users, newest first. A new version here and in `pyproject.toml` releases the package,
the website and the GitHub release together ([how](docs/managing.md#releasing)).

## 0.7.2

- **Omarchy: `dots save` keeps your default browser, terminal, editor and AI agent**, and a new install sets yours instead of
  dotsmith's. It asks first, and `-y` leaves them out, because an app can make itself the default.
- **Omarchy: Chrome, Edge and Zen as the default browser** are no longer reported as not installed.

## 0.7.1

- **Omarchy: the full upgrade no longer fails after five minutes.** `omarchy update` asks for your password a second time,
  and that prompt was hidden behind the progress line until it timed out.
- **Omarchy: a saved `wm: sway` no longer links the Sway files.**
- **Omarchy: a window takes the keyboard when you click it, not when the mouse passes over it.** To get Omarchy's way
  back, change `follow_mouse` with `dots edit ~/.config/hypr/dotsmith.lua`.

## 0.7.0

- **Omarchy is supported.** The same command sets it up: your apps from its own packages, bash, your defaults, and the
  preinstalled apps you don't want removed. Omarchy keeps its theme, drivers and updates.
- **Omarchy updates don't break your setup.** Your settings are in files of their own that load after Omarchy's, and what an
  update removes comes back by itself.
- **`dots save` keeps what you change in Omarchy's menus**, and `dots apply` puts it back on a new install.
- **`dots doctor` checks the machine too**, and offers to keep large folders out of snapshots. Once a week a line says what
  needs attention; `reminders: false` stops it.
- **AI assistants know dotsmith manages the machine**, from one line in their global instructions. Every command gives one JSON
  document with `--json`.
- **`cprof`**, which switches between Claude Code logins, works in bash and zsh too, not only fish.
- **`skip_tasks`** in your config turns any task off, on every system.
- **Each command has its own help:** `dots plan --help` shows only what `plan` takes. Every command and option works as before.

## 0.6.4

- **Sway: Super+/ lists every shortcut**, with a search box. Keys you add in `~/.config/sway/config.d/` are in it too.
- **Sway: more ways between workspaces:** Ctrl+Super+Left and Right go to the one beside this one, as in GNOME, and
  Super+Tab goes back to the last one.

## 0.6.3

- **`dots save --push` tries every login you have:** the GitHub CLI, then your SSH key, then git's own. Before, it gave up
  when the first one didn't work.
- **Sway starts the password store at login**, as GNOME does. Without it the GitHub CLI looked logged out in Sway (Fedora).
- **Sway: Super+E is the split direction again**, as in Sway's own defaults, and Super+N opens your files. GNOME keeps
  Super+E for files.

## 0.6.2

- **More shortcuts people know from Windows.** GNOME: Super+I for Settings, Super+R to run a command, Ctrl+Shift+Esc for
  System Monitor, Ctrl+Super+Left and Right to change desktops. Sway: Super+E opens your files, Alt+F4 closes, Ctrl+Shift+Esc
  opens btop; switching the split direction moved from Super+E to Super+T. In GNOME, keys you use for something else
  stay yours.

## 0.6.1

- **GNOME: the Super key opens a search bar** in the middle of the screen, like Spotlight on a Mac: apps, windows, files,
  settings and a calculator. It replaces the ArcMenu start menu, which new machines no longer get. If you have ArcMenu,
  it stays as you left it; turn it off in the Extensions app to get the search bar on Super.

## 0.6.0

- **Whole looks for GNOME:** `dotsmith look` switches apps, shell, icons and cursor together. Nine to choose from:
  WhiteSur (macOS), Fluent (Windows 11), Orchis, Graphite, Catppuccin, Nord, Dracula, Gruvbox and Everforest, each
  dark and light. `dotsmith look original` goes back. They are in GNOME Tweaks too.
- **The Super key opens a start menu**; Super+W shows the overview. New extensions: ArcMenu, Blur my Shell, Tiling Shell,
  Vitals and Just Perfection, with light settings. The Extensions app is installed.
- The run now ends by telling you to log out and in when GNOME has new extensions to start.

## 0.5.1

- **A setup link installs exactly what its board shows.** Leaving out or adding one app no longer changes the others
  a preset leaves out.
- After a setup link with choices, the installer asks only what the page doesn't show. The page lists those questions.
  On Windows it no longer asks for toolsets after a preset.
- The website: an icon for every tool, a command panel that is easier to notice, calmer text.

## 0.5.0

- **The website shows what you get:** pick your system and what the computer is for, and every tool appears on a
  board. Click one to leave it out or add it. Screenshots show the finished desktop. Existing links still work.

## 0.4.0

- **GNOME gets good defaults:** a Mac-like dock, tray icons, clipboard history on Super+V, Super+E for Files,
  Super+Enter or Ctrl+Alt+T for the terminal, and a set of themes, icons and a cursor to switch between in GNOME
  Tweaks. Anything you already changed stays. The next run asks once; `--no-gnome` says no. See
  [GNOME](docs/features.md#gnome).
- Your Claude and Codex usage can show in the top bar, if you [turn it on](docs/customize.md#gnome).

## 0.3.5

- **Sway looks finished:** a wallpaper, a bar with icons, a themed launcher and lock screen, coloured window
  borders and wider gaps. The keys are the same.
- Sway now loads the distribution's session files and installs the portals for screen sharing and file pickers,
  a password prompt for apps that need admin rights, and `pavucontrol`, which a click on the volume opens.
- Sway no longer shows its NVIDIA warning at every login.

## 0.3.4

- **dotsmith tells you when a newer version is out**, and `apply` offers to update first. `updates: auto` in your
  `config.yaml` does it without asking, `updates: never` turns it off. On 0.3.3 or older, run `dotsmith update`
  once to get this.
- `dotsmith --version` prints the version you have.
- Fixed: `dotsmith split` asked for a GitHub password and left links pointing at the old folder. It now renews
  the links first and uses your `gh` login. Stopped halfway? See [troubleshooting](docs/troubleshooting.md).
- Fixed: `apply` stopped when NVIDIA has no CUDA toolkit for your release yet (Fedora 45 today). It says so, goes
  on, and looks again once a week.
- Fixed: `dots add` and `dots search` could wait forever on Fedora for an answer to a question they didn't show.

## 0.3.3

- **The website shows what you can choose.** Pick your exact system, then go through the groups beside the
  command: starting point, toolsets, apps, options, hardware, advanced. Nothing is hidden, settings have plain
  names, and for Windows it lists the apps you get. Existing links still work.

## 0.3.2

- **Your repo holds only what is yours:** `config.yaml`, `modules/`, `presets/` and a short README.
  dotsmith itself now lives in `~/.local/share/dotsmith`, so none of its code, website or workflows ends up
  on your GitHub, and nothing of it runs there.
- **Have a copy from before?** Run `dotsmith update`, then `dotsmith split`. It keeps your files, their history
  and the old folder. Without it everything works as before.
- The first run can also keep your settings on this machine only; `dots init --private` puts them on GitHub.
- `dotsmith ssh --paste`: paste your private key; it isn't shown, and the public key is made from it.
- Fixed: the first run stopped with a Python traceback when the system upgrade replaced Python itself. It now
  starts again on the new Python and does the rest. Any other unexpected error is one clear message, too.
- Fixed: `dots check` and `dots save` missed secrets in files that weren't staged yet.
- Fixed: `dots add` of a plain apt or dnf package left a config that every command refused.
- Fixed: `dots save` failed on this project's own commit-message rule.
- `dots save --push` also pushes when there is nothing new to save.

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
