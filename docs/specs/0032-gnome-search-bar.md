# 0032: The Super key opens a search bar

Status: done

## Why

The owner doesn't like a full menu on the Super key (ArcMenu, spec 0031). They want what macOS has: a search bar in the
middle of the screen that finds and opens things.

## Decisions (asked)

- ArcMenu leaves the defaults. Launchpad Search takes its place: apps, windows, files, settings, calculator, web.
- A small extension of our own, `super-key@dotsmith`, opens it when Super is tapped alone. Launchpad Search can't take
  Super itself: bound to it, Super+U and the like stop working.
- Not chosen: Spotlight (stops with an error on GNOME 51), Search Light (no GNOME 51 version), Super Launcher (apps only).

## Behaviour

- Tapping Super opens the bar and tapping it again closes it, as Esc does. Super with another key works as before.
- Without a running Launchpad Search, Super opens the overview, as GNOME does. With ArcMenu on, Super stays ArcMenu's.
- Super+W still shows the overview; Super alone closes it.
- An extension of our own is copied from the repo, not downloaded: `metadata.json` from `config/desktop/gnome/extensions/`,
  code from `dotsmith/scripts/gnome/`. It is copied again when dotsmith has a newer one. Its `shell-version` decides, as for the others; ours lists the versions Launchpad Search has.
- A machine that got ArcMenu from 0.6.0 keeps it as it is, on or off.

## Acceptance

- [x] A bundled extension is installed without the network, turned on, and replaced when its files change.
- [x] One that doesn't support this GNOME, or that the user turned off, is not installed.
- [x] In GNOME 51: Super opens and closes the bar, Super+U still reaches the window, typing finds an app and a file.
- [x] With Launchpad Search off, Super opens the overview.

## Docs to update

- `docs/features.md`, `docs/architecture.md`
- `CHANGELOG.md`
