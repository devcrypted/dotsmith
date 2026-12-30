# 0029: The website as a tool board

Status: done

## Why

The page is a settings form for the installer. It hides what a computer gets behind tabs, uses the config's own
words, asks for hardware the installer detects, and shows neither an app nor a screenshot.

## Decisions

- Redesign around what you get, not another restyle. (owner)
- A workshop board where each tool has a painted outline: on the board when you get it, an outline when not. That is
  what dotsmith does: it fills only what is missing. (owner, from the plan)
- Hardware and the advanced settings leave the page; the installer detects or decides them. The owner's own preset
  leaves the list. Links that hold any of these still work. (owner, from the plan)

## Behaviour

- **Top:** what it does, your system (detected, changeable), and *What is it for?*: Not sure yet, The basics, Web
  development, AI, DevOps, A server. Not sure yet keeps the plain command, and the installer asks.
- **The board:** every tool with its icon and name, in fixed places, grouped by category. A click takes it off or puts
  it back. Toolsets, Docker, the NVIDIA driver and Sway are tools on the board too. Nothing is behind a tab.
- A tool that only needs heavy apps, Docker or the NVIDIA driver switched on does that when picked, says so, and
  brings no other tool with it. One that can't run on the chosen system stays an outline with the reason.
- On Windows, toolsets can be picked; the apps are shown but can't be left out one by one.
- **A bar in view:** how many tools, the command on one line, *Copy*, *Full command*, preview only.
- What a link holds that the board can't show (hardware, settings, hardening) is listed under the board.
- **Proof:** screenshots of the GNOME and Sway setups, and part of a real `dotsmith plan`.
- One light, painted look in every colour scheme.

This replaces the layout of specs 0023 and 0026. Links, commands and installers stay as they are.

## Acceptance

- [x] Every link that worked before gives the same setup, hardware and settings included.
- [x] Each use gives one link; Not sure yet gives the plain command.
- [x] Picking a heavy app switches heavy apps on and adds no other app.
- [x] A tool that can't run says why, without naming a group that is gone.
- [x] Every choice in the command is visible on the page.
- [x] A tool without an icon or title still shows, with a letter.
- [x] No outside requests, no inline script or style, a no-JavaScript command, reduced motion.
- [x] No sideways scroll at 360 px; works by keyboard; text contrast is at least 4.5:1.

## Out of scope

Windows screenshots (they need a Windows machine), leaving out single Windows apps, short links.

## Docs to update

- `web/README.md`
- `docs/customize.md`
- `CHANGELOG.md`
