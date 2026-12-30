# 0030: The board keeps its word, and the command is noticed

Status: done

## Why

After 0.5.0 (spec 0029) the owner likes the page, but overlooked the command at the bottom, missed icons, and asked
what happened to the old page's questions. Checking that found the installer and the board disagreeing:

- `?preset=fullstack-developer&apps=-brave` replaced the preset's own left-out apps, so apps that the board showed as
  off were installed.
- An app the preset leaves out could be put on the board, but the link didn't change.
- The installer asked again about bundles and Sway, which the board had already shown.

## Decisions

- Each old question is now detected, on the board, or asked by the installer, and the page says which. (owner asked)
- Official icons where one exists and is readable, else a generic symbol of what the tool does; never a guess. (owner)
- The command gets a moving light on its border, for a moment. (owner)
- Quieter text for what matters less; the plan's `+` is green, as in the terminal. (owner)

## Behaviour

- **Links:** with a preset, `apps=-x` adds to what the preset leaves out and `apps=+x` puts back an app it leaves out.
  Typed `--skip-apps` and `--add-apps` replace, as before.
- **Questions:** after a setup link that holds choices, the installer doesn't ask role, toolsets, bundles, graphics
  driver, Docker, heavy apps or Sway. What the link leaves out takes the detected default. It still asks what the page
  doesn't show: name and email, Mint hardening, the desktop's look, the AI skill. A link with only a system asks all.
  On Windows, a preset or toolsets in the command settle the toolsets question; `-Setup` alone asks it again. (owner)
- **The page** lists what is detected and what will be asked, for the chosen system.
- **Icons:** `tools.json` gives an app a logo from `public/icons/`, a one-colour logo or symbol, or nothing (a letter).
- **The command** sits in a raised panel named *Your command*. A light runs round its border twice on load, and once
  when the use changes, never longer than five seconds, and not with reduced motion.

## Acceptance

- [x] A preset link that adds and removes apps installs what the board shows, both ways, and reopens the same.
- [x] A link with choices asks none of the board's questions; one with only a system asks them all.
- [x] The page names what is detected and asked for Mint, other Linux, a server and Windows.
- [x] Every tool in the catalogue has an icon, and each image exists and is credited.
- [x] Text contrast is at least 4.5:1; no sideways scroll at 360 px; the light stops within five seconds.

## Out of scope

Choosing the installer's own questions on the page; Windows screenshots.

## Docs to update

- `docs/customize.md`
- `docs/features.md`
- `docs/windows.md`
- `web/README.md`
- `CHANGELOG.md`
