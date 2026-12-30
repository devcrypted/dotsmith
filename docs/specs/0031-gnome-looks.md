# 0031: Whole looks for GNOME, and a start menu

Status: done

## Why

After 0.4.0 (spec 0028) the owner found only basic themes, had to match apps, shell, icons and cursor by hand in Tweaks,
saw no dock because nobody said clearly that GNOME starts extensions at the next login, and wants Super to open a menu.

## Decisions (all asked)

- Super opens a start menu (ArcMenu). The overview moves to Super+W.
- One command switches a whole look: apps, shell, icons, cursor. Tweaks still works for single parts.
- A look covers newer GNOME apps too (Files, Settings), through `~/.config/gtk-4.0`. GNOME doesn't support that
  officially, so one command undoes it.
- New extensions, on by default: ArcMenu, Blur my Shell, Just Perfection, Tiling Shell, Vitals.
- dotsmith never switches the look by itself.

## Behaviour

- **Looks:** WhiteSur (macOS), Fluent (Windows 11), Orchis, Graphite, and Catppuccin, Nord, Dracula, Gruvbox and
  Everforest from Colloid. Each has a dark and a light side.
- **`dotsmith look`** lists them and asks; `dotsmith look nord [--light|--dark]` switches at once, else the side in use
  is kept. `dotsmith look original` puts back what was there before the first look, GTK files included.
- **Task `themes`**, after `gnome`, on the same machines: gets each source from GitHub at a fixed commit, builds it in a
  temporary folder with a temporary home, and puts the results in `~/.local/share/themes` and `icons`. Equal files
  are stored once. A theme of the same name that dotsmith did not install is left alone.
- A source that can't be fetched or built is a note; the run goes on and the next one tries again. A new commit in
  `config.yaml` installs again.
- **Data:** `gnome.sources` and `gnome.looks` in `config.yaml`; no theme name in `dotsmith/`.
- **Light on the machine:** blur is static, and off for menus and app windows. Vitals reads every 5 seconds, shows
  processor and memory, and does not look up the public IP address.
- New extensions: the last line of the run says to log out and in.

## Acceptance

- [x] Every look names themes, icons and a cursor that its sources really build, dark and light.
- [x] A look sets all four parts at once; `original` restores the old values and files exactly.
- [x] A failed download doesn't stop the run, and is tried again.
- [x] A second run plans nothing. A same-named theme of the user's stays.
- [x] In GNOME 51 all extensions start without errors, Super opens the menu, and each look shows in the shell and Files.

## Out of scope

Wallpapers, the login screen, Flatpak apps, accent colours, other desktops.

## Docs to update

- `docs/features.md`, `docs/usage.md`, `docs/customize.md`, `docs/architecture.md`
- `CHANGELOG.md`
