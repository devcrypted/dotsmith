# 0028: Good defaults for GNOME

Status: done

## Why

GNOME is the desktop on Fedora, Ubuntu and Debian, and dotsmith sets nothing up there: no dock, no
Super+E, no terminal key, no themes to choose from. Cinnamon and Sway already have their setup.

## Decisions

- Who gets it: every GNOME desktop, on by default. A question, `--gnome`/`--no-gnome` and
  `gnome.enabled` turn it off. (Asked.)
- Settings the user already changed stay as they are; only untouched ones get a default. (Asked.)
- Bottom bar: a Mac-like dock (Dash to Dock) that hides when a window needs the space. (Asked.)
- Extensions: User Themes, AppIndicator, clipboard history. Claude and Codex usage are optional. (Asked.)
- Themes are installed to choose from in GNOME Tweaks. dotsmith never switches a theme later.

## Behaviour

- **Data:** one `gnome:` section in `config.yaml`: `enabled`, `extensions`, `optional_extensions`,
  `packages`, `themes`. Settings are in `config/desktop/gnome/dconf.ini`.
- **Task `gnome`**, once, after `apps`: runs on a desktop profile with GNOME Shell, not on WSL. It runs
  again when its data changes. `plan()` changes nothing.
- **Settings:** a key is written only when the user has no value for it. Lists (enabled extensions,
  custom shortcuts) are added to, never replaced. A shortcut already in use is left alone.
- **Extensions** come from extensions.gnome.org, in the version made for the installed GNOME Shell. One with no
  such version is skipped with a note. Ubuntu's own dock and tray extensions count as present. New ones
  start after the next login.
- **Shortcuts:**

| Keys | Opens |
| --- | --- |
| Super+E | Files |
| Super+Enter, Ctrl+Alt+T | Ghostty |
| Super+B | Brave |
| Super+V | Clipboard history (notifications stay on Super+M) |
| Super+Shift+S | Screenshot |
| Super+D | Show the desktop |
| Alt+Tab | Switch windows, not apps |

- **Other defaults:** minimize and maximize buttons, new windows centred, weekday in the clock, battery
  percentage, tap to click, folders first in file dialogs, Papirus icons, Bibata cursor.
- **Themes**, each where the distribution packages it. Apps built on libadwaita, such as Files and Settings,
  ignore app themes; icons, cursor and shell themes work everywhere.

| Kind | Fedora | Also on Ubuntu or Debian, where packaged |
| --- | --- | --- |
| Apps and shell | Yaru (10 colours), Arc, adw-gtk3 (apps only) | Orchis, Materia, Numix |
| Icons | Papirus, Yaru, Breeze, elementary | Numix Circle |
| Cursor | Bibata | |

- **Claude and Codex usage:** off unless listed in `gnome.optional_extensions` in the user's own config. They are
  small third-party extensions that may read the login of those tools, so `docs/features.md` says so.

## Acceptance

- [x] `gnome` is on by default on a GNOME desktop; off for `--no-gnome`, servers, WSL and other desktops.
- [x] A key with a user value is not planned; an untouched one is.
- [x] Existing extensions and custom shortcuts are kept when new ones are added.
- [x] An extension with no version for this GNOME Shell is skipped with a note, and the run goes on.
- [x] An extension download with an unexpected path or UUID is refused.
- [x] Ubuntu's dock and tray extensions are not doubled.
- [x] No usage extension is installed unless the user lists it.
- [x] A second run plans nothing.
- [x] No package, extension or theme name is written in `dotsmith/`.

## Out of scope

A `dotsmith theme` command, wallpapers, the light or dark choice, the login screen, tiling, KDE.

## Docs to update

- `docs/features.md`: task row, question row, flag, shortcuts and themes
- `docs/customize.md`: the `gnome` key, the optional extensions
- `docs/architecture.md`: `config/desktop/gnome/`
- `CHANGELOG.md`: 0.4.0
