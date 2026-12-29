# 0026: A website organised like a settings app

Status: done

## Why

Spec 0023 made the page calm by putting every choice behind one closed section. That hides what dotsmith can
do, and the switch on top offers only "Linux", so nobody can say which Linux they have without digging.

## Decisions

- Organise the page better instead of hiding things; choosing the system and customizing for it must be easy. (owner)
- A list of named groups beside one open group, as in a settings app. (plan)
- The plain command stays plain when only the system was picked. (plan)

## Behaviour

- **Top:** what it does, then the five systems by name (Linux Mint, Ubuntu, Debian, Fedora, Windows 11), then the
  command with *Copy*. The visitor's own system is picked when the browser tells it.
- **Below, always visible:** *Choose what you get*. The groups are Starting point (presets), Toolsets, Apps,
  Options, Hardware and Advanced. Each shows its current value under its name; one is open beside the list.
- **Per system:** Windows shows the groups it has (Starting point, Toolsets, Apps), and Apps lists what is
  installed there. On Linux, apps that don't fit the choices come last in their category, with the reason. An
  option that can't apply shows its reason in place of its control.
- **Plain words:** settings have names ("Weekly snapshots to keep"), not keys; reasons name the group to change.
- The command stays in view while scrolling. *Preview only*, *Copy link* and *Start over* stay.
- Every existing link works and gives the same setup.

This replaces the "Customize" and "switch" parts of spec 0023. The plain first command, its texts and the
three steps stay.

## Acceptance

- [x] Each of the five systems is one click, and picking one alone keeps the plain command.
- [x] Every group is visible by name with its value, without opening anything.
- [x] No sideways scroll at 360 px; works by keyboard, without JavaScript, in light and dark.
- [x] A link with choices gives the same setup as before.

## Out of scope

Leaving out single apps on Windows from the page: its installer reads that from a file on the machine.

## Docs to update

- `web/README.md`
- `CHANGELOG.md`
